from datetime import datetime
from typing import Callable

import flet as ft


def borde_uniforme(width: float, color: ft.ColorValue) -> ft.Border:
    """Crea un borde uniforme usando BorderSide y Border en Flet."""
    side = ft.BorderSide(width=width, color=color)
    return ft.Border(left=side, top=side, right=side, bottom=side)


class PaletaApp:
    """Estética sobria entre azul agua marina y color hueso."""

    # Tonos hueso / piedra clara (estilo sobrio)
    BONE_LIGHT = "#F6F3EC"
    BONE_CARD = "#FCFBF8"
    BONE_SOFT = "#EFECE4"

    # Tonos azul agua marina
    AQUA_PRIMARY = "#1E6F78"
    AQUA_DARK = "#155259"
    AQUA_SOFT = "#E3F0F0"

    # Textos y bordes sobrios
    INK_DARK = "#1E2D30"
    INK_MUTED = "#55686C"
    BORDER_SOFT = "#D8D2C5"

    # Soporte modo oscuro
    DARK_BG = "#121D20"
    DARK_CARD = "#19262A"
    DARK_AQUA = "#4FA3AC"
    DARK_TEXT = "#EAE6DD"
    DARK_BORDER = "#2B3D42"


class TarjetaIndicador(ft.Container):
    """Control personalizado por herencia de ft.Container para indicadores clave."""

    def __init__(
        self,
        title: str,
        value: str,
        subtitle: str = "",
        icon: ft.IconData = ft.Icons.ANALYTICS_OUTLINED,
        accent_color: ft.ColorValue = PaletaApp.AQUA_PRIMARY,
    ):
        self.title_control = ft.Text(title, size=13, weight=ft.FontWeight.W_500)
        self.value_control = ft.Text(
            value,
            size=24,
            weight=ft.FontWeight.BOLD,
            color=accent_color,
        )
        self.subtitle_control = ft.Text(subtitle, size=12, opacity=0.75)

        content = ft.Column(
            controls=[
                ft.Row(
                    controls=[
                        ft.Icon(icon, color=accent_color, size=22),
                        ft.Container(content=self.title_control, expand=True),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                ),
                self.value_control,
                self.subtitle_control,
            ],
            spacing=6,
            tight=True,
        )

        super().__init__(
            content=content,
            padding=16,
            border_radius=12,
            border=borde_uniforme(1, ft.Colors.with_opacity(0.28, accent_color)),
            bgcolor=ft.Colors.with_opacity(0.08, accent_color),
            expand=True,
        )

    def actualizar_valores(self, value: str, subtitle: str | None = None) -> None:
        self.value_control.value = value
        if subtitle is not None:
            self.subtitle_control.value = subtitle


class BannerEstado(ft.Container):
    """Aviso sobrio para mensajes de éxito, alerta, error o sin conexión con reintento."""

    def __init__(
        self,
        message: str = "",
        level: str = "info",
        on_retry: Callable[[], None] | None = None,
    ):
        self._on_retry = on_retry
        self.text_control = ft.Text(message, expand=True, size=13)
        self.icon_control = ft.Icon(ft.Icons.INFO_OUTLINE, size=20)
        self.retry_button = ft.TextButton(
            content=ft.Text("Reintentar"),
            icon=ft.Icons.REFRESH,
            on_click=self._handle_retry,
            visible=bool(message and on_retry),
        )

        super().__init__(
            content=ft.Row(
                controls=[self.icon_control, self.text_control, self.retry_button],
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=10,
            ),
            padding=12,
            border_radius=10,
            visible=bool(message),
        )
        if message:
            self.mostrar(message, nivel=level, on_retry=on_retry)

    def _handle_retry(self, _e: ft.ControlEvent) -> None:
        if self._on_retry:
            self._on_retry()

    def mostrar(
        self,
        message: str,
        nivel: str = "info",
        on_retry: Callable[[], None] | None = None,
    ) -> None:
        palette = {
            "success": (
                ft.Icons.CHECK_CIRCLE_OUTLINE,
                PaletaApp.AQUA_DARK,
                ft.Colors.with_opacity(0.14, PaletaApp.AQUA_PRIMARY),
            ),
            "warning": (
                ft.Icons.WARNING_AMBER_OUTLINED,
                ft.Colors.AMBER_900,
                ft.Colors.with_opacity(0.14, ft.Colors.AMBER_700),
            ),
            "error": (
                ft.Icons.ERROR_OUTLINE,
                ft.Colors.RED_800,
                ft.Colors.with_opacity(0.12, ft.Colors.RED_700),
            ),
            "info": (
                ft.Icons.INFO_OUTLINE,
                PaletaApp.AQUA_PRIMARY,
                ft.Colors.with_opacity(0.10, PaletaApp.AQUA_PRIMARY),
            ),
        }
        icon_data, fg_color, bg_color = palette.get(nivel, palette["info"])

        self._on_retry = on_retry if on_retry is not None else self._on_retry
        self.icon_control.name = icon_data
        self.icon_control.color = fg_color
        self.text_control.value = message
        self.text_control.color = fg_color
        self.retry_button.icon_color = fg_color
        self.retry_button.visible = self._on_retry is not None
        self.bgcolor = bg_color
        self.border = borde_uniforme(1, ft.Colors.with_opacity(0.35, fg_color))
        self.visible = True

    def ocultar(self) -> None:
        self.visible = False
        self.text_control.value = ""


class CajaCarga(ft.Container):
    """Indicador de carga reutilizable mientras se espera respuesta de la API."""

    def __init__(self, label: str = "Cargando datos desde la API..."):
        self.label_control = ft.Text(label, size=13, color=PaletaApp.INK_MUTED)
        super().__init__(
            content=ft.Row(
                controls=[
                    ft.ProgressRing(
                        width=20,
                        height=20,
                        stroke_width=2.2,
                        color=PaletaApp.AQUA_PRIMARY,
                    ),
                    self.label_control,
                ],
                alignment=ft.MainAxisAlignment.CENTER,
                spacing=12,
            ),
            padding=18,
            visible=False,
        )

    def establecer_cargando(self, loading: bool, label: str | None = None) -> None:
        if label:
            self.label_control.value = label
        self.visible = loading


class DialogoConfirmacion(ft.AlertDialog):
    """Diálogo de confirmación sobrio para operaciones críticas."""

    def __init__(
        self,
        title: str,
        message: str,
        on_confirm: Callable[[], None],
        confirm_text: str = "Confirmar",
        cancel_text: str = "Cancelar",
        destructive: bool = False,
    ):
        self._on_confirm = on_confirm
        confirm_bg = ft.Colors.RED_800 if destructive else PaletaApp.AQUA_PRIMARY
        cancel_borde = borde_uniforme(1, PaletaApp.BORDER_SOFT)

        super().__init__(
            modal=True,
            bgcolor=PaletaApp.BONE_CARD,
            title=ft.Text(title, weight=ft.FontWeight.BOLD, color=PaletaApp.INK_DARK),
            content=ft.Text(message, color=PaletaApp.INK_MUTED),
            actions=[
                ft.OutlinedButton(
                    content=ft.Text(cancel_text, color=PaletaApp.INK_DARK),
                    style=ft.ButtonStyle(
                        side=cancel_borde.top,
                        shape=ft.RoundedRectangleBorder(radius=8),
                    ),
                    on_click=self._close,
                ),
                ft.FilledButton(
                    content=ft.Text(confirm_text),
                    bgcolor=confirm_bg,
                    color=ft.Colors.WHITE,
                    style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=8)),
                    on_click=self._confirm,
                ),
            ],
            actions_alignment=ft.MainAxisAlignment.END,
        )

    def _close(self, _e: ft.ControlEvent) -> None:
        self.open = False
        if self.page:
            self.page.update()

    def _confirm(self, _e: ft.ControlEvent) -> None:
        self.open = False
        if self.page:
            self.page.update()
        self._on_confirm()


