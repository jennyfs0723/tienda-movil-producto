import json
import os
from pathlib import Path
from typing import Any

import flet as ft

try:
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None


def _cargar_entorno_local() -> None:
    """Carga variables desde .env y env.production si existen en el proyecto."""
    if not callable(load_dotenv):
        return
    base_dir = Path(__file__).resolve().parent
    for nombre_archivo in (".env", "env.production"):
        ruta_env = base_dir / nombre_archivo
        if ruta_env.exists():
            load_dotenv(ruta_env, override=False)


_cargar_entorno_local()

from config import AppConfig  # noqa: E402
from models import PrendaModel, UserModel  # noqa: E402
from services.api_client import ApiClient, ApiError  # noqa: E402
from services.auth_service import AuthService  # noqa: E402
from services.dashboard_service import DashboardService  # noqa: E402
from services.monitoring_service import MonitoringService, SessionManager  # noqa: E402
from services.prendas_service import PrendasService  # noqa: E402
from services.sync_service import SyncService  # noqa: E402
from services.variantes_service import VariantesService  # noqa: E402
from ui.components import DialogoConfirmacion, PaletaApp  # noqa: E402
from ui.screens.clasificacion_screen import PantallaClasificacion  # noqa: E402
from ui.screens.dashboard_screen import PantallaDashboard  # noqa: E402
from ui.screens.historial_screen import PantallaHistorial  # noqa: E402
from ui.screens.login_screen import PantallaLogin  # noqa: E402
from ui.screens.prendas_screen import PantallaPrendas  # noqa: E402
from ui.screens.regla_negocio_screen import PantallaReglaNegocio  # noqa: E402
from ui.sync_badge import SyncStatusBanner  # noqa: E402

CLAVE_TOKEN_SESION = "tienda_movil_auth_token"
CLAVE_USUARIO_SESION = "tienda_movil_auth_user"
CLAVE_TEMA_SESION = "tienda_movil_theme_mode"


