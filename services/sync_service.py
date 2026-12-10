from __future__ import annotations

from typing import Any

from database.local_db import LocalDatabase, local_db
from services.api_client import ApiClient, ApiConnectionError, ApiError

ENDPOINTS_CACHE: list[tuple[str, str, bool]] = [
    ("prendas", "prendas_listado", True),
    ("variantes", "variantes_listado", False),
    ("dashboard", "dashboard_summary", False),
    ("departamentos", "departamentos_listado", False),
]


class SyncService:
    """Coordina el estado de red, la última sincronización y la descarga de caché."""

    def __init__(
        self,
        client: ApiClient,
        db: LocalDatabase | None = None,
    ) -> None:
        self.client = client
        self.db = db or local_db

    # ------------------------------------------------------------------
    # Estado de conexión y sincronización
    # ------------------------------------------------------------------
    def obtener_estado(self) -> dict[str, Any]:
        estado = self.db.obtener_estado_sync()
        ultima = estado.get("ultima_sincronizacion")
        return {
            "en_linea": bool(estado.get("en_linea", True)),
            "ultima_sincronizacion": ultima,
            "ultima_sincronizacion_texto": ultima or "Aún sin sincronizar",
            "ultimo_mensaje": estado.get("ultimo_mensaje") or "",
        }

    def verificar_conexion(self) -> bool:
        try:
            self.client.get("prendas", params={"per_page": 1})
            self.db.registrar_estado_conexion(True, "Conectado con la API")
            return True
        except ApiConnectionError:
            self.db.registrar_estado_conexion(False, "Sin conexión a internet")
            return False
        except ApiError:
            # Si responde con 401/403/404, hay red y el servidor respondió
            self.db.registrar_estado_conexion(True, "Servidor accesible")
            return True

    # ------------------------------------------------------------------
    # Descarga de caché local
    # ------------------------------------------------------------------
    @staticmethod
    def _extraer_payload_cache(resp: Any, es_paginado: bool) -> Any:
        if es_paginado and isinstance(resp, dict):
            raw_data = resp.get("data", [])
            if isinstance(raw_data, list):
                items = [i for i in raw_data if isinstance(i, dict)]
            elif isinstance(raw_data, dict) and isinstance(raw_data.get("data"), list):
                items = [i for i in raw_data["data"] if isinstance(i, dict)]
            else:
                items = []
            meta = resp.get("meta") if isinstance(resp.get("meta"), dict) else {}
            return {"items": items, "meta": meta}

        if isinstance(resp, dict) and isinstance(resp.get("data"), dict):
            return resp["data"]
        if isinstance(resp, dict) and isinstance(resp.get("data"), list):
            return [i for i in resp["data"] if isinstance(i, dict)]
        return resp

    def sincronizar_todo(self) -> dict[str, Any]:
        """Descarga datos principales desde la API y los guarda en SQLite."""
        actualizados: list[str] = []
        errores: list[str] = []
        sin_red = False

        for endpoint, clave_cache, es_paginado in ENDPOINTS_CACHE:
            try:
                resp = self.client.get(endpoint)
                payload = self._extraer_payload_cache(resp, es_paginado)
                self.db.guardar_datos(clave_cache, payload, marcar_sync=True)
                actualizados.append(endpoint)
            except ApiConnectionError:
                sin_red = True
                errores.append(f"{endpoint}: sin conexión")
                break
            except ApiError as exc:
                errores.append(f"{endpoint}: {exc.message}")

        if sin_red:
            self.db.registrar_estado_conexion(False, "Sin conexión: datos locales activos")
            return {
                "ok": False,
                "en_linea": False,
                "actualizados": actualizados,
                "errores": errores,
                "estado": self.obtener_estado(),
            }

        if actualizados:
            self.db.registrar_estado_conexion(True, "Sincronización completada")

        return {
            "ok": len(errores) == 0,
            "en_linea": True,
            "actualizados": actualizados,
            "errores": errores,
            "estado": self.obtener_estado(),
        }