class CampoFecha(ft.Column):
    """Control compuesto que integra ft.DatePicker con campo de solo lectura y validación."""

    def __init__(
        self,
        page: ft.Page,
        label: str = "Fecha",
        value: str = "",
        on_change: Callable[[str], None] | None = None,
    ):
        self._page = page
        self._on_change = on_change
        self.text_field = ft.TextField(
            label=label,
            value=value,
            read_only=True,
            hint_text="YYYY-MM-DD",
            prefix_icon=ft.Icons.CALENDAR_MONTH,
            border=ft.InputBorder.OUTLINE,
            expand=True,
        )
        self.pick_button = ft.IconButton(
            icon=ft.Icons.EDIT_CALENDAR,
            icon_color=PaletaApp.AQUA_PRIMARY,
            tooltip="Seleccionar fecha",
            on_click=self._open_picker,
        )
        self._picker = ft.DatePicker(
            on_change=self._handle_date_picked,
        )
        if self._picker not in self._page.overlay:
            self._page.overlay.append(self._picker)

        super().__init__(
            controls=[
                ft.Row(
                    controls=[self.text_field, self.pick_button],
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                )
            ],
            spacing=4,
            tight=True,
        )

    def _open_picker(self, _e: ft.ControlEvent) -> None:
        current = self.obtener_valor()
        if current:
            try:
                parsed = datetime.strptime(current, "%Y-%m-%d")
                self._picker.value = parsed
            except ValueError:
                pass
        self._picker.open = True
        self._page.update()

    def _handle_date_picked(self, e: ft.ControlEvent) -> None:
        val = e.control.value
        formatted = ""
        if isinstance(val, datetime):
            formatted = val.strftime("%Y-%m-%d")
        elif val is not None:
            formatted = str(val)[:10]
        self.establecer_valor(formatted)
        if self._on_change:
            self._on_change(formatted)
        self._page.update()

    def obtener_valor(self) -> str:
        return (self.text_field.value or "").strip()

    def establecer_valor(self, date_str: str) -> None:
        self.text_field.value = (date_str or "").strip()
        self.text_field.error_text = None

    def establecer_error(self, error_msg: str | None) -> None:
        self.text_field.error_text = error_msg