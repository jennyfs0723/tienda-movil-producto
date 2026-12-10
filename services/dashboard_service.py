from __future__ import annotations

from typing import Any

from database.local_db import LocalDatabase, local_db
from services.api_client import ApiClient, ApiConnectionError, ApiError


class DashboardService:
    """Consulta resumen y departamentos con respaldo local en SQLite sin conexión."""

    def __init__(
        self,
        client: ApiClient,
        summary_path: str = "dashboard",
        departamentos_path: str = "departamentos",
        db: LocalDatabase | None = None,
    ):
        self.client = client
        self.summary_path = summary_path.strip("/")
        self.departamentos_path = departamentos_path.strip("/")
        self.db = db or local_db
        self._summary_cache_key = f"{self.summary_path}_summary"
        self._deptos_cache_key = f"{self.departamentos_path}_listado"

    # ------------------------------------------------------------------
    # Normalización de respuestas de la API
    # ------------------------------------------------------------------
    @staticmethod
    def _normalizar_summary(response: Any) -> dict[str, Any]:
        if isinstance(response, dict):
            if isinstance(response.get("data"), dict):
                return response["data"]
            return response
        return {}

    @staticmethod
    def _normalizar_departamentos(response: Any) -> list[dict[str, Any]]:
        if isinstance(response, dict):
            data = response.get("data")
            if data is None and isinstance(response.get("departamentos"), list):
                data = response.get("departamentos")
            if data is None:
                data = response
            if isinstance(data, list):
                return [x for x in data if isinstance(x, dict)]
        elif isinstance(response, list):
            return [x for x in response if isinstance(x, dict)]
        return []

    # ------------------------------------------------------------------
    # Consultas con caché offline
    # ------------------------------------------------------------------
    def _solicitar_summary(self, params: dict[str, Any]) -> Any:
        try:
            return self.client.get(self.summary_path, params=params or None)
        except ApiError as exc:
            if exc.status_code == 404 and self.summary_path != "resumen":
                return self.client.get("resumen", params=params or None)
            raise

    def get_summary(self, params: dict[str, Any] | None = None) -> dict[str, Any]:
        clean_params = {k: v for k, v in (params or {}).items() if v not in (None, "")}
        try:
            response = self._solicitar_summary(clean_params)
            resumen = self._normalizar_summary(response)

            if not clean_params:
                self.db.guardar_datos(self._summary_cache_key, resumen, marcar_sync=True)
            else:
                self.db.registrar_estado_conexion(True, "Sincronizado con la API")

            return resumen
        except ApiConnectionError:
            self.db.registrar_estado_conexion(False, "Sin conexión: mostrando resumen en SQLite")
            cached = self.db.obtener_datos(self._summary_cache_key, por_defecto={})
            return cached if isinstance(cached, dict) else {}

    def get_departamentos(self) -> list[dict[str, Any]]:
        try:
            response: Any = self.client.get(self.departamentos_path)
            deptos = self._normalizar_departamentos(response)
            self.db.guardar_datos(self._deptos_cache_key, deptos, marcar_sync=True)
            return deptos
        except ApiConnectionError:
            self.db.registrar_estado_conexion(False, "Sin conexión: mostrando departamentos en SQLite")
            cached = self.db.obtener_datos(self._deptos_cache_key, por_defecto=[])
            return [x for x in cached if isinstance(x, dict)] if isinstance(cached, list) else []