class AlmacenSesion:
    """Persiste token, usuario y preferencia de tema en el dispositivo."""

    def __init__(self, page: ft.Page):
        self._page = page
        base_dir = Path(
            os.getenv("FLET_APP_STORAGE_DATA")
            or os.getenv("APP_DATA_DIR")
            or os.getenv("APPDATA", ".")
        )
        self._ruta_respaldo = base_dir / "TiendaMovilFlet" / "session.json"

    # ------------------------------------------------------------------
    # Respaldo local en archivo JSON
    # ------------------------------------------------------------------
    def _leer_respaldo(self) -> dict[str, Any]:
        try:
            if self._ruta_respaldo.exists():
                data = json.loads(self._ruta_respaldo.read_text(encoding="utf-8"))
                return data if isinstance(data, dict) else {}
        except Exception:
            pass
        return {}

    def _escribir_respaldo(self, data: dict[str, Any]) -> None:
        try:
            self._ruta_respaldo.parent.mkdir(parents=True, exist_ok=True)
            self._ruta_respaldo.write_text(
                json.dumps(data, ensure_ascii=False),
                encoding="utf-8",
            )
        except Exception:
            pass

    @staticmethod
    def _usuario_a_dict(user: UserModel) -> dict[str, Any]:
        if hasattr(user, "to_dict") and callable(user.to_dict):
            data = user.to_dict()
            if isinstance(data, dict):
                return data

        campos = {
            "id": getattr(user, "id", None),
            "name": getattr(user, "name", None) or getattr(user, "nombre", None),
            "email": getattr(user, "email", None) or getattr(user, "correo", None),
            "role": getattr(user, "role", None) or getattr(user, "rol", None),
        }
        if any(v is not None and v != "" for v in campos.values()):
            return campos

        if hasattr(user, "__dict__"):
            return {
                k: v
                for k, v in vars(user).items()
                if not k.startswith("_") and isinstance(v, (str, int, float, bool, type(None)))
            }
        return {}

    # ------------------------------------------------------------------
    # Persistencia de sesión y tema
    # ------------------------------------------------------------------
    def guardar_sesion(self, token: str, user: UserModel) -> None:
        user_dict = self._usuario_a_dict(user)
        user_json = json.dumps(user_dict, ensure_ascii=False)
        try:
            self._page.client_storage.set(CLAVE_TOKEN_SESION, token)
            self._page.client_storage.set(CLAVE_USUARIO_SESION, user_json)
        except Exception:
            pass

        respaldo = self._leer_respaldo()
        respaldo["token"] = token
        respaldo["user"] = user_dict
        self._escribir_respaldo(respaldo)

    def obtener_sesion(self) -> tuple[str, UserModel | None]:
        token = ""
        user_raw: dict[str, Any] = {}
        try:
            stored_token = self._page.client_storage.get(CLAVE_TOKEN_SESION)
            stored_user = self._page.client_storage.get(CLAVE_USUARIO_SESION)
            if isinstance(stored_token, str):
                token = stored_token
            if isinstance(stored_user, str) and stored_user:
                parsed = json.loads(stored_user)
                if isinstance(parsed, dict):
                    user_raw = parsed
        except Exception:
            pass

        if not token:
            respaldo = self._leer_respaldo()
            token = str(respaldo.get("token") or "")
            if isinstance(respaldo.get("user"), dict):
                user_raw = respaldo["user"]

        user = UserModel.from_dict(user_raw) if (token and user_raw) else None
        return token, user

    def limpiar_sesion(self) -> None:
        try:
            self._page.client_storage.remove(CLAVE_TOKEN_SESION)
            self._page.client_storage.remove(CLAVE_USUARIO_SESION)
        except Exception:
            pass

        respaldo = self._leer_respaldo()
        respaldo.pop("token", None)
        respaldo.pop("user", None)
        self._escribir_respaldo(respaldo)

    def guardar_tema(self, modo: str) -> None:
        try:
            self._page.client_storage.set(CLAVE_TEMA_SESION, modo)
        except Exception:
            pass

        respaldo = self._leer_respaldo()
        respaldo["theme_mode"] = modo
        self._escribir_respaldo(respaldo)

    def obtener_tema(self) -> str:
        try:
            val = self._page.client_storage.get(CLAVE_TEMA_SESION)
            if val in ("light", "dark"):
                return val
        except Exception:
            pass

        respaldo = self._leer_respaldo()
        modo = str(respaldo.get("theme_mode") or "light")
        return modo if modo in ("light", "dark") else "light"


