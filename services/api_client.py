from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Callable

import requests

from config import API_BASE_URL, MAX_RETRIES, REQUEST_TIMEOUT


class ApiError(Exception):
    def __init__(self, message: str, status_code: int | None = None, data: Any = None):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.data = data


class ApiConnectionError(ApiError):
    pass


class ApiUnauthorizedError(ApiError):
    pass


class ApiForbiddenError(ApiError):
    pass


class ApiValidationError(ApiError):
    def __init__(
        self,
        message: str,
        field_errors: dict[str, list[str]] | None = None,
        status_code: int = 422,
        data: Any = None,
    ):
        super().__init__(message, status_code=status_code, data=data)
        self.field_errors: dict[str, list[str]] = field_errors or {}


@dataclass
class ApiClient:
    base_url: str = API_BASE_URL.rstrip("/")
    timeout: float = REQUEST_TIMEOUT
    max_retries: int = MAX_RETRIES
    token: str | None = None
    on_unauthorized: Callable[[ApiUnauthorizedError], None] | None = field(default=None, repr=False)
    on_error: Callable[[ApiError, dict[str, Any]], None] | None = field(default=None, repr=False)
    _session: requests.Session = field(default_factory=requests.Session, repr=False)

    def __post_init__(self) -> None:
        self.base_url = (self.base_url or "").rstrip("/")

    def set_token(self, token: str | None) -> None:
        self.token = token.strip() if token else None

    def clear_token(self) -> None:
        self.token = None

    def _build_headers(self, extra_headers: dict[str, str] | None = None) -> dict[str, str]:
        headers: dict[str, str] = {
            "Accept": "application/json",
            "Content-Type": "application/json",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        if extra_headers:
            headers.update(extra_headers)
        return headers

    def _build_url(self, endpoint: str) -> str:
        path = (endpoint or "").lstrip("/")
        return f"{self.base_url}/{path}" if path else self.base_url

    def _notificar_error(self, error: ApiError, contexto: dict[str, Any]) -> None:
        if callable(self.on_error):
            try:
                self.on_error(error, contexto)
            except Exception:
                pass

    def request(
        self,
        method: str,
        endpoint: str,
        params: dict[str, Any] | None = None,
        json_data: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> Any:
        method_upper = method.upper()
        url = self._build_url(endpoint)
        intentos = max(int(self.max_retries), 0) + 1
        contexto = {"method": method_upper, "endpoint": endpoint, "url": url}

        for intento in range(intentos):
            try:
                response = self._session.request(
                    method=method_upper,
                    url=url,
                    params=params,
                    json=json_data,
                    headers=self._build_headers(headers),
                    timeout=self.timeout,
                )
                return self._handle_response(response, contexto)

            except requests.Timeout as exc:
                if intento < intentos - 1:
                    time.sleep(0.4 * (intento + 1))
                    continue
                err = ApiConnectionError(
                    "La conexión tardó demasiado tiempo en responder. Verifica tu red o reintenta.",
                    status_code=None,
                )
                self._notificar_error(err, {**contexto, "tipo": "timeout"})
                raise err from exc

            except requests.RequestException as exc:
                if intento < intentos - 1:
                    time.sleep(0.4 * (intento + 1))
                    continue
                err = ApiConnectionError(
                    "No fue posible conectar con el servidor. Revisa tu conexión a internet o reintenta.",
                    status_code=None,
                )
                self._notificar_error(err, {**contexto, "tipo": "connection_error"})
                raise err from exc

    def _handle_response(self, response: requests.Response, contexto: dict[str, Any]) -> Any:
        payload: Any = None
        if response.content:
            try:
                payload = response.json()
            except ValueError:
                payload = response.text

        status = response.status_code
        contexto_resp = {**contexto, "status_code": status}

        if 200 <= status < 300:
            return payload

        default_msg = (
            payload.get("message")
            if isinstance(payload, dict) and payload.get("message")
            else f"Error del servidor (código {status})."
        )

        if status == 401:
            err = ApiUnauthorizedError(
                default_msg
                if isinstance(payload, dict) and payload.get("message")
                else "Tu sesión venció o el token no es válido.",
                status_code=401,
                data=payload,
            )
            self._notificar_error(err, {**contexto_resp, "tipo": "unauthorized"})
            if callable(self.on_unauthorized):
                try:
                    self.on_unauthorized(err)
                except Exception:
                    pass
            raise err

        if status == 403:
            err = ApiForbiddenError(
                default_msg
                if isinstance(payload, dict) and payload.get("message")
                else "No tienes permisos para realizar esta acción.",
                status_code=403,
                data=payload,
            )
            self._notificar_error(err, {**contexto_resp, "tipo": "forbidden"})
            raise err

        if status == 422:
            raw_errors = payload.get("errors", {}) if isinstance(payload, dict) else {}
            normalized_errors: dict[str, list[str]] = {}
            if isinstance(raw_errors, dict):
                for field_name, msgs in raw_errors.items():
                    if isinstance(msgs, list):
                        normalized_errors[str(field_name)] = [str(m) for m in msgs]
                    elif msgs:
                        normalized_errors[str(field_name)] = [str(msgs)]
            err = ApiValidationError(
                default_msg,
                field_errors=normalized_errors,
                status_code=422,
                data=payload,
            )
            self._notificar_error(err, {**contexto_resp, "tipo": "validation_error"})
            raise err

        err = ApiError(str(default_msg), status_code=status, data=payload)
        self._notificar_error(err, {**contexto_resp, "tipo": "api_error"})
        raise err

    def get(self, endpoint: str, params: dict[str, Any] | None = None) -> Any:
        return self.request("GET", endpoint, params=params)

    def post(self, endpoint: str, json_data: dict[str, Any] | None = None) -> Any:
        return self.request("POST", endpoint, json_data=json_data)

    def put(self, endpoint: str, json_data: dict[str, Any] | None = None) -> Any:
        return self.request("PUT", endpoint, json_data=json_data)

    def patch(self, endpoint: str, json_data: dict[str, Any] | None = None) -> Any:
        return self.request("PATCH", endpoint, json_data=json_data)

    def delete(self, endpoint: str, params: dict[str, Any] | None = None) -> Any:
        return self.request("DELETE", endpoint, params=params)