from __future__ import annotations

from typing import Callable

import flet as ft

from services.sync_service import SyncService


class SyncStatusBanner(ft.Container):
    """Muestra estado de conexión, última sincronización y botón de sincronización."""

    def __init__(
        self,
        sync_service: SyncService,
        on_sync_click: Callable[[ft.ControlEvent], None] | None = None,
    ) -> None:
        borde_suave = ft.BorderSide(1, ft.Colors.OUTLINE_VARIANT)
        super().__init__(
            padding=ft.Padding(left=12, right=12, top=8, bottom=8),
            border_radius=10,
            border=ft.Border(
                top=borde_suave,
                right=borde_suave,
                bottom=borde_suave,
                left=borde_suave,
            ),
        )
        self.sync_service = sync_service
        self.on_sync_click = on_sync_click

        self._construir_contenido()
        self._aplicar_estado_visual()

    # ------------------------------------------------------------------
    # Construcción y actualización segura
    # ------------------------------------------------------------------
    def _construir_contenido(self) -> None:
        self._dot = ft.Icon(ft.Icons.CIRCLE, size=10)
        self._estado_txt = ft.Text("", weight=ft.FontWeight.BOLD, size=12)
        self._sync_txt = ft.Text("", size=11, color=ft.Colors.ON_SURFACE_VARIANT)
        self._btn_sync = ft.IconButton(
            icon=ft.Icons.SYNC,
            tooltip="Sincronizar ahora",
            icon_size=18,
            on_click=self._handle_click,
        )

        self.content = ft.Row(
            controls=[
                self._dot,
                ft.Column(
                    controls=[self._estado_txt, self._sync_txt],
                    spacing=1,
                    expand=True,
                ),
                self._btn_sync,
            ],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )

    def _safe_update(self) -> None:
        # En Flet, un control solo puede invocar update() tras quedar montado en la página.
        if self.page is None:
            return
        try:
            self.update()
        except Exception:
            pass

    def _aplicar_estado_visual(self) -> None:
        estado = self.sync_service.obtener_estado()
        en_linea = bool(estado.get("en_linea"))
        ultima = estado.get("ultima_sincronizacion_texto", "")

        if en_linea:
            self._dot.color = ft.Colors.GREEN_500
            self._estado_txt.value = "En línea"
            self._estado_txt.color = ft.Colors.GREEN_400
            self.bgcolor = ft.Colors.with_opacity(0.08, ft.Colors.GREEN)
        else:
            self._dot.color = ft.Colors.AMBER_500
            self._estado_txt.value = "Sin conexión (modo local)"
            self._estado_txt.color = ft.Colors.AMBER_400
            self.bgcolor = ft.Colors.with_opacity(0.10, ft.Colors.AMBER)

        self._sync_txt.value = f"Última sincronización: {ultima}"

    # ------------------------------------------------------------------
    # Eventos y sincronización
    # ------------------------------------------------------------------
    def _handle_click(self, e: ft.ControlEvent) -> None:
        if callable(self.on_sync_click):
            self.on_sync_click(e)
        else:
            self.sincronizar_ahora()

    def sincronizar_ahora(self) -> dict:
        self._btn_sync.disabled = True
        self._safe_update()
        try:
            resultado = self.sync_service.sincronizar_todo()
            self._aplicar_estado_visual()
            return resultado
        finally:
            self._btn_sync.disabled = False
            self._safe_update()

    def refrescar(self) -> None:
        self._aplicar_estado_visual()
        self._safe_update()