import os
from dataclasses import dataclass
from pathlib import Path


def _cargar_archivo_env(ruta_archivo: str = "env.production") -> None:
    ruta = Path(__file__).resolve().parent / ruta_archivo
    if not ruta.exists():
        return
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        clave, valor = linea.split("=", 1)
        clave = clave.strip()
        valor = valor.strip().strip('"').strip("'")
        if clave:
            os.environ.setdefault(clave, valor)


_cargar_archivo_env("env.production")


@dataclass
class ConfiguracionApp:
    """Configuración centralizada de la aplicación Flet y su API v1."""

    api_base_url: str = "https://api-practica-production-298b2712.up.railway.app/api/v1"
    token_endpoint: str = "con-token"
    request_timeout: float = 15.0
    max_retries: int = 2

    @classmethod
    def from_env(cls) -> "ConfiguracionApp":
        base_url = (
            os.getenv("API_BASE_URL")
            or os.getenv("FLET_API_BASE_URL")
            or cls.api_base_url
        ).strip().rstrip("/")

        token_ep = (
            os.getenv("API_TOKEN_ENDPOINT")
            or cls.token_endpoint
        ).strip().strip("/")

        timeout_raw = os.getenv("API_TIMEOUT", str(cls.request_timeout))
        retries_raw = os.getenv("API_MAX_RETRIES", str(cls.max_retries))

        try:
            timeout = max(float(timeout_raw), 2.0)
        except ValueError:
            timeout = cls.request_timeout

        try:
            max_retries = max(int(retries_raw), 0)
        except ValueError:
            max_retries = cls.max_retries

        return cls(
            api_base_url=base_url,
            token_endpoint=token_ep,
            request_timeout=timeout,
            max_retries=max_retries,
        )


AppConfig = ConfiguracionApp

_cfg = ConfiguracionApp.from_env()
API_BASE_URL: str = _cfg.api_base_url
TOKEN_ENDPOINT: str = _cfg.token_endpoint
REQUEST_TIMEOUT: float = _cfg.request_timeout
MAX_RETRIES: int = _cfg.max_retries