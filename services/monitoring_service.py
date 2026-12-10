from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable

import requests

from services.api_client import ApiError, ApiUnauthorizedError

try:
    import sentry_sdk  # type: ignore
except ImportError:
    sentry_sdk = None


class MonitoringService:
    """Envía eventos y errores de la aplicación móvil a Sentry y Better Stack."""

    def __init__(
        self,
        sentry_dsn: str | None = None,
        betterstack_url: str | None = None,
        betterstack_token: str | None = None,
        environment: str | None = None,
    ) -> None:
        self.sentry_dsn = (
            sentry_dsn
            or os.getenv("SENTRY_DSN")
            or os.getenv("SENTRY_LARAVEL_DSN")
            or ""
        ).strip()
        self.betterstack_url = (
            betterstack_url
            or os.getenv("BETTERSTACK_INGESTING_HOST")
            or os.getenv("BETTERSTACK_LOGS_URL")
            or "https://in.logs.betterstack.com"
        ).strip().rstrip("/")
        self.betterstack_token = (
            betterstack_token
            or os.getenv("BETTERSTACK_SOURCE_TOKEN")
            or os.getenv("BETTERSTACK_TOKEN")
            or ""
        ).strip()
        self.environment = (
            environment
            or os.getenv("APP_ENV")
            or "production"
        ).strip()
        self._sentry_initialized = False
        self._init_sentry()

    # ------------------------------------------------------------------
    # Inicialización de Sentry
    # ------------------------------------------------------------------
    def _init_sentry(self) -> None:
        if not self.sentry_dsn or sentry_sdk is None or self._sentry_initialized:
            return
        try:
            traces_rate = float(os.getenv("SENTRY_TRACES_SAMPLE_RATE", "1.0"))
        except ValueError:
            traces_rate = 1.0

        try:
            sentry_sdk.init(
                dsn=self.sentry_dsn,
                environment=self.environment,
                traces_sample_rate=traces_rate,
            )
            self._sentry_initialized = True
        except Exception:
            pass

    # ------------------------------------------------------------------
    # Construcción y despacho de eventos
    # ------------------------------------------------------------------
    def _construir_log(
        self,
        error_type: str,
        message: str,
        contexto: dict[str, Any] | None = None,
        status_code: int | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": "error",
            "app": "tienda-movil-producto",
            "environment": self.environment,
            "error_type": error_type,
            "message": message,
            "context": contexto or {},
        }
        if status_code is not None:
            payload["status_code"] = status_code
        return payload

    def _capturar_en_sentry(
        self,
        exc: Exception,
        contexto: dict[str, Any],
        status_code: int | None = None,
    ) -> None:
        if not self._sentry_initialized or sentry_sdk is None:
            return
        try:
            with sentry_sdk.push_scope() as scope:
                for k, v in contexto.items():
                    scope.set_extra(str(k), v)
                if status_code is not None:
                    scope.set_tag("http_status", str(status_code))
                sentry_sdk.capture_exception(exc)
        except Exception:
            pass

    def _enviar_betterstack(self, log_data: dict[str, Any]) -> None:
        if not self.betterstack_url or not self.betterstack_token:
            return
        try:
            requests.post(
                self.betterstack_url,
                data=json.dumps(log_data, ensure_ascii=False, default=str),
                headers={
                    "Authorization": f"Bearer {self.betterstack_token}",
                    "Content-Type": "application/json",
                },
                timeout=5.0,
            )
        except Exception:
            # En modo sin conexión o red inestable no se debe bloquear la UI de Flet.
            pass

    def registrar_error_api(self, error: ApiError, contexto: dict[str, Any] | None = None) -> None:
        ctx = contexto or {}
        payload_log = self._construir_log(
            error_type=type(error).__name__,
            message=error.message,
            contexto=ctx,
            status_code=error.status_code,
        )
        self._capturar_en_sentry(error, ctx, status_code=error.status_code)
        self._enviar_betterstack(payload_log)

    def registrar_excepcion(self, exc: Exception, contexto: dict[str, Any] | None = None) -> None:
        ctx = contexto or {}
        payload_log = self._construir_log(
            error_type=type(exc).__name__,
            message=str(exc),
            contexto=ctx,
        )
        self._capturar_en_sentry(exc, ctx)
        self._enviar_betterstack(payload_log)


@dataclass
class SessionManager:
    """Gestiona vencimiento de token (401) sin cerrar la app."""

    on_session_expired_ui: Callable[[str], None] | None = None
    clear_token_cb: Callable[[], None] | None = None
    _notified: bool = False

    def reset_notified(self) -> None:
        self._notified = False

    def handle_unauthorized(self, error: ApiUnauthorizedError) -> None:
        if callable(self.clear_token_cb):
            try:
                self.clear_token_cb()
            except Exception:
                pass

        if self._notified:
            return
        self._notified = True

        mensaje = error.message or "Tu sesión venció. Inicia sesión nuevamente para continuar."
        if callable(self.on_session_expired_ui):
            try:
                self.on_session_expired_ui(mensaje)
            except Exception:
                pass