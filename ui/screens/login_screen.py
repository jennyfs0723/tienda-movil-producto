from typing import Callable

import flet as ft

from models import UserModel
from services.api_client import (
    ApiConnectionError,
    ApiError,
    ApiValidationError,
)
from services.auth_service import AuthService
from ui.components import BannerEstado, CajaCarga, PaletaApp
from validators import validate_email, validate_password


class PantallaLogin(ft.Container):
    """Pantalla de inicio de sesión conectada a la API v1."""

    def __init__(
        self,
        page: ft.Page,
        auth_service: AuthService,
        on_login_success: Callable[[str, UserModel], None],
    ):
        self._page = page
        self.auth_service = auth_service
        self.on_login_success = on_login_success

        self.email_field = ft.TextField(
            label="Correo electrónico",
            hint_text="correo@ejemplo.com",
            prefix_icon=ft.Icons.EMAIL_OUTLINED,
            keyboard_type=ft.KeyboardType.EMAIL,
            border=ft.InputBorder.OUTLINE,
            autofocus=True,
        )
        self.password_field = ft.TextField(
            label="Contraseña",
            hint_text="Ingresa tu contraseña",
            prefix_icon=ft.Icons.LOCK_OUTLINE,
            password=True,
            can_reveal_password=True,
            border=ft.InputBorder.OUTLINE,
            on_submit=self._handle_submit,
        )
        self.banner_estado = BannerEstado(on_retry=self._retry_login)
        self.caja_carga = CajaCarga("Validando credenciales...")
        self.submit_button = ft.FilledButton(
            content=ft.Text("Ingresar", weight=ft.FontWeight.W_500),
            icon=ft.Icons.ARROW_FORWARD,
            bgcolor=PaletaApp.AQUA_PRIMARY,
            color=ft.Colors.WHITE,
            style=ft.ButtonStyle(
                shape=ft.RoundedRectangleBorder(radius=8),
                elevation=0,
            ),
            on_click=self._handle_submit,
            height=44,
        )

        card = ft.Container(
            content=ft.Column(
                controls=[
                    ft.Row(
                        controls=[
                            ft.Container(
                                content=ft.Icon(
                                    ft.Icons.CHECKROOM_OUTLINED,
                                    size=24,
                                    color=PaletaApp.AQUA_PRIMARY,
                                ),
                                padding=10,
                                border_radius=10,
                                bgcolor=PaletaApp.AQUA_SOFT,
                            ),
                            ft.Column(
                                controls=[
                                    ft.Text(
                                        "Tienda Móvil",
                                        size=20,
                                        weight=ft.FontWeight.BOLD,
                                        color=PaletaApp.INK_DARK,
                                    ),
                                    ft.Text(
                                        "Acceso sincronizado con API v1",
                                        size=12,
                                        color=PaletaApp.INK_MUTED,
                                    ),
                                ],
                                spacing=2,
                                expand=True,
                            ),
                        ],
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    ft.Divider(height=10, color=PaletaApp.BORDER_SOFT),
                    self.banner_estado,
                    self.email_field,
                    self.password_field,
                    self.caja_carga,
                    self.submit_button,
                ],
                spacing=14,
                tight=True,
            ),
            width=400,
            padding=24,
            bgcolor=PaletaApp.BONE_CARD,
            border_radius=14,
            border=ft.Border.all(1, PaletaApp.BORDER_SOFT),
        )

        super().__init__(
            content=ft.Column(
                controls=[card],
                alignment=ft.MainAxisAlignment.CENTER,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                expand=True,
            ),
            bgcolor=PaletaApp.BONE_LIGHT,
            padding=20,
            expand=True,
        )

    def _clear_errors(self) -> None:
        self.email_field.error_text = None
        self.password_field.error_text = None
        self.banner_estado.ocultar()

    def _set_loading(self, loading: bool) -> None:
        self.email_field.disabled = loading
        self.password_field.disabled = loading
        self.submit_button.disabled = loading
        self.caja_carga.establecer_cargando(loading)
        self._page.update()

    def _retry_login(self) -> None:
        self._submit_credentials()

    def _handle_submit(self, _e: ft.ControlEvent) -> None:
        self._submit_credentials()

    def _submit_credentials(self) -> None:
        self._clear_errors()

        email_val = (self.email_field.value or "").strip()
        password_val = self.password_field.value or ""

        email_err = validate_email(email_val)
        pass_err = validate_password(password_val, min_len=6)

        if email_err:
            self.email_field.error_text = email_err
        if pass_err:
            self.password_field.error_text = pass_err

        if email_err or pass_err:
            self._page.update()
            return

        self._set_loading(True)
        try:
            token, user = self.auth_service.login(email=email_val, password=password_val)
            if not token:
                self._set_loading(False)
                self.banner_estado.mostrar(
                    "El servidor respondió sin un token de acceso válido.",
                    nivel="error",
                )
                self._page.update()
                return

            self._set_loading(False)
            self.on_login_success(token, user)
        except ApiValidationError as exc:
            self._set_loading(False)
            for field_name, messages in exc.field_errors.items():
                first_msg = messages[0] if messages else None
                if field_name == "email":
                    self.email_field.error_text = first_msg
                elif field_name == "password":
                    self.password_field.error_text = first_msg
            self.banner_estado.mostrar(exc.message, nivel="warning")
            self._page.update()
        except ApiConnectionError as exc:
            self._set_loading(False)
            self.banner_estado.mostrar(exc.message, nivel="error", on_retry=self._retry_login)
            self._page.update()
        except ApiError as exc:
            self._set_loading(False)
            self.banner_estado.mostrar(exc.message, nivel="error")
            self._page.update()