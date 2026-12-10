import re
from datetime import datetime

_TEXT_SAFE_RE = re.compile(r"^[a-zA-Z0-9áéíóúÁÉÍÓÚñÑüÜ\s\-\._/&']+$")
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def validate_text(
    value: str | None,
    field_label: str,
    min_len: int = 2,
    max_len: int = 120,
    allow_special: bool = False,
) -> str | None:
    text = (value or "").strip()
    if not text:
        return f"{field_label} es obligatorio."
    if len(text) < min_len:
        return f"{field_label} debe tener al menos {min_len} caracteres."
    if len(text) > max_len:
        return f"{field_label} no puede superar {max_len} caracteres."
    if not allow_special and not _TEXT_SAFE_RE.match(text):
        return f"{field_label} contiene caracteres especiales no permitidos."
    return None


def validate_number(
    value: str | int | float | None,
    field_label: str,
    allow_float: bool = True,
    min_value: float = 0.0,
) -> str | None:
    raw = "" if value is None else str(value).strip().replace(",", ".")
    if raw == "":
        return f"{field_label} es obligatorio."
    try:
        num = float(raw)
    except ValueError:
        return f"{field_label} debe ser un número válido (no se permiten letras ni símbolos)."
    if not allow_float and not num.is_integer():
        return f"{field_label} debe ser un número entero."
    if num < min_value:
        return f"{field_label} debe ser mayor o igual a {min_value}."
    return None


def validate_date_iso(value: str | None, field_label: str = "Fecha") -> str | None:
    text = (value or "").strip()
    if not text:
        return f"Selecciona una {field_label.lower()} usando el selector de fecha."
    try:
        datetime.strptime(text, "%Y-%m-%d")
        return None
    except ValueError:
        return f"{field_label} debe tener un formato válido (YYYY-MM-DD)."


def validate_selection(value: str | int | None, field_label: str) -> str | None:
    if value is None or str(value).strip() == "":
        return f"Selecciona una opción para {field_label.lower()}."
    return None


def validate_email(value: str | None) -> str | None:
    text = (value or "").strip()
    if not text:
        return "El correo electrónico es obligatorio."
    if not _EMAIL_RE.match(text):
        return "Ingresa un correo electrónico válido."
    return None


def validate_password(value: str | None, min_len: int = 6) -> str | None:
    text = value or ""
    if not text:
        return "La contraseña es obligatoria."
    if len(text) < min_len:
        return f"La contraseña debe tener al menos {min_len} caracteres."
    return None