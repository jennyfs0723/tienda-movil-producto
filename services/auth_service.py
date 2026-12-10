from typing import Any

from database.local_db import LocalDatabase, local_db
from models import UserModel
from services.api_client import ApiClient, ApiConnectionError, ApiError


class AuthService:
    def __init__(
        self,
        client: ApiClient,
        token_endpoint: str = "con-token",
        db: LocalDatabase | None = None,
    ):
        self.client = client
        self.token_endpoint = token_endpoint.strip("/")
        self.db = db or local_db
        self._user_cache_key = "auth_usuario"

    def login(
        self,
        email: str,
        password: str,
        device_name: str = "flet-mobile",
    ) -> tuple[str, UserModel]:
        payload = {
            "email": email.strip(),
            "password": password,
            "device_name": device_name,
        }
        try:
            data: Any = self.client.post(self.token_endpoint, json_data=payload)
        except ApiError as exc:
            if exc.status_code == 404 and self.token_endpoint != "login":
                data = self.client.post("login", json_data=payload)
            else:
                raise

        token = ""
        user_raw: dict[str, Any] = {}

        if isinstance(data, dict):
            nested_data = data.get("data") if isinstance(data.get("data"), dict) else {}
            token = str(
                data.get("token")
                or data.get("access_token")
                or nested_data.get("token")
                or nested_data.get("access_token")
                or ""
            ).strip()

            if isinstance(data.get("user"), dict):
                user_raw = data["user"]
            elif isinstance(nested_data.get("user"), dict):
                user_raw = nested_data["user"]
            elif nested_data:
                user_raw = nested_data

        if token:
            self.client.set_token(token)

        user = (
            UserModel.from_dict(user_raw)
            if user_raw
            else UserModel(id="", name="", email=email.strip(), role="user")
        )
        self.db.guardar_datos(
            self._user_cache_key,
            user.to_dict() if hasattr(user, "to_dict") else {"email": user.email, "role": user.role},
            marcar_sync=True,
        )
        return token, user

    def get_current_user(self) -> UserModel:
        try:
            data: Any = self.client.get("me")
            user_raw = data.get("user", data.get("data", data)) if isinstance(data, dict) else {}
            if not isinstance(user_raw, dict):
                user_raw = {}
            user = UserModel.from_dict(user_raw)
            self.db.guardar_datos(
                self._user_cache_key,
                user.to_dict() if hasattr(user, "to_dict") else user_raw,
                marcar_sync=True,
            )
            return user
        except ApiConnectionError:
            self.db.registrar_estado_conexion(False, "Sin conexión: usando perfil local")
            cached = self.db.obtener_datos(self._user_cache_key, por_defecto={})
            if isinstance(cached, dict) and cached:
                return UserModel.from_dict(cached)
            raise

    def logout(self) -> None:
        try:
            self.client.post("logout")
        except ApiError:
            pass
        finally:
            self.client.clear_token()
            self.db.guardar_datos(self._user_cache_key, {}, marcar_sync=False)