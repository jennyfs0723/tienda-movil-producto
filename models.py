from dataclasses import dataclass, field
from typing import Any


def _parse_int_id(value: Any) -> int | None:
    """Convierte un ID a int si representa un entero positivo; si no, retorna None."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value > 0 else None
    text = str(value).strip()
    if text.isdigit():
        parsed = int(text)
        return parsed if parsed > 0 else None
    return None


def _parse_int_amount(value: Any, default: int = 0) -> int:
    """Convierte cantidades o stock a entero de forma segura."""
    if value is None or isinstance(value, bool):
        return default
    try:
        return int(float(str(value).strip().replace(",", ".")))
    except (TypeError, ValueError):
        return default


def _parse_float_price(value: Any, default: float = 0.0) -> float:
    """Convierte precios a float de forma segura."""
    if value is None or isinstance(value, bool):
        return default
    try:
        return float(str(value).strip().replace(",", "."))
    except (TypeError, ValueError):
        return default


@dataclass
class UserModel:
    """Representa al usuario autenticado en la API."""

    id: int | str
    name: str
    email: str
    role: str = "user"

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "UserModel":
        if not isinstance(data, dict):
            return cls(id="", name="", email="", role="user")
        role_val = data.get("role") or data.get("rol") or "user"
        return cls(
            id=data.get("id", ""),
            name=str(data.get("name") or data.get("nombre") or "").strip(),
            email=str(data.get("email") or data.get("correo") or "").strip(),
            role=str(role_val).strip() or "user",
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "email": self.email,
            "role": self.role,
        }

    def is_admin(self) -> bool:
        return self.role.lower() == "admin"


@dataclass
class PrendaModel:
    """Modelo de Prenda: nombre, marca, tipo y precio."""

    id: int | str | None = None
    nombre: str = ""
    marca: str = ""
    tipo: str = ""
    precio: float = 0.0
    extra: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "PrendaModel":
        if not isinstance(data, dict):
            return cls()
        raw_precio = data.get("precio", data.get("price", 0))
        return cls(
            id=data.get("id"),
            nombre=str(data.get("nombre") or data.get("name") or "").strip(),
            marca=str(data.get("marca") or data.get("brand") or "").strip(),
            tipo=str(data.get("tipo") or data.get("type") or "").strip(),
            precio=_parse_float_price(raw_precio, default=0.0),
            extra=dict(data),
        )

    def to_payload(self) -> dict[str, Any]:
        return {
            "nombre": self.nombre.strip(),
            "marca": self.marca.strip(),
            "tipo": self.tipo.strip(),
            "precio": self.precio,
        }


@dataclass
class VarianteModel:
    """Modelo de Variante / Clasificación: prenda, talla (alfanumérica), color y stock."""

    id: int | str | None = None
    prenda_id: int | str | None = None
    talla: str = ""
    color: str = ""
    cantidad_disponible: int = 0
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def stock(self) -> int:
        return self.cantidad_disponible

    @stock.setter
    def stock(self, value: int) -> None:
        self.cantidad_disponible = _parse_int_amount(value, default=0)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "VarianteModel":
        if not isinstance(data, dict):
            return cls()

        raw_prenda = data.get("prenda_id")
        if raw_prenda is None:
            prenda_obj = data.get("prenda")
            if isinstance(prenda_obj, dict):
                raw_prenda = prenda_obj.get("id")
            elif prenda_obj is not None:
                raw_prenda = prenda_obj

        raw_cant = (
            data.get("cantidad_disponible")
            if data.get("cantidad_disponible") is not None
            else data.get("cantidad", data.get("stock", 0))
        )

        return cls(
            id=data.get("id"),
            prenda_id=raw_prenda,
            talla=str(data.get("talla") or data.get("size") or "").strip(),
            color=str(data.get("color") or "").strip(),
            cantidad_disponible=_parse_int_amount(raw_cant, default=0),
            extra=dict(data),
        )

    def to_payload(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "talla": str(self.talla or "").strip(),
            "color": str(self.color or "").strip(),
            "cantidad_disponible": _parse_int_amount(self.cantidad_disponible, default=0),
        }
        prenda_entero = _parse_int_id(self.prenda_id)
        if prenda_entero is not None:
            payload["prenda"] = prenda_entero
            payload["prenda_id"] = prenda_entero
        return payload