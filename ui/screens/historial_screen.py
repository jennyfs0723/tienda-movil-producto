from datetime import datetime
from pathlib import Path
from typing import Any, Callable

import flet as ft

from models import PrendaModel, UserModel, VarianteModel
from services.api_client import (
    ApiConnectionError,
    ApiError,
    ApiForbiddenError,
    ApiUnauthorizedError,
)
from services.prendas_service import PrendasService
from services.report_service import ReportService
from services.variantes_service import VariantesService
from ui.components import (
    BannerEstado,
    CajaCarga,
    DialogoConfirmacion,
    PaletaApp,
)

ROLES_SOLO_LECTURA = {"viewer", "lector", "consulta", "invitado"}


class PantallaHistorial(ft.Column):
    """Historial detallado en ft.DataTable con filtros, ordenamiento, paginación, exportación y acciones."""

    def __init__(
        self,
        page: ft.Page,
        prendas_service: PrendasService,
        variantes_service: VariantesService,
        on_unauthorized: Callable[[str], None],
        current_user: UserModel | None = None,
        on_data_changed: Callable[[], None] | None = None,
        on_edit_prenda: Callable[[PrendaModel], None] | None = None,
        report_service: ReportService | None = None,
    ):
        self._page = page
        self.prendas_service = prendas_service
        self.variantes_service = variantes_service
        self.on_unauthorized = on_unauthorized
        self.current_user = current_user
        self.on_data_changed = on_data_changed
        self.on_edit_prenda = on_edit_prenda
        self.report_service = report_service or ReportService()

        self._registros: list[PrendaModel] = []
        self._disponibilidad_por_prenda: dict[str, int] = {}
        self._variantes_por_prenda: dict[str, int] = {}
        self._pagina_actual = 1
        self._total_paginas = 1
        self._total_registros = 0
        self._columna_orden = "id"
        self._orden_ascendente = False
        self._can_write = self._evaluar_permiso_rol()
        self._file_picker: ft.FilePicker | None = None

        self.banner_estado = BannerEstado(on_retry=self.cargar_datos)
        self.caja_carga = CajaCarga("Consultando historial en la API...")

        self._inicializar_file_picker()
        self._inicializar_controles()
        self._construir_layout()

    # ------------------------------------------------------------------
    # Permisos de rol, FilePicker y actualización segura de Flet Page
    # ------------------------------------------------------------------
    def _evaluar_permiso_rol(self) -> bool:
        rol = (getattr(self.current_user, "role", "") or "").strip().lower()
        return rol not in ROLES_SOLO_LECTURA

    def _safe_page_update(self) -> None:
        if self._page is not None:
            self._page.update()

    def _inicializar_file_picker(self) -> None:
        if self._page is None:
            return
        picker = ft.FilePicker()
        self._file_picker = picker
        try:
            if hasattr(self._page, "services") and isinstance(self._page.services, list):
                if picker not in self._page.services:
                    self._page.services.append(picker)
            elif hasattr(self._page, "overlay") and isinstance(self._page.overlay, list):
                if picker not in self._page.overlay:
                    self._page.overlay.append(picker)
        except Exception:
            self._file_picker = None

    def establecer_usuario(self, usuario: UserModel | None) -> None:
        self.current_user = usuario
        self._can_write = self._evaluar_permiso_rol()
        if self._registros:
            self._renderizar_tabla()
            self._safe_page_update()

    # ------------------------------------------------------------------
    # Construcción de UI
    # ------------------------------------------------------------------
    def _inicializar_controles(self) -> None:
        self.buscar_campo = ft.TextField(
            label="Buscar por nombre",
            hint_text="Escribe para filtrar...",
            prefix_icon=ft.Icons.SEARCH,
            border=ft.InputBorder.OUTLINE,
        )
        self.marca_dropdown = ft.Dropdown(
            label="Marca",
            leading_icon=ft.Icons.SELL_OUTLINED,
            border=ft.InputBorder.OUTLINE,
            value="",
            options=[ft.dropdown.Option("", "Todas")],
        )
        self.tipo_dropdown = ft.Dropdown(
            label="Tipo",
            leading_icon=ft.Icons.STYLE_OUTLINED,
            border=ft.InputBorder.OUTLINE,
            value="",
            options=[ft.dropdown.Option("", "Todos")],
        )
        self.por_pagina_dropdown = ft.Dropdown(
            label="Por página",
            leading_icon=ft.Icons.VIEW_LIST,
            border=ft.InputBorder.OUTLINE,
            value="10",
            options=[
                ft.dropdown.Option("5", "5"),
                ft.dropdown.Option("10", "10"),
                ft.dropdown.Option("20", "20"),
            ],
            on_select=lambda _e: self._aplicar_filtros(reiniciar_pagina=True),
        )

        self.filtrar_btn = ft.FilledButton(
            content=ft.Text("Filtrar", weight=ft.FontWeight.W_500),
            icon=ft.Icons.FILTER_ALT_OUTLINED,
            bgcolor=PaletaApp.AQUA_PRIMARY,
            color=ft.Colors.WHITE,
            style=ft.ButtonStyle(
                shape=ft.RoundedRectangleBorder(radius=8),
                elevation=0,
            ),
            on_click=lambda _e: self._aplicar_filtros(reiniciar_pagina=True),
        )
        self.limpiar_btn = ft.OutlinedButton(
            content=ft.Text("Limpiar", color=PaletaApp.INK_DARK),
            icon=ft.Icons.CLEAR_ALL,
            style=ft.ButtonStyle(
                side=ft.Border.all(1, PaletaApp.BORDER_SOFT),
                shape=ft.RoundedRectangleBorder(radius=8),
            ),
            on_click=lambda _e: self._limpiar_filtros(),
        )
        self.exportar_excel_btn = ft.OutlinedButton(
            content=ft.Text("Descargar Excel", color=PaletaApp.AQUA_DARK),
            icon=ft.Icons.DOWNLOAD_OUTLINED,
            style=ft.ButtonStyle(
                side=ft.Border.all(1, PaletaApp.AQUA_PRIMARY),
                shape=ft.RoundedRectangleBorder(radius=8),
            ),
            on_click=self._on_click_exportar_excel,
        )
        self.exportar_pdf_btn = ft.OutlinedButton(
            content=ft.Text("Descargar PDF", color=PaletaApp.AQUA_DARK),
            icon=ft.Icons.DOWNLOAD_OUTLINED,
            style=ft.ButtonStyle(
                side=ft.Border.all(1, PaletaApp.AQUA_PRIMARY),
                shape=ft.RoundedRectangleBorder(radius=8),
            ),
            on_click=self._on_click_exportar_pdf,
        )

        self.tabla_datos = ft.DataTable(
            sort_ascending=self._orden_ascendente,
            heading_row_color=PaletaApp.AQUA_SOFT,
            data_row_color={"hovered": PaletaApp.BONE_LIGHT},
            border=ft.Border.all(1, PaletaApp.BORDER_SOFT),
            border_radius=10,
            column_spacing=18,
            columns=[
                ft.DataColumn(
                    label=ft.Text("Prenda", weight=ft.FontWeight.BOLD, color=PaletaApp.INK_DARK),
                    on_sort=lambda e: self._ordenar_por("nombre", e.ascending),
                ),
                ft.DataColumn(
                    label=ft.Text("Marca", weight=ft.FontWeight.BOLD, color=PaletaApp.INK_DARK),
                    on_sort=lambda e: self._ordenar_por("marca", e.ascending),
                ),
                ft.DataColumn(
                    label=ft.Text("Tipo", weight=ft.FontWeight.BOLD, color=PaletaApp.INK_DARK),
                    on_sort=lambda e: self._ordenar_por("tipo", e.ascending),
                ),
                ft.DataColumn(
                    label=ft.Text("Precio", weight=ft.FontWeight.BOLD, color=PaletaApp.INK_DARK),
                    numeric=True,
                    on_sort=lambda e: self._ordenar_por("precio", e.ascending),
                ),
                ft.DataColumn(
                    label=ft.Text("Variantes", weight=ft.FontWeight.BOLD, color=PaletaApp.INK_DARK),
                    numeric=True,
                    on_sort=lambda e: self._ordenar_por("variantes", e.ascending),
                ),
                ft.DataColumn(
                    label=ft.Text("Disponible", weight=ft.FontWeight.BOLD, color=PaletaApp.INK_DARK),
                    numeric=True,
                    on_sort=lambda e: self._ordenar_por("disponible", e.ascending),
                ),
                ft.DataColumn(
                    label=ft.Text("Acciones", weight=ft.FontWeight.BOLD, color=PaletaApp.INK_DARK),
                ),
            ],
            rows=[],
        )

        self.info_paginacion = ft.Text(
            "Página 1 de 1 · 0 registros",
            size=12,
            color=PaletaApp.INK_MUTED,
        )
        self.btn_anterior = ft.OutlinedButton(
            content=ft.Text("Anterior", color=PaletaApp.AQUA_PRIMARY),
            icon=ft.Icons.CHEVRON_LEFT,
            disabled=True,
            style=ft.ButtonStyle(
                side=ft.Border.all(1, PaletaApp.BORDER_SOFT),
                shape=ft.RoundedRectangleBorder(radius=8),
            ),
            on_click=lambda _e: self._cambiar_pagina(-1),
        )
        self.btn_siguiente = ft.OutlinedButton(
            content=ft.Text("Siguiente", color=PaletaApp.AQUA_PRIMARY),
            icon=ft.Icons.CHEVRON_RIGHT,
            disabled=True,
            style=ft.ButtonStyle(
                side=ft.Border.all(1, PaletaApp.BORDER_SOFT),
                shape=ft.RoundedRectangleBorder(radius=8),
            ),
            on_click=lambda _e: self._cambiar_pagina(1),
        )

    def _construir_layout(self) -> None:
        filtros_card = ft.Container(
            content=ft.Column(
                controls=[
                    ft.Text(
                        "Filtros de consulta y descarga",
                        size=15,
                        weight=ft.FontWeight.BOLD,
                        color=PaletaApp.INK_DARK,
                    ),
                    ft.Divider(height=8, color=PaletaApp.BORDER_SOFT),
                    ft.ResponsiveRow(
                        controls=[
                            ft.Container(content=self.buscar_campo, col={"xs": 12, "sm": 6, "md": 4}),
                            ft.Container(content=self.marca_dropdown, col={"xs": 12, "sm": 6, "md": 3}),
                            ft.Container(content=self.tipo_dropdown, col={"xs": 12, "sm": 6, "md": 3}),
                            ft.Container(content=self.por_pagina_dropdown, col={"xs": 12, "sm": 6, "md": 2}),
                        ],
                        run_spacing=10,
                    ),
                    ft.Row(
                        controls=[
                            self.filtrar_btn,
                            self.limpiar_btn,
                            self.exportar_excel_btn,
                            self.exportar_pdf_btn,
                        ],
                        alignment=ft.MainAxisAlignment.END,
                        wrap=True,
                        spacing=8,
                    ),
                ],
                spacing=10,
                tight=True,
            ),
            padding=16,
            border_radius=12,
            bgcolor=PaletaApp.BONE_CARD,
            border=ft.Border.all(1, PaletaApp.BORDER_SOFT),
        )

        tabla_card = ft.Container(
            content=ft.Column(
                controls=[
                    ft.Row(
                        controls=[
                            ft.Text(
                                "Tabla de registros",
                                size=15,
                                weight=ft.FontWeight.BOLD,
                                color=PaletaApp.INK_DARK,
                            ),
                            self.info_paginacion,
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    ),
                    ft.Divider(height=8, color=PaletaApp.BORDER_SOFT),
                    ft.Row(
                        controls=[self.tabla_datos],
                        scroll=ft.ScrollMode.AUTO,
                    ),
                    ft.Row(
                        controls=[self.btn_anterior, self.btn_siguiente],
                        alignment=ft.MainAxisAlignment.END,
                        spacing=8,
                    ),
                ],
                spacing=10,
                tight=True,
            ),
            padding=16,
            border_radius=12,
            bgcolor=PaletaApp.BONE_CARD,
            border=ft.Border.all(1, PaletaApp.BORDER_SOFT),
        )

        super().__init__(
            controls=[
                ft.Row(
                    controls=[
                        ft.Column(
                            controls=[
                                ft.Text(
                                    "Historial de Registros",
                                    size=22,
                                    weight=ft.FontWeight.BOLD,
                                    color=PaletaApp.INK_DARK,
                                ),
                                ft.Text(
                                    "Consulta filtrada por marca y tipo, descarga en Descargas (Excel/PDF), ordenamiento y acciones",
                                    size=12,
                                    color=PaletaApp.INK_MUTED,
                                ),
                            ],
                            spacing=2,
                            expand=True,
                        ),
                        ft.OutlinedButton(
                            content=ft.Text("Actualizar", color=PaletaApp.AQUA_PRIMARY),
                            icon=ft.Icons.REFRESH,
                            style=ft.ButtonStyle(
                                side=ft.Border.all(1, PaletaApp.AQUA_PRIMARY),
                                shape=ft.RoundedRectangleBorder(radius=8),
                            ),
                            on_click=lambda _e: self.cargar_datos(),
                        ),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                ),
                self.banner_estado,
                self.caja_carga,
                filtros_card,
                tabla_card,
            ],
            spacing=14,
            scroll=ft.ScrollMode.AUTO,
            expand=True,
        )

    # ------------------------------------------------------------------
    # Helpers de datos y descarga en Descargas
    # ------------------------------------------------------------------
    def _actualizar_opciones_filtros(self, items: list[PrendaModel]) -> None:
        marca_actual = self.marca_dropdown.value or ""
        tipo_actual = self.tipo_dropdown.value or ""

        marcas = sorted({(p.marca or "").strip() for p in items if (p.marca or "").strip()})
        tipos = sorted({(p.tipo or "").strip() for p in items if (p.tipo or "").strip()})

        self.marca_dropdown.options = [ft.dropdown.Option("", "Todas")] + [
            ft.dropdown.Option(m, m) for m in marcas
        ]
        self.tipo_dropdown.options = [ft.dropdown.Option("", "Todos")] + [
            ft.dropdown.Option(t, t) for t in tipos
        ]

        self.marca_dropdown.value = marca_actual if marca_actual in marcas else ""
        self.tipo_dropdown.value = tipo_actual if tipo_actual in tipos else ""

    def _indexar_variantes(self, variantes: list[VarianteModel]) -> None:
        disp: dict[str, int] = {}
        conteo: dict[str, int] = {}
        for v in variantes:
            if v.prenda_id is None:
                continue
            key = str(v.prenda_id)
            disp[key] = disp.get(key, 0) + int(v.cantidad_disponible or 0)
            conteo[key] = conteo.get(key, 0) + 1
        self._disponibilidad_por_prenda = disp
        self._variantes_por_prenda = conteo

    def _obtener_datos_filtrados_completos(self) -> list[PrendaModel]:
        params: dict[str, Any] = {
            "page": 1,
            "per_page": 200,
            "search": (self.buscar_campo.value or "").strip() or None,
            "marca": (self.marca_dropdown.value or "").strip() or None,
            "tipo": (self.tipo_dropdown.value or "").strip() or None,
        }
        try:
            items, _ = self.prendas_service.list_prendas(params=params)
            return self._ordenar_en_cliente(self._filtrar_en_cliente(items))
        except Exception:
            return self._ordenar_en_cliente(self._filtrar_en_cliente(self._registros))

    @staticmethod
    def _copiar_a_descargas(ruta_origen: str) -> tuple[str, bool]:
        """Copia el archivo exportado a la carpeta Descargas si el sistema permite escritura."""
        origen = Path(ruta_origen)
        if not origen.exists():
            return ruta_origen, False

        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        nombre_descarga = (
            f"{origen.stem}_{stamp}{origen.suffix}"
            if origen.stem.startswith("reporte_historial")
            else origen.name
        )

        candidatos = [
            Path("/storage/emulated/0/Download") / nombre_descarga,
            Path("/storage/emulated/0/Downloads") / nombre_descarga,
            Path.home() / "Downloads" / nombre_descarga,
        ]
        for destino in candidatos:
            try:
                if not destino.parent.exists():
                    continue
                destino.write_bytes(origen.read_bytes())
                return str(destino), True
            except Exception:
                continue
        return ruta_origen, False

    async def _guardar_con_picker_async(self, ruta_archivo: str, extension: str) -> str | None:
        if self._file_picker is None or self._page is None:
            return None
        origen = Path(ruta_archivo)
        if not origen.exists():
            return None
        try:
            self._safe_page_update()
            ruta_elegida = await self._file_picker.save_file(
                dialog_title="Guardar reporte en Descargas",
                file_name=origen.name,
                file_type=ft.FilePickerFileType.CUSTOM,
                allowed_extensions=[extension.lstrip(".")],
                src_bytes=origen.read_bytes(),
            )
            if ruta_elegida:
                try:
                    destino = Path(ruta_elegida)
                    if destino.parent.exists():
                        destino.write_bytes(origen.read_bytes())
                except Exception:
                    pass
                return ruta_elegida
            return None
        except Exception:
            return None

    def _on_click_exportar_excel(self, _e: ft.ControlEvent) -> None:
        if self._page is not None:
            self._page.run_task(self._exportar_reporte_async, "excel")
        else:
            self._exportar_reporte_sync("excel")

    def _on_click_exportar_pdf(self, _e: ft.ControlEvent) -> None:
        if self._page is not None:
            self._page.run_task(self._exportar_reporte_async, "pdf")
        else:
            self._exportar_reporte_sync("pdf")

    def _generar_archivo_base(self, formato: str) -> tuple[str, str]:
        datos = self._obtener_datos_filtrados_completos()
        filtros = {
            "search": (self.buscar_campo.value or "").strip(),
            "marca": (self.marca_dropdown.value or "").strip(),
            "tipo": (self.tipo_dropdown.value or "").strip(),
        }
        if formato == "excel":
            ruta_base = self.report_service.exportar_excel_csv(
                prendas=datos,
                variantes_por_prenda=self._variantes_por_prenda,
                disponibilidad_por_prenda=self._disponibilidad_por_prenda,
                filtros=filtros,
            )
            return ruta_base, "csv"

        ruta_base = self.report_service.exportar_pdf(
            prendas=datos,
            variantes_por_prenda=self._variantes_por_prenda,
            disponibilidad_por_prenda=self._disponibilidad_por_prenda,
            filtros=filtros,
        )
        return ruta_base, "pdf"

    async def _exportar_reporte_async(self, formato: str) -> None:
        self.banner_estado.ocultar()
        try:
            ruta_base, extension = self._generar_archivo_base(formato)
            ruta_final, en_descargas = self._copiar_a_descargas(ruta_base)
            if en_descargas:
                self.banner_estado.mostrar(
                    f"Reporte {formato.upper()} descargado en Descargas: {ruta_final}",
                    nivel="success",
                )
            else:
                ruta_picker = await self._guardar_con_picker_async(ruta_base, extension)
                if ruta_picker:
                    self.banner_estado.mostrar(
                        f"Reporte {formato.upper()} guardado en: {ruta_picker}",
                        nivel="success",
                    )
                else:
                    self.banner_estado.mostrar(
                        f"Reporte {formato.upper()} guardado en almacenamiento de la app: {ruta_final} "
                        "(Android restringió la escritura directa en Descargas)",
                        nivel="warning",
                    )
        except Exception as exc:
            self.banner_estado.mostrar(
                f"No se pudo descargar el reporte {formato.upper()}: {exc}",
                nivel="error",
            )
        self._safe_page_update()

    def _exportar_reporte_sync(self, formato: str) -> None:
        self.banner_estado.ocultar()
        try:
            ruta_base, _ = self._generar_archivo_base(formato)
            ruta_final, en_descargas = self._copiar_a_descargas(ruta_base)
            if en_descargas:
                mensaje = f"Reporte {formato.upper()} descargado en Descargas: {ruta_final}"
                nivel = "success"
            else:
                mensaje = (
                    f"Reporte {formato.upper()} guardado en almacenamiento de la app: {ruta_final} "
                    "(Android restringió la escritura directa en Descargas)"
                )
                nivel = "warning"
            self.banner_estado.mostrar(mensaje, nivel=nivel)
        except Exception as exc:
            self.banner_estado.mostrar(
                f"No se pudo descargar el reporte {formato.upper()}: {exc}",
                nivel="error",
            )
        self._safe_page_update()

    # ------------------------------------------------------------------
    # Carga de datos
    # ------------------------------------------------------------------
    def cargar_datos(self) -> None:
        self.banner_estado.ocultar()
        self.caja_carga.establecer_cargando(True)
        self._safe_page_update()

        per_page = int(self.por_pagina_dropdown.value or "10")
        params: dict[str, Any] = {
            "page": self._pagina_actual,
            "per_page": per_page,
            "search": (self.buscar_campo.value or "").strip() or None,
            "marca": (self.marca_dropdown.value or "").strip() or None,
            "tipo": (self.tipo_dropdown.value or "").strip() or None,
            "sort_by": self._columna_orden,
            "sort_dir": "asc" if self._orden_ascendente else "desc",
        }

        try:
            variantes = self.variantes_service.list_variantes()
            self._indexar_variantes(variantes)
        except ApiUnauthorizedError as exc:
            self.caja_carga.establecer_cargando(False)
            self.on_unauthorized(exc.message)
            return
        except ApiError:
            self._disponibilidad_por_prenda = {}
            self._variantes_por_prenda = {}

        try:
            items, meta = self.prendas_service.list_prendas(params=params)
            self._actualizar_opciones_filtros(items)
            filtrados = self._filtrar_en_cliente(items)
            ordenados = self._ordenar_en_cliente(filtrados)

            if meta and ("last_page" in meta or "total" in meta):
                self._total_paginas = max(int(meta.get("last_page") or 1), 1)
                self._total_registros = int(meta.get("total") or len(ordenados))
                self._registros = ordenados[:per_page]
            else:
                self._total_registros = len(ordenados)
                self._total_paginas = max((self._total_registros + per_page - 1) // per_page, 1)
                if self._pagina_actual > self._total_paginas:
                    self._pagina_actual = self._total_paginas
                inicio = (self._pagina_actual - 1) * per_page
                fin = inicio + per_page
                self._registros = ordenados[inicio:fin]

            self._renderizar_tabla()
            if isinstance(meta, dict) and meta.get("desde_cache"):
                self.banner_estado.mostrar(
                    "Sin conexión: mostrando historial en caché local SQLite.",
                    nivel="warning",
                    on_retry=self.cargar_datos,
                )
        except ApiUnauthorizedError as exc:
            self.caja_carga.establecer_cargando(False)
            self.on_unauthorized(exc.message)
            return
        except ApiForbiddenError as exc:
            self._can_write = False
            self.banner_estado.mostrar(exc.message, nivel="warning")
            self._renderizar_tabla()
        except ApiConnectionError as exc:
            self.banner_estado.mostrar(exc.message, nivel="error", on_retry=self.cargar_datos)
        except ApiError as exc:
            self.banner_estado.mostrar(exc.message, nivel="error", on_retry=self.cargar_datos)
        finally:
            self.caja_carga.establecer_cargando(False)
            self._safe_page_update()

    # ------------------------------------------------------------------
    # Acciones sobre registros
    # ------------------------------------------------------------------
    def _solicitar_edicion(self, prenda: PrendaModel) -> None:
        if not self._can_write:
            self.banner_estado.mostrar("Tu rol no tiene permiso para editar registros.", nivel="warning")
            self._safe_page_update()
            return
        if self.on_edit_prenda:
            self.on_edit_prenda(prenda)

    def _confirmar_eliminacion(self, prenda: PrendaModel) -> None:
        if not self._can_write or prenda.id is None:
            self.banner_estado.mostrar("Tu rol no tiene permiso para eliminar registros.", nivel="warning")
            self._safe_page_update()
            return

        dialogo = DialogoConfirmacion(
            title="Confirmar eliminación",
            message=f"¿Deseas eliminar la prenda '{prenda.nombre}' y sus variantes asociadas?",
            confirm_text="Eliminar",
            destructive=True,
            on_confirm=lambda pid=prenda.id: self._eliminar_prenda(pid),
        )
        self._page.show_dialog(dialogo)

    def _eliminar_prenda(self, prenda_id: int | str) -> None:
        self.banner_estado.ocultar()
        self.caja_carga.establecer_cargando(True, "Eliminando registro...")
        self._safe_page_update()

        try:
            self.prendas_service.delete_prenda(prenda_id)
            self.cargar_datos()
            self.banner_estado.mostrar("Registro eliminado correctamente.", nivel="success")
            self._safe_page_update()
            if self.on_data_changed:
                self.on_data_changed()
        except ApiUnauthorizedError as exc:
            self.caja_carga.establecer_cargando(False)
            self.on_unauthorized(exc.message)
        except ApiForbiddenError as exc:
            self._can_write = False
            self.caja_carga.establecer_cargando(False)
            self.banner_estado.mostrar(exc.message, nivel="warning")
            self._renderizar_tabla()
            self._safe_page_update()
        except ApiConnectionError as exc:
            self.caja_carga.establecer_cargando(False)
            self.banner_estado.mostrar(
                exc.message,
                nivel="error",
                on_retry=lambda pid=prenda_id: self._eliminar_prenda(pid),
            )
            self._safe_page_update()
        except ApiError as exc:
            self.caja_carga.establecer_cargando(False)
            self.banner_estado.mostrar(exc.message, nivel="error")
            self._safe_page_update()

    # ------------------------------------------------------------------
    # Filtros, ordenamiento, paginación y tabla
    # ------------------------------------------------------------------
    def _filtrar_en_cliente(self, items: list[PrendaModel]) -> list[PrendaModel]:
        texto = (self.buscar_campo.value or "").strip().lower()
        marca = (self.marca_dropdown.value or "").strip().lower()
        tipo = (self.tipo_dropdown.value or "").strip().lower()

        resultado: list[PrendaModel] = []
        for p in items:
            if texto and texto not in (p.nombre or "").lower():
                continue
            if marca and marca != (p.marca or "").strip().lower():
                continue
            if tipo and tipo != (p.tipo or "").strip().lower():
                continue
            resultado.append(p)
        return resultado

    def _ordenar_en_cliente(self, items: list[PrendaModel]) -> list[PrendaModel]:
        clave = self._columna_orden
        reversa = not self._orden_ascendente

        def _llave(p: PrendaModel) -> Any:
            pid = str(p.id) if p.id is not None else ""
            if clave == "precio":
                return p.precio
            if clave == "marca":
                return (p.marca or "").lower()
            if clave == "tipo":
                return (p.tipo or "").lower()
            if clave == "variantes":
                return self._variantes_por_prenda.get(pid, 0)
            if clave == "disponible":
                return self._disponibilidad_por_prenda.get(pid, 0)
            if clave == "id":
                return p.id if p.id is not None else 0
            return (p.nombre or "").lower()

        return sorted(items, key=_llave, reverse=reversa)

    def _ordenar_por(self, columna: str, ascendente: bool) -> None:
        if self._columna_orden == columna:
            self._orden_ascendente = not self._orden_ascendente
        else:
            self._columna_orden = columna
            self._orden_ascendente = ascendente
        self.tabla_datos.sort_ascending = self._orden_ascendente
        self.cargar_datos()

    def _aplicar_filtros(self, reiniciar_pagina: bool = False) -> None:
        if reiniciar_pagina:
            self._pagina_actual = 1
        self.cargar_datos()

    def _limpiar_filtros(self) -> None:
        self.buscar_campo.value = ""
        self.marca_dropdown.value = ""
        self.tipo_dropdown.value = ""
        self.por_pagina_dropdown.value = "10"
        self._pagina_actual = 1
        self.cargar_datos()

    def _cambiar_pagina(self, delta: int) -> None:
        nueva = self._pagina_actual + delta
        if 1 <= nueva <= self._total_paginas:
            self._pagina_actual = nueva
            self.cargar_datos()

    def _renderizar_tabla(self) -> None:
        self.tabla_datos.rows.clear()
        for p in self._registros:
            pid = str(p.id) if p.id is not None else ""
            cant_var = self._variantes_por_prenda.get(pid, 0)
            cant_disp = self._disponibilidad_por_prenda.get(pid, 0)

            if self._can_write and p.id is not None:
                celda_acciones = ft.DataCell(
                    ft.Row(
                        controls=[
                            ft.IconButton(
                                icon=ft.Icons.EDIT_OUTLINED,
                                icon_color=PaletaApp.AQUA_PRIMARY,
                                tooltip="Editar prenda",
                                on_click=lambda _e, item=p: self._solicitar_edicion(item),
                            ),
                            ft.IconButton(
                                icon=ft.Icons.DELETE_OUTLINE,
                                icon_color=ft.Colors.RED_800,
                                tooltip="Eliminar prenda",
                                on_click=lambda _e, item=p: self._confirmar_eliminacion(item),
                            ),
                        ],
                        spacing=0,
                        tight=True,
                    )
                )
            else:
                celda_acciones = ft.DataCell(
                    ft.Text("Solo lectura", size=11, color=PaletaApp.INK_MUTED)
                )

            self.tabla_datos.rows.append(
                ft.DataRow(
                    cells=[
                        ft.DataCell(ft.Text(p.nombre, size=12, color=PaletaApp.INK_DARK)),
                        ft.DataCell(ft.Text(p.marca or "-", size=12, color=PaletaApp.INK_MUTED)),
                        ft.DataCell(ft.Text(p.tipo or "-", size=12, color=PaletaApp.INK_MUTED)),
                        ft.DataCell(ft.Text(f"${p.precio:,.0f}", size=12, color=PaletaApp.AQUA_DARK)),
                        ft.DataCell(ft.Text(str(cant_var), size=12, color=PaletaApp.INK_DARK)),
                        ft.DataCell(ft.Text(str(cant_disp), size=12, color=PaletaApp.INK_DARK)),
                        celda_acciones,
                    ]
                )
            )

        self.info_paginacion.value = (
            f"Página {self._pagina_actual} de {self._total_paginas} · {self._total_registros} registros"
        )
        self.btn_anterior.disabled = self._pagina_actual <= 1
        self.btn_siguiente.disabled = self._pagina_actual >= self._total_paginas