class AplicacionMovil:
    """Controlador principal de navegación, sesión y vistas en Flet."""

    def __init__(self, page: ft.Page):
        self.page = page
        self.config = AppConfig.from_env()
        self.sesion = AlmacenSesion(page)

        self._configurar_temas()
        self._inicializar_servicios()
        self._inicializar_controles_base()
        self._inicializar_pantallas()
        self._inicializar_navegacion()

    # ------------------------------------------------------------------
    # Inicialización de temas, servicios, controles y pantallas
    # ------------------------------------------------------------------
    def _configurar_temas(self) -> None:
        self.page.theme = ft.Theme(
            color_scheme_seed=PaletaApp.AQUA_PRIMARY,
            use_material3=True,
        )
        self.page.dark_theme = ft.Theme(
            color_scheme_seed=PaletaApp.AQUA_DARK,
            use_material3=True,
        )

    def _inicializar_servicios(self) -> None:
        self.monitoring = MonitoringService()
        self.session_manager = SessionManager(
            on_session_expired_ui=self._manejar_sesion_expirada,
        )
        self.api_client = ApiClient(
            base_url=self.config.api_base_url,
            timeout=self.config.request_timeout,
            max_retries=self.config.max_retries,
            on_unauthorized=self.session_manager.handle_unauthorized,
            on_error=self.monitoring.registrar_error_api,
        )
        self.session_manager.clear_token_cb = self.api_client.clear_token

        self.auth_service = AuthService(
            self.api_client,
            token_endpoint=self.config.token_endpoint,
        )
        self.prendas_service = PrendasService(self.api_client)
        self.variantes_service = VariantesService(self.api_client)
        self.dashboard_service = DashboardService(self.api_client)
        self.sync_service = SyncService(self.api_client)

    def _inicializar_controles_base(self) -> None:
        self.usuario_actual: UserModel | None = None
        self.indice_actual = 0
        self._destinos_activos: list[tuple[str, Any, Any, Any]] = []

        self.banner_sync = SyncStatusBanner(
            sync_service=self.sync_service,
            on_sync_click=self._sincronizar_y_refrescar,
        )
        self.cuerpo_vista = ft.Container(expand=True)
        self.contenedor_principal = ft.Column(
            controls=[
                self.banner_sync,
                self.cuerpo_vista,
            ],
            expand=True,
            spacing=12,
        )
        self.etiqueta_usuario = ft.Text("", size=12, color=PaletaApp.INK_MUTED)
        self.boton_tema = ft.IconButton(
            icon=ft.Icons.DARK_MODE_OUTLINED,
            icon_color=PaletaApp.AQUA_PRIMARY,
            tooltip="Cambiar tema",
            on_click=self._alternar_tema,
        )

    def _inicializar_pantallas(self) -> None:
        self.pantalla_dashboard = PantallaDashboard(
            page=self.page,
            dashboard_service=self.dashboard_service,
            prendas_service=self.prendas_service,
            on_unauthorized=self._manejar_sesion_expirada,
        )
        self.pantalla_prendas = PantallaPrendas(
            page=self.page,
            prendas_service=self.prendas_service,
            variantes_service=self.variantes_service,
            current_user=None,
            on_unauthorized=self._manejar_sesion_expirada,
            on_data_changed=self._notificar_cambio_datos,
        )
        self.pantalla_clasificacion = PantallaClasificacion(
            page=self.page,
            variantes_service=self.variantes_service,
            prendas_service=self.prendas_service,
            current_user=None,
            on_unauthorized=self._manejar_sesion_expirada,
            on_data_changed=self._notificar_cambio_datos,
        )
        self.pantalla_historial = PantallaHistorial(
            page=self.page,
            prendas_service=self.prendas_service,
            variantes_service=self.variantes_service,
            current_user=None,
            on_unauthorized=self._manejar_sesion_expirada,
            on_data_changed=self._notificar_cambio_datos,
            on_edit_prenda=self._ir_a_editar_prenda,
        )
        self.pantalla_regla = PantallaReglaNegocio(
            page=self.page,
            variantes_service=self.variantes_service,
            prendas_service=self.prendas_service,
            on_unauthorized=self._manejar_sesion_expirada,
            current_user=None,
            on_data_changed=self._notificar_cambio_datos,
        )

    # ------------------------------------------------------------------
    # Navegación y roles
    # ------------------------------------------------------------------
    def _destinos_por_rol(self) -> list[tuple[str, Any, Any, Any]]:
        todos = [
            ("Dashboard", ft.Icons.DASHBOARD_OUTLINED, ft.Icons.DASHBOARD, self.pantalla_dashboard),
            ("Prendas", ft.Icons.CHECKROOM_OUTLINED, ft.Icons.CHECKROOM, self.pantalla_prendas),
            ("Clasificación", ft.Icons.CATEGORY_OUTLINED, ft.Icons.CATEGORY, self.pantalla_clasificacion),
            ("Historial", ft.Icons.HISTORY_OUTLINED, ft.Icons.HISTORY, self.pantalla_historial),
            (
                "Regla",
                ft.Icons.NOTIFICATION_IMPORTANT_OUTLINED,
                ft.Icons.NOTIFICATION_IMPORTANT,
                self.pantalla_regla,
            ),
        ]
        rol = (getattr(self.usuario_actual, "role", "") or "").strip().lower()
        if rol in ("viewer", "lector", "consulta", "invitado"):
            return [d for d in todos if d[0] in ("Dashboard", "Historial", "Regla")]
        return todos

    def _inicializar_navegacion(self) -> None:
        self._destinos_activos = self._destinos_por_rol()

        self.nav_rail = ft.NavigationRail(
            selected_index=0,
            label_type=ft.NavigationRailLabelType.ALL,
            bgcolor=PaletaApp.BONE_CARD,
            indicator_color=PaletaApp.AQUA_SOFT,
            min_width=86,
            destinations=[],
            on_change=self._al_cambiar_destino,
        )

        self.nav_bar = ft.NavigationBar(
            selected_index=0,
            bgcolor=PaletaApp.BONE_CARD,
            indicator_color=PaletaApp.AQUA_SOFT,
            destinations=[],
            on_change=self._al_cambiar_destino,
        )

        self.nav_drawer = ft.NavigationDrawer(
            selected_index=0,
            bgcolor=PaletaApp.BONE_CARD,
            controls=[],
            on_change=self._al_cambiar_destino_drawer,
        )
        self.page.drawer = self.nav_drawer

        self.appbar = ft.AppBar(
            leading=ft.IconButton(
                icon=ft.Icons.MENU,
                icon_color=PaletaApp.AQUA_DARK,
                tooltip="Abrir menú",
                on_click=self._abrir_drawer,
            ),
            title=ft.Text(
                "Gestión de Tienda · API v1",
                size=16,
                weight=ft.FontWeight.BOLD,
                color=PaletaApp.INK_DARK,
            ),
            bgcolor=PaletaApp.BONE_CARD,
            actions=[
                ft.Container(content=self.etiqueta_usuario, padding=ft.Padding(right=4)),
                self.boton_tema,
                ft.IconButton(
                    icon=ft.Icons.LOGOUT,
                    icon_color=PaletaApp.AQUA_DARK,
                    tooltip="Cerrar sesión",
                    on_click=self._confirmar_logout,
                ),
            ],
        )
        self._refrescar_controles_menu()

    def _refrescar_controles_menu(self) -> None:
        self._destinos_activos = self._destinos_por_rol()
        if self.indice_actual >= len(self._destinos_activos):
            self.indice_actual = 0

        self.nav_rail.destinations = [
            ft.NavigationRailDestination(
                icon=icono,
                selected_icon=icono_activo,
                label=etiqueta,
            )
            for etiqueta, icono, icono_activo, _ in self._destinos_activos
        ]
        self.nav_rail.selected_index = self.indice_actual

        self.nav_bar.destinations = [
            ft.NavigationBarDestination(
                icon=icono,
                selected_icon=icono_activo,
                label=etiqueta,
            )
            for etiqueta, icono, icono_activo, _ in self._destinos_activos
        ]
        self.nav_bar.selected_index = self.indice_actual

        drawer_items: list[ft.Control] = [
            ft.Container(
                content=ft.Column(
                    controls=[
                        ft.Text("Menú principal", size=16, weight=ft.FontWeight.BOLD, color=PaletaApp.INK_DARK),
                        ft.Text("API v1 · Inventario", size=12, color=PaletaApp.INK_MUTED),
                    ],
                    spacing=2,
                ),
                padding=ft.Padding(left=16, right=16, top=14, bottom=14),
            ),
            ft.Divider(height=1, color=PaletaApp.BORDER_SOFT),
        ]
        for etiqueta, icono, icono_activo, _ in self._destinos_activos:
            drawer_items.append(
                ft.NavigationDrawerDestination(
                    icon=icono,
                    selected_icon=icono_activo,
                    label=etiqueta,
                )
            )
        self.nav_drawer.controls = drawer_items
        self.nav_drawer.selected_index = self.indice_actual + 2

    # ------------------------------------------------------------------
    # Ciclo de vida de Flet Page, tema y vistas
    # ------------------------------------------------------------------
    def iniciar(self) -> None:
        self.page.title = "Tienda Móvil · Flet + API v1"
        modo_tema = self.sesion.obtener_tema()
        self._aplicar_tema(modo_tema, actualizar=False)
        self.page.on_resized = self._al_redimensionar

        token, usuario = self.sesion.obtener_sesion()
        if token:
            self.session_manager.reset_notified()
            self.api_client.set_token(token)
            self.usuario_actual = usuario
            try:
                usuario_actualizado = self.auth_service.get_current_user()
                self.usuario_actual = usuario_actualizado
                self.sesion.guardar_sesion(token, usuario_actualizado)
            except ApiError:
                pass
            self._mostrar_shell_principal(indice_inicial=0)
        else:
            self._mostrar_login()

    def _aplicar_tema(self, modo: str, actualizar: bool = True) -> None:
        es_oscuro = modo == "dark"
        self.page.theme_mode = ft.ThemeMode.DARK if es_oscuro else ft.ThemeMode.LIGHT
        self.page.bgcolor = PaletaApp.DARK_BG if es_oscuro else PaletaApp.BONE_LIGHT
        self.boton_tema.icon = (
            ft.Icons.LIGHT_MODE_OUTLINED if es_oscuro else ft.Icons.DARK_MODE_OUTLINED
        )
        self.sesion.guardar_tema(modo)
        if actualizar:
            self.page.update()

    def _alternar_tema(self, _e: ft.ControlEvent) -> None:
        actual = "dark" if self.page.theme_mode == ft.ThemeMode.DARK else "light"
        nuevo = "light" if actual == "dark" else "dark"
        self._aplicar_tema(nuevo, actualizar=True)

    def _abrir_drawer(self, _e: ft.ControlEvent) -> None:
        self.nav_drawer.open = True
        self.page.update()

    def _al_redimensionar(self, _e: ft.ControlEvent) -> None:
        if self.page.appbar is not None:
            self._sincronizar_navegacion_responsiva()
            self.page.update()

    def _sincronizar_navegacion_responsiva(self) -> None:
        ancho = self.page.width or 900
        es_pantalla_ancha = ancho >= 720
        self.nav_rail.visible = es_pantalla_ancha
        self.page.navigation_bar = None if es_pantalla_ancha else self.nav_bar

    def _mostrar_login(self, mensaje_aviso: str = "") -> None:
        self.page.appbar = None
        self.page.navigation_bar = None
        self.nav_drawer.open = False
        self.page.controls.clear()

        vista_login = PantallaLogin(
            page=self.page,
            auth_service=self.auth_service,
            on_login_success=self._al_iniciar_sesion,
        )
        if mensaje_aviso:
            vista_login.banner_estado.mostrar(mensaje_aviso, nivel="warning")

        self.page.add(vista_login)
        self.page.update()

    def _al_iniciar_sesion(self, token: str, usuario: UserModel) -> None:
        self.session_manager.reset_notified()
        self.usuario_actual = usuario
        self.sesion.guardar_sesion(token, usuario)
        self._mostrar_shell_principal(indice_inicial=0)

    def _mostrar_shell_principal(self, indice_inicial: int = 0) -> None:
        nombre = self.usuario_actual.name if self.usuario_actual and self.usuario_actual.name else ""
        rol = self.usuario_actual.role if self.usuario_actual and self.usuario_actual.role else ""
        if nombre and rol:
            self.etiqueta_usuario.value = f"{nombre} ({rol})"
        elif nombre:
            self.etiqueta_usuario.value = nombre
        else:
            self.etiqueta_usuario.value = "Sesión activa"

        for pantalla in (
            self.pantalla_prendas,
            self.pantalla_clasificacion,
            self.pantalla_historial,
            self.pantalla_regla,
        ):
            if hasattr(pantalla, "establecer_usuario"):
                pantalla.establecer_usuario(self.usuario_actual)

        self._refrescar_controles_menu()
        self.page.appbar = self.appbar
        self._sincronizar_navegacion_responsiva()

        self.page.controls.clear()
        self.page.add(
            ft.Row(
                controls=[
                    self.nav_rail,
                    ft.VerticalDivider(width=1, color=PaletaApp.BORDER_SOFT),
                    ft.Container(content=self.contenedor_principal, expand=True, padding=16),
                ],
                expand=True,
                spacing=0,
            )
        )
        self._seleccionar_pantalla(indice_inicial)

    def _sincronizar_y_refrescar(self, _e: ft.ControlEvent) -> None:
        for servicio in (self.prendas_service, self.variantes_service):
            if hasattr(servicio, "sincronizar_pendientes"):
                try:
                    servicio.sincronizar_pendientes()
                except Exception:
                    pass

        self.banner_sync.sincronizar_ahora()
        if self._destinos_activos:
            _, _, _, pantalla = self._destinos_activos[self.indice_actual]
            if hasattr(pantalla, "cargar_datos"):
                pantalla.cargar_datos()

    def _al_cambiar_destino(self, e: ft.ControlEvent) -> None:
        idx = int(e.control.selected_index or 0)
        self._seleccionar_pantalla(idx)

    def _al_cambiar_destino_drawer(self, e: ft.ControlEvent) -> None:
        raw_idx = int(e.control.selected_index or 0)
        idx = max(0, raw_idx - 2)
        self.nav_drawer.open = False
        self._seleccionar_pantalla(idx)

    def _seleccionar_pantalla(self, indice: int) -> None:
        if not self._destinos_activos:
            return
        if indice < 0 or indice >= len(self._destinos_activos):
            indice = 0
        self.indice_actual = indice
        self.nav_rail.selected_index = indice
        self.nav_bar.selected_index = indice
        self.nav_drawer.selected_index = indice + 2

        _, _, _, pantalla = self._destinos_activos[indice]
        self.cuerpo_vista.content = pantalla
        self.page.update()
        self.banner_sync.refrescar()
        pantalla.cargar_datos()

    # ------------------------------------------------------------------
    # Acciones de datos y sesión
    # ------------------------------------------------------------------
    def _ir_a_editar_prenda(self, prenda: PrendaModel) -> None:
        for idx, (etiqueta, _, _, _) in enumerate(self._destinos_activos):
            if etiqueta == "Prendas":
                self._seleccionar_pantalla(idx)
                if hasattr(self.pantalla_prendas, "cargar_para_editar"):
                    self.pantalla_prendas.cargar_para_editar(prenda)
                break

    def _notificar_cambio_datos(self) -> None:
        self.banner_sync.refrescar()
        if self.indice_actual != 0:
            try:
                self.pantalla_dashboard.cargar_datos()
            except Exception:
                pass
        try:
            self.pantalla_regla.cargar_datos()
        except Exception:
            pass

    def _manejar_sesion_expirada(self, mensaje: str) -> None:
        self.api_client.clear_token()
        self.usuario_actual = None
        self.sesion.limpiar_sesion()
        self._mostrar_login(mensaje_aviso=mensaje or "Tu sesión expiró. Inicia sesión nuevamente.")

    def _confirmar_logout(self, _e: ft.ControlEvent) -> None:
        dialogo = DialogoConfirmacion(
            title="Cerrar sesión",
            message="¿Deseas cerrar la sesión actual y borrar el token local?",
            confirm_text="Cerrar sesión",
            destructive=True,
            on_confirm=self._cerrar_sesion,
        )
        self.page.show_dialog(dialogo)

    def _cerrar_sesion(self) -> None:
        self.auth_service.logout()
        self.usuario_actual = None
        self.sesion.limpiar_sesion()
        self.session_manager.reset_notified()
        self._mostrar_login()


def main(page: ft.Page) -> None:
    app = AplicacionMovil(page)
    app.iniciar()


if __name__ == "__main__":
    ft.run(main)