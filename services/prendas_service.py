from __future__ import annotations

import time
from typing import Any

from database.local_db import LocalDatabase, local_db
from models import PrendaModel
from services.api_client import ApiClient, ApiConnectionError

CLAVE_COLA_PENDIENTE = "prendas_cola_pendiente"


class PrendasService:
    """Gestiona prendas con respaldo en SQLite y cola pendiente cuando no hay conexión."""

    def __init__(
        self,
        client: ApiClient,
        resource_path: str = "prendas",
        db: LocalDatabase | None = None,
    ):
        self.client = client
        self.resource_path = resource_path.strip("/")
        self.db = db or local_db
        self._cache_key = f"{self.resource_path}_listado"

    # ------------------------------------------------------------------
    # Utilidades de respuesta, filtros y caché
    # ------------------------------------------------------------------
    def _extraer_items_y_meta(self, response: Any) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        items_raw: list[Any] = []
        meta: dict[str, Any] = {}

        if isinstance(response, dict):
            raw_data = response.get("data", [])
            if isinstance(raw_data, list):
                items_raw = raw_data
            elif isinstance(raw_data, dict) and isinstance(raw_data.get("data"), list):
                items_raw = raw_data["data"]
                meta = {k: v for k, v in raw_data.items() if k != "data"}

            if isinstance(response.get("meta"), dict):
                meta.update(response["meta"])
            for key in ("current_page", "last_page", "per_page", "total", "links"):
                if key in response and key not in meta:
                    meta[key] = response[key]
        elif isinstance(response, list):
            items_raw = response

        items_dict = [item for item in items_raw if isinstance(item, dict)]
        return items_dict, meta

    def _filtrar_cache(self, items: list[dict[str, Any]], params: dict[str, Any]) -> list[dict[str, Any]]:
        if not params:
            return items

        resultado = items
        texto = str(params.get("search") or params.get("q") or params.get("nombre") or "").strip().lower()
        if texto:
            resultado = [
                item
                for item in resultado
                if texto in str(item.get("nombre", "")).lower()
                or texto in str(item.get("descripcion", "")).lower()
                or texto in str(item.get("codigo", "")).lower()
            ]

        for clave_filtro in ("clasificacion_id", "categoria_id", "estado"):
            if params.get(clave_filtro) not in (None, "", "todos"):
                valor_filtro = str(params[clave_filtro]).strip().lower()
                resultado = [
                    item
                    for item in resultado
                    if str(item.get(clave_filtro, "")).strip().lower() == valor_filtro
                ]

        return resultado

    def _leer_cache_items(self) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        cached = self.db.obtener_datos(self._cache_key, por_defecto={})
        if isinstance(cached, dict):
            base = dict(cached)
            items = [i for i in base.get("items", []) if isinstance(i, dict)]
            return base, items
        if isinstance(cached, list):
            items = [i for i in cached if isinstance(i, dict)]
            return {"items": items, "meta": {}}, items
        return {"items": [], "meta": {}}, []

    def _actualizar_item_en_cache(
        self,
        prenda: PrendaModel | None,
        es_eliminacion: bool = False,
        prenda_id: int | str | None = None,
        marcar_sync: bool = True,
    ) -> None:
        base, items = self._leer_cache_items()
        target_id = str(prenda_id if es_eliminacion else (prenda.id if prenda else ""))

        if es_eliminacion:
            items = [i for i in items if str(i.get("id")) != target_id]
        elif prenda is not None:
            data_dict = prenda.to_dict() if hasattr(prenda, "to_dict") else prenda.to_payload()
            if prenda.id is not None:
                data_dict["id"] = prenda.id
            reemplazado = False
            for idx, item in enumerate(items):
                if str(item.get("id")) == str(data_dict.get("id")):
                    items[idx] = {**item, **data_dict}
                    reemplazado = True
                    break
            if not reemplazado:
                items.insert(0, data_dict)

        base["items"] = items
        self.db.guardar_datos(self._cache_key, base, marcar_sync=marcar_sync)

    # ------------------------------------------------------------------
    # Cola local cuando no hay conexión
    # ------------------------------------------------------------------
    def _encolar_operacion(self, accion: str, payload: dict[str, Any], prenda_id: int | str | None = None) -> None:
        cola_actual = self.db.obtener_datos(CLAVE_COLA_PENDIENTE, por_defecto=[])
        cola = [op for op in cola_actual if isinstance(op, dict)] if isinstance(cola_actual, list) else []
        cola.append(
            {
                "accion": accion,
                "prenda_id": prenda_id,
                "payload": payload,
                "timestamp": int(time.time()),
            }
        )
        self.db.guardar_datos(CLAVE_COLA_PENDIENTE, cola, marcar_sync=False)
        self.db.registrar_estado_conexion(False, "Guardado sin conexión: pendiente de sincronizar")

    def sincronizar_pendientes(self) -> int:
        """Envía a la API las operaciones guardadas sin conexión; devuelve cuántas se sincronizaron."""
        cola_actual = self.db.obtener_datos(CLAVE_COLA_PENDIENTE, por_defecto=[])
        if not isinstance(cola_actual, list) or not cola_actual:
            return 0

        restantes: list[dict[str, Any]] = []
        enviadas = 0

        for op in cola_actual:
            if not isinstance(op, dict):
                continue
            accion = op.get("accion")
            payload = op.get("payload") if isinstance(op.get("payload"), dict) else {}
            pid = op.get("prenda_id")

            try:
                if accion == "create":
                    resp = self.client.post(self.resource_path, json_data=payload)
                    raw = resp.get("data", resp) if isinstance(resp, dict) else {}
                    creada = PrendaModel.from_dict(raw if isinstance(raw, dict) else {})
                    if pid is not None and str(pid).startswith("temp_"):
                        self._actualizar_item_en_cache(None, es_eliminacion=True, prenda_id=pid, marcar_sync=False)
                    self._actualizar_item_en_cache(creada, es_eliminacion=False, marcar_sync=True)
                    enviadas += 1
                elif accion == "update" and pid is not None:
                    resp = self.client.put(f"{self.resource_path}/{pid}", json_data=payload)
                    raw = resp.get("data", resp) if isinstance(resp, dict) else {}
                    actualizada = PrendaModel.from_dict(raw if isinstance(raw, dict) else {})
                    if actualizada.id is None:
                        actualizada.id = pid
                    self._actualizar_item_en_cache(actualizada, es_eliminacion=False, marcar_sync=True)
                    enviadas += 1
                elif accion == "delete" and pid is not None:
                    self.client.delete(f"{self.resource_path}/{pid}")
                    self._actualizar_item_en_cache(None, es_eliminacion=True, prenda_id=pid, marcar_sync=True)
                    enviadas += 1
            except ApiConnectionError:
                restantes.append(op)
                for pendiente in cola_actual[cola_actual.index(op) + 1 :]:
                    if isinstance(pendiente, dict):
                        restantes.append(pendiente)
                break

        self.db.guardar_datos(CLAVE_COLA_PENDIENTE, restantes, marcar_sync=len(restantes) == 0)
        return enviadas

    # ------------------------------------------------------------------
    # Operaciones CRUD
    # ------------------------------------------------------------------
    def list_prendas(
        self, params: dict[str, Any] | None = None
    ) -> tuple[list[PrendaModel], dict[str, Any]]:
        clean_params = {k: v for k, v in (params or {}).items() if v not in (None, "")}
        try:
            self.sincronizar_pendientes()
            response: Any = self.client.get(self.resource_path, params=clean_params or None)
            items_dict, meta = self._extraer_items_y_meta(response)

            if not clean_params:
                self.db.guardar_datos(
                    self._cache_key,
                    {"items": items_dict, "meta": meta},
                    marcar_sync=True,
                )
            else:
                self.db.registrar_estado_conexion(True, "Sincronizado con la API")

            prendas = [PrendaModel.from_dict(item) for item in items_dict]
            return prendas, meta

        except ApiConnectionError:
            self.db.registrar_estado_conexion(False, "Sin conexión: mostrando datos locales en SQLite")
            cached = self.db.obtener_datos(self._cache_key, por_defecto={})

            if isinstance(cached, dict):
                items_locales = [i for i in cached.get("items", []) if isinstance(i, dict)]
                meta_local = dict(cached.get("meta") or {})
            elif isinstance(cached, list):
                items_locales = [i for i in cached if isinstance(i, dict)]
                meta_local = {}
            else:
                items_locales = []
                meta_local = {}

            filtrados = self._filtrar_cache(items_locales, clean_params)
            meta_local["desde_cache"] = True
            meta_local["total_local"] = len(filtrados)
            prendas_locales = [PrendaModel.from_dict(item) for item in filtrados]
            return prendas_locales, meta_local

    def create_prenda(self, prenda: PrendaModel) -> PrendaModel:
        payload = prenda.to_payload()
        try:
            response: Any = self.client.post(self.resource_path, json_data=payload)
            raw = response.get("data", response) if isinstance(response, dict) else {}
            creada = PrendaModel.from_dict(raw if isinstance(raw, dict) else {})
            self._actualizar_item_en_cache(creada, es_eliminacion=False, marcar_sync=True)
            return creada
        except ApiConnectionError:
            temp_id = prenda.id if prenda.id is not None else f"temp_{int(time.time() * 1000)}"
            local_prenda = PrendaModel.from_dict({**payload, "id": temp_id})
            self._actualizar_item_en_cache(local_prenda, es_eliminacion=False, marcar_sync=False)
            self._encolar_operacion("create", payload, prenda_id=temp_id)
            return local_prenda

    def update_prenda(self, prenda_id: int | str, prenda: PrendaModel) -> PrendaModel:
        payload = prenda.to_payload()
        try:
            response: Any = self.client.put(
                f"{self.resource_path}/{prenda_id}",
                json_data=payload,
            )
            raw = response.get("data", response) if isinstance(response, dict) else {}
            actualizada = PrendaModel.from_dict(raw if isinstance(raw, dict) else {})
            if actualizada.id is None:
                actualizada.id = prenda_id
            self._actualizar_item_en_cache(actualizada, es_eliminacion=False, marcar_sync=True)
            return actualizada
        except ApiConnectionError:
            local_prenda = PrendaModel.from_dict({**payload, "id": prenda_id})
            self._actualizar_item_en_cache(local_prenda, es_eliminacion=False, marcar_sync=False)
            self._encolar_operacion("update", payload, prenda_id=prenda_id)
            return local_prenda

    def delete_prenda(self, prenda_id: int | str) -> None:
        try:
            self.client.delete(f"{self.resource_path}/{prenda_id}")
            self._actualizar_item_en_cache(None, es_eliminacion=True, prenda_id=prenda_id, marcar_sync=True)
        except ApiConnectionError:
            self._actualizar_item_en_cache(None, es_eliminacion=True, prenda_id=prenda_id, marcar_sync=False)
            self._encolar_operacion("delete", {}, prenda_id=prenda_id)