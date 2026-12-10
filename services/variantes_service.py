from __future__ import annotations

import time
from typing import Any

from database.local_db import LocalDatabase, local_db
from models import VarianteModel
from services.api_client import (
    ApiClient,
    ApiConnectionError,
    ApiError,
    ApiForbiddenError,
    ApiUnauthorizedError,
)

CLAVE_COLA_VARIANTES = "variantes_cola_pendiente"


def _es_entero_positivo(valor: Any) -> bool:
    if valor is None or isinstance(valor, bool):
        return False
    if isinstance(valor, int):
        return valor > 0
    texto = str(valor).strip()
    return texto.isdigit() and int(texto) > 0


class VariantesService:
    """Servicio para consultar y administrar variantes con respaldo local y cola offline."""

    def __init__(
        self,
        client: ApiClient,
        resource_path: str = "variantes",
        prendas_path: str = "prendas",
        db: LocalDatabase | None = None,
    ):
        self.client = client
        self.resource_path = resource_path.strip("/")
        self.prendas_path = prendas_path.strip("/")
        self.db = db or local_db
        self._cache_key = f"{self.resource_path}_listado"

    # ------------------------------------------------------------------
    # Utilidades de respuesta, filtros y caché
    # ------------------------------------------------------------------
    def _extraer_items(self, response: Any) -> list[dict[str, Any]]:
        items_raw: list[Any] = []
        if isinstance(response, dict):
            raw_data = response.get("data")
            if raw_data is None:
                raw_data = response.get("variantes", [])
            if isinstance(raw_data, list):
                items_raw = raw_data
            elif isinstance(raw_data, dict) and isinstance(raw_data.get("data"), list):
                items_raw = raw_data["data"]
        elif isinstance(response, list):
            items_raw = response

        return [item for item in items_raw if isinstance(item, dict)]

    def _filtrar_cache(
        self, items: list[dict[str, Any]], params: dict[str, Any]
    ) -> list[dict[str, Any]]:
        if not params:
            return items

        resultado = items
        if params.get("prenda_id") not in (None, "", "todos"):
            pid = str(params["prenda_id"]).strip()
            resultado = [
                item
                for item in resultado
                if str(item.get("prenda_id", item.get("prenda", ""))).strip() == pid
            ]

        for campo in ("talla", "color"):
            if params.get(campo) not in (None, "", "todos"):
                val = str(params[campo]).strip().lower()
                resultado = [
                    item
                    for item in resultado
                    if str(item.get(campo, "")).strip().lower() == val
                ]

        texto = str(params.get("search") or params.get("q") or "").strip().lower()
        if texto:
            resultado = [
                item
                for item in resultado
                if texto in str(item.get("talla", "")).lower()
                or texto in str(item.get("color", "")).lower()
                or texto in str(item.get("sku", "")).lower()
                or texto in str(item.get("prenda_nombre", "")).lower()
            ]

        return resultado

    def _leer_cache(self, params: dict[str, Any]) -> list[VarianteModel]:
        cached = self.db.obtener_datos(self._cache_key, por_defecto=[])
        if isinstance(cached, dict) and isinstance(cached.get("items"), list):
            items_locales = [i for i in cached["items"] if isinstance(i, dict)]
        elif isinstance(cached, list):
            items_locales = [i for i in cached if isinstance(i, dict)]
        else:
            items_locales = []

        filtrados = self._filtrar_cache(items_locales, params)
        return [VarianteModel.from_dict(item) for item in filtrados]

    def _actualizar_item_en_cache(
        self,
        variante: VarianteModel | None,
        es_eliminacion: bool = False,
        variante_id: int | str | None = None,
        marcar_sync: bool = True,
    ) -> None:
        cached = self.db.obtener_datos(self._cache_key, por_defecto={})
        if isinstance(cached, dict) and isinstance(cached.get("items"), list):
            items: list[dict[str, Any]] = [i for i in cached["items"] if isinstance(i, dict)]
            es_dict = True
        elif isinstance(cached, list):
            items = [i for i in cached if isinstance(i, dict)]
            es_dict = False
        else:
            return

        target_id = str(variante_id if es_eliminacion else (variante.id if variante else ""))

        if es_eliminacion:
            items = [i for i in items if str(i.get("id")) != target_id]
        elif variante is not None:
            data_dict = variante.to_dict() if hasattr(variante, "to_dict") else variante.to_payload()
            if variante.id is not None:
                data_dict["id"] = variante.id
            reemplazado = False
            for idx, item in enumerate(items):
                if str(item.get("id")) == str(data_dict.get("id")):
                    items[idx] = {**item, **data_dict}
                    reemplazado = True
                    break
            if not reemplazado:
                items.insert(0, data_dict)

        nuevo_valor = {"items": items} if es_dict else items
        self.db.guardar_datos(self._cache_key, nuevo_valor, marcar_sync=marcar_sync)

    # ------------------------------------------------------------------
    # Cola local cuando no hay conexión
    # ------------------------------------------------------------------
    def _encolar_operacion(
        self,
        accion: str,
        payload: dict[str, Any],
        variante_id: int | str | None = None,
    ) -> None:
        cola_actual = self.db.obtener_datos(CLAVE_COLA_VARIANTES, por_defecto=[])
        cola = (
            [op for op in cola_actual if isinstance(op, dict)]
            if isinstance(cola_actual, list)
            else []
        )
        cola.append(
            {
                "accion": accion,
                "variante_id": variante_id,
                "payload": payload,
                "timestamp": int(time.time()),
            }
        )
        self.db.guardar_datos(CLAVE_COLA_VARIANTES, cola, marcar_sync=False)
        self.db.registrar_estado_conexion(
            False, "Variante guardada sin conexión: pendiente de sincronizar"
        )

    def sincronizar_pendientes(self) -> int:
        """Envía a la API las variantes creadas/editadas/eliminadas sin conexión."""
        cola_actual = self.db.obtener_datos(CLAVE_COLA_VARIANTES, por_defecto=[])
        if not isinstance(cola_actual, list) or not cola_actual:
            return 0

        restantes: list[dict[str, Any]] = []
        enviadas = 0

        for idx_op, op in enumerate(cola_actual):
            if not isinstance(op, dict):
                continue
            accion = op.get("accion")
            payload = dict(op.get("payload")) if isinstance(op.get("payload"), dict) else {}
            vid = op.get("variante_id")

            try:
                if accion == "create":
                    prenda_candidata = payload.get("prenda_id", payload.get("prenda"))
                    if not _es_entero_positivo(prenda_candidata):
                        restantes.append(op)
                        continue
                    prenda_int = int(str(prenda_candidata).strip())
                    payload["prenda"] = prenda_int
                    payload["prenda_id"] = prenda_int

                    resp = self.client.post(self.resource_path, json_data=payload)
                    raw = resp.get("data", resp) if isinstance(resp, dict) else {}
                    creada = VarianteModel.from_dict(raw if isinstance(raw, dict) else {})
                    if vid is not None and str(vid).startswith("temp_"):
                        self._actualizar_item_en_cache(
                            None, es_eliminacion=True, variante_id=vid, marcar_sync=False
                        )
                    self._actualizar_item_en_cache(creada, es_eliminacion=False, marcar_sync=True)
                    enviadas += 1
                elif accion == "update" and vid is not None:
                    resp = self.client.put(f"{self.resource_path}/{vid}", json_data=payload)
                    raw = resp.get("data", resp) if isinstance(resp, dict) else {}
                    actualizada = VarianteModel.from_dict(raw if isinstance(raw, dict) else {})
                    if actualizada.id is None:
                        actualizada.id = vid
                    self._actualizar_item_en_cache(
                        actualizada, es_eliminacion=False, marcar_sync=True
                    )
                    enviadas += 1
                elif accion == "delete" and vid is not None:
                    self.client.delete(f"{self.resource_path}/{vid}")
                    self._actualizar_item_en_cache(
                        None, es_eliminacion=True, variante_id=vid, marcar_sync=True
                    )
                    enviadas += 1
            except ApiConnectionError:
                restantes.append(op)
                for pendiente in cola_actual[idx_op + 1 :]:
                    if isinstance(pendiente, dict):
                        restantes.append(pendiente)
                break

        self.db.guardar_datos(
            CLAVE_COLA_VARIANTES, restantes, marcar_sync=len(restantes) == 0
        )
        return enviadas

    # ------------------------------------------------------------------
    # Consultas y mutaciones
    # ------------------------------------------------------------------
    def list_variantes(self, params: dict[str, Any] | None = None) -> list[VarianteModel]:
        clean_params = {k: v for k, v in (params or {}).items() if v not in (None, "")}
        try:
            self.sincronizar_pendientes()
            response: Any = self.client.get(self.resource_path, params=clean_params or None)
            items_dict = self._extraer_items(response)

            if not clean_params:
                self.db.guardar_datos(self._cache_key, {"items": items_dict}, marcar_sync=True)
            else:
                self.db.registrar_estado_conexion(True, "Sincronizado con la API")

            return [VarianteModel.from_dict(item) for item in items_dict]
        except ApiConnectionError:
            self.db.registrar_estado_conexion(
                False, "Sin conexión: mostrando variantes en SQLite"
            )
            return self._leer_cache(clean_params)

    def list_variantes_por_prenda(self, prenda_id: int | str) -> list[VarianteModel]:
        """Consulta variantes asociadas a una prenda específica."""
        try:
            return self.list_variantes(params={"prenda_id": prenda_id})
        except ApiConnectionError:
            self.db.registrar_estado_conexion(
                False, "Sin conexión: mostrando variantes en SQLite"
            )
            return self._leer_cache({"prenda_id": prenda_id})
        except (ApiUnauthorizedError, ApiForbiddenError):
            raise
        except ApiError:
            try:
                response: Any = self.client.get(
                    f"{self.prendas_path}/{prenda_id}/{self.resource_path}"
                )
                items_dict = self._extraer_items(response)
                self.db.registrar_estado_conexion(True, "Sincronizado con la API")
                return [VarianteModel.from_dict(item) for item in items_dict]
            except ApiConnectionError:
                self.db.registrar_estado_conexion(
                    False, "Sin conexión: mostrando variantes en SQLite"
                )
                return self._leer_cache({"prenda_id": prenda_id})

    def create_variante(self, variante: VarianteModel) -> VarianteModel:
        payload = variante.to_payload()
        try:
            response: Any = self.client.post(self.resource_path, json_data=payload)
            raw = response.get("data", response) if isinstance(response, dict) else {}
            creada = VarianteModel.from_dict(raw if isinstance(raw, dict) else {})
            self._actualizar_item_en_cache(creada, es_eliminacion=False, marcar_sync=True)
            return creada
        except ApiConnectionError:
            temp_id = (
                variante.id
                if variante.id is not None
                else f"temp_{int(time.time() * 1000)}"
            )
            local_variante = VarianteModel.from_dict({**payload, "id": temp_id})
            self._actualizar_item_en_cache(
                local_variante, es_eliminacion=False, marcar_sync=False
            )
            self._encolar_operacion("create", payload, variante_id=temp_id)
            return local_variante

    def update_variante(
        self, variante_id: int | str, variante: VarianteModel
    ) -> VarianteModel:
        payload = variante.to_payload()
        try:
            response: Any = self.client.put(
                f"{self.resource_path}/{variante_id}",
                json_data=payload,
            )
            raw = response.get("data", response) if isinstance(response, dict) else {}
            actualizada = VarianteModel.from_dict(raw if isinstance(raw, dict) else {})
            if actualizada.id is None:
                actualizada.id = variante_id
            self._actualizar_item_en_cache(
                actualizada, es_eliminacion=False, marcar_sync=True
            )
            return actualizada
        except ApiConnectionError:
            local_variante = VarianteModel.from_dict({**payload, "id": variante_id})
            self._actualizar_item_en_cache(
                local_variante, es_eliminacion=False, marcar_sync=False
            )
            self._encolar_operacion("update", payload, variante_id=variante_id)
            return local_variante

    def delete_variante(self, variante_id: int | str) -> None:
        try:
            self.client.delete(f"{self.resource_path}/{variante_id}")
            self._actualizar_item_en_cache(
                None, es_eliminacion=True, variante_id=variante_id, marcar_sync=True
            )
        except ApiConnectionError:
            self._actualizar_item_en_cache(
                None, es_eliminacion=True, variante_id=variante_id, marcar_sync=False
            )
            self._encolar_operacion("delete", {}, variante_id=variante_id)