from typing import Any, Callable

import flet as ft

from models import PrendaModel, UserModel, VarianteModel
from services.api_client import (
    ApiConnectionError,
    ApiError,
    ApiForbiddenError,
    ApiUnauthorizedError,
    ApiValidationError,
)
from services.prendas_service import PrendasService
from services.variantes_service import VariantesService
from ui.components import (
    BannerEstado,
    CajaCarga,
    DialogoConfirmacion,
    PaletaApp,
)
from validators import validate_number, validate_selection, validate_text


class PantallaClasificacion(ft.Column):
    """Gestión de variantes de prendas: filtros por talla y color, disponibilidad y CRUD."""

    def __init__(
        self,
        page: ft.Page,
        variantes_service: VariantesService,
        prendas_service: PrendasService,
        current_user: UserModel | None,
        on_unauthorized: Callable[[str], None],
        on_data_changed: Callable[[], None] | None = None,
    ):
        self._page = page
        self.variantes_service = variantes_service
        self.prendas_service = prendas_service
        self.current_user = current_user
        self.on_unauthorized = on_unauthorized
        self.on_data_changed = on_data_changed

        self._variantes: list[VarianteModel] = []
        self._prendas_por_id: dict[str, PrendaModel] = {}
        self._can_write = True

        self.banner_estado = BannerEstado(on_retry=self.cargar_datos)
        self.caja_carga = CajaCarga("Cargando prendas y variantes desde la API...")

        self._inicializar_controles()
        self._construir_layout()

    # ------------------------------------------------------------------
    # Construcción de UI y actualización segura en Flet
    # ------------------------------------------------------------------
    def _inicializar_controles(self) -> None:
        self.filtro_talla_campo = ft.TextField(
            label="Filtrar por talla",
            hint_text="Ej. S, M, L, XL, 10...",
            prefix_icon=ft.Icons.STRAIGHTEN,
            border=ft.InputBorder.OUTLINE,
            on_change=lambda _e: self._renderizar_variantes(),
        )
        self.filtro_color_campo = ft.TextField(
            label="Filtrar por color",
            hint_text="Ej. Negro, Blanco, Azul...",
            prefix_icon=ft.Icons.PALETTE_OUTLINED,
            border=ft.InputBorder.OUTLINE,
            on_change=lambda _e: self._renderizar_variantes(),
        )

        self.prenda_dropdown = ft.Dropdown(
            label="Prenda",
            hint_text="Selecciona una prenda",
            leading_icon=ft.Icons.CHECKROOM_OUTLINED,
            border=ft.InputBorder.OUTLINE,
            options=[],
        )
        self.talla_campo = ft.TextField(
            label="Talla",
            hint_text="Ej. S, M, 10",
            prefix_icon=ft.Icons.STRAIGHTEN,
            border=ft.InputBorder.OUTLINE,
        )
        self.color_campo = ft.TextField(
            label="Color",
            hint_text="Ej. Negro",
            prefix_icon=ft.Icons.PALETTE_OUTLINED,
            border=ft.InputBorder.OUTLINE,
        )
        self.cantidad_disponible_campo = ft.TextField(
            label="Cantidad disponible",
            hint_text="Ej. 10",
            prefix_icon=ft.Icons.INVENTORY_2_OUTLINED,
            keyboard_type=ft.KeyboardType.NUMBER,
            border=ft.InputBorder.OUTLINE,
        )

        self.crear_variante_btn = ft.FilledButton(
            content=ft.Text("Agregar variante", weight=ft.FontWeight.W_500),
            icon=ft.Icons.ADD,
            bgcolor=PaletaApp.AQUA_PRIMARY,
            color=ft.Colors.WHITE,
            style=ft.ButtonStyle(
                shape=ft.RoundedRectangleBorder(radius=8),
                elevation=0,
            ),
            on_click=self._confirmar_crear_variante,
        )

        self.resumen_disponibilidad_box = ft.Container(
            padding=14,
            border_radius=12,
            bgcolor=PaletaApp.BONE_CARD,
            border=ft.Border.all(1, PaletaApp.BORDER_SOFT),
        )
        self.lista_variantes_col = ft.Column(spacing=8, tight=True)

    def _construir_layout(self) -> None:
        filtros_card = ft.Container(
            content=ft.Column(
                controls=[
                    ft.Text(
                        "Filtros por talla y color",
                        size=15,
                        weight=ft.FontWeight.BOLD,
                        color=PaletaApp.INK_DARK,
                    ),
                    ft.Divider(height=8, color=PaletaApp.BORDER_SOFT),
                    ft.ResponsiveRow(
                        controls=[
                            ft.Container(content=self.filtro_talla_campo, col={"xs": 12, "sm": 6}),
                            ft.Container(content=self.filtro_color_campo, col={"xs": 12, "sm": 6}),
                        ],
                        run_spacing=10,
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

        form_variante_card = ft.Container(
            content=ft.Column(
                controls=[
                    ft.Text(
                        "Nueva variante",
                        size=15,
                        weight=ft.FontWeight.BOLD,
                        color=PaletaApp.INK_DARK,
                    ),
                    ft.Divider(height=8, color=PaletaApp.BORDER_SOFT),
                    self.prenda_dropdown,
                    ft.ResponsiveRow(
                        controls=[
                            ft.Container(content=self.talla_campo, col={"xs": 12, "sm": 6}),
                            ft.Container(content=self.color_campo, col={"xs": 12, "sm": 6}),
                        ],
                        run_spacing=10,
                    ),
                    self.cantidad_disponible_campo,
                    ft.Row(
                        controls=[self.crear_variante_btn],
                        alignment=ft.MainAxisAlignment.END,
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

        listado_card = ft.Container(
            content=ft.Column(
                controls=[
                    ft.Text(
                        "Variantes registradas",
                        size=15,
                        weight=ft.FontWeight.BOLD,
                        color=PaletaApp.INK_DARK,
                    ),
                    ft.Divider(height=8, color=PaletaApp.BORDER_SOFT),
                    self.lista_variantes_col,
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
                                    "Variantes",
                                    size=22,
                                    weight=ft.FontWeight.BOLD,
                                    color=PaletaApp.INK_DARK,
                                ),
                                ft.Text(
                                    "Consulta disponibilidad, filtra por talla o color y administra variantes",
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
                ft.ResponsiveRow(
                    controls=[
                        ft.Container(content=form_variante_card, col={"xs": 12, "lg": 5}),
                        ft.Container(
                            content=ft.Column(
                                controls=[self.resumen_disponibilidad_box, listado_card],
                                spacing=12,
                                tight=True,
                            ),
                            col={"xs": 12, "lg": 7},
                        ),
                    ],
                    run_spacing=12,
                ),
            ],
            spacing=14,
            scroll=ft.ScrollMode.AUTO,
            expand=True,
        )

    def _safe_page_update(self) -> None:
        if self._page is not None:
            self._page.update()

    # ------------------------------------------------------------------
    # Helpers de datos
    # ------------------------------------------------------------------
    @staticmethod
    def _cantidad_variante(variante: VarianteModel) -> int:
        raw = getattr(variante, "cantidad_disponible", None)
        if raw is None:
            raw = getattr(variante, "stock", None)
        if raw is None and isinstance(variante.extra, dict):
            raw = (
                variante.extra.get("cantidad_disponible")
                if variante.extra.get("cantidad_disponible") is not None
                else variante.extra.get("cantidad", variante.extra.get("stock", 0))
            )
        try:
            return int(float(raw if raw is not None else 0))
        except (TypeError, ValueError):
            return 0

    def _nombre_prenda(self, prenda_id: int | str | None) -> str:
        if prenda_id is None:
            return "Sin prenda"
        prenda = self._prendas_por_id.get(str(prenda_id))
        if prenda:
            marca = getattr(prenda, "marca", "") or ""
            return f"{prenda.nombre} ({marca})" if marca else prenda.nombre
        return f"Prenda #{prenda_id}"

    @staticmethod
    def _normalizar_id(raw_id: Any) -> int | str | None:
        if raw_id is None:
            return None
        s = str(raw_id).strip()
        if not s:
            return None
        return int(s) if s.isdigit() else s

    @staticmethod
    def _es_id_temporal(item_id: Any) -> bool:
        return item_id is not None and str(item_id).startswith("temp_")

    def establecer_usuario(self, usuario: UserModel | None) -> None:
        self.current_user = usuario

    # ------------------------------------------------------------------
    # Carga y renderizado
    # ------------------------------------------------------------------
    def _poblar_selector_prendas(self, prendas: list[PrendaModel]) -> None:
        self._prendas_por_id = {
            str(p.id): p for p in prendas if p.id is not None
        }
        valor_actual_prenda = self.prenda_dropdown.value
        self.prenda_dropdown.options = [
            ft.dropdown.Option(
                key=str(p.id),
                text=f"{p.nombre} · {getattr(p, 'marca', '') or 'Sin marca'}",
            )
            for p in prendas
            if p.id is not None
        ]
        if valor_actual_prenda and any(
            opt.key == valor_actual_prenda for opt in self.prenda_dropdown.options
        ):
            self.prenda_dropdown.value = valor_actual_prenda
        elif self.prenda_dropdown.options:
            self.prenda_dropdown.value = self.prenda_dropdown.options[0].key
        else:
            self.prenda_dropdown.value = None

    def cargar_datos(self) -> None:
        self.banner_estado.ocultar()
        self.caja_carga.establecer_cargando(True)
        self._safe_page_update()

        meta_prendas: Any = None
        try:
            prendas, meta_prendas = self.prendas_service.list_prendas(params={"per_page": 100})
            self._poblar_selector_prendas(prendas)
        except ApiUnauthorizedError as exc:
            self.caja_carga.establecer_cargando(False)
            self.on_unauthorized(exc.message)
            return
        except ApiForbiddenError as exc:
            self._can_write = False
            self._establecer_escritura(False)
            self.banner_estado.mostrar(exc.message, nivel="warning")
        except ApiConnectionError as exc:
            self.banner_estado.mostrar(exc.message, nivel="error", on_retry=self.cargar_datos)
            self.caja_carga.establecer_cargando(False)
            self._safe_page_update()
            return
        except ApiError as exc:
            self.banner_estado.mostrar(exc.message, nivel="error", on_retry=self.cargar_datos)
            self.caja_carga.establecer_cargando(False)
            self._safe_page_update()
            return

        try:
            self._variantes = self.variantes_service.list_variantes()
            self._can_write = True
            self._establecer_escritura(True)
            self._renderizar_variantes()

            if isinstance(meta_prendas, dict) and meta_prendas.get("desde_cache"):
                self.banner_estado.mostrar(
                    "Sin conexión: mostrando prendas y variantes locales en SQLite.",
                    nivel="warning",
                    on_retry=self.cargar_datos,
                )
        except ApiUnauthorizedError as exc:
            self.caja_carga.establecer_cargando(False)
            self.on_unauthorized(exc.message)
            return
        except ApiForbiddenError as exc:
            self._can_write = False
            self._establecer_escritura(False)
            self.banner_estado.mostrar(exc.message, nivel="warning")
            self._renderizar_variantes()
        except ApiConnectionError as exc:
            self.banner_estado.mostrar(exc.message, nivel="error", on_retry=self.cargar_datos)
            self._renderizar_variantes()
        except ApiError as exc:
            self.banner_estado.mostrar(exc.message, nivel="error", on_retry=self.cargar_datos)
            self._renderizar_variantes()
        finally:
            self.caja_carga.establecer_cargando(False)
            self._safe_page_update()

    def _establecer_escritura(self, habilitado: bool) -> None:
        self.crear_variante_btn.visible = habilitado

    def _limpiar_errores_form(self) -> None:
        self.prenda_dropdown.error_text = None
        self.talla_campo.error_text = None
        self.color_campo.error_text = None
        self.cantidad_disponible_campo.error_text = None

    def _validar_form_variante(self) -> VarianteModel | None:
        self._limpiar_errores_form()

        err_prenda = validate_selection(self.prenda_dropdown.value, "La prenda")
        err_talla = validate_text(self.talla_campo.value, "La talla", min_len=1, max_len=20)
        err_color = validate_text(self.color_campo.value, "El color", min_len=1, max_len=40)
        err_cantidad = validate_number(
            self.cantidad_disponible_campo.value,
            "La cantidad disponible",
            allow_float=False,
            min_value=0.0,
        )

        if err_prenda:
            self.prenda_dropdown.error_text = err_prenda
        if err_talla:
            self.talla_campo.error_text = err_talla
        if err_color:
            self.color_campo.error_text = err_color
        if err_cantidad:
            self.cantidad_disponible_campo.error_text = err_cantidad

        if any([err_prenda, err_talla, err_color, err_cantidad]):
            self._safe_page_update()
            return None

        prenda_id = self._normalizar_id(self.prenda_dropdown.value)
        cantidad = int(float(str(self.cantidad_disponible_campo.value).strip().replace(",", ".")))

        return VarianteModel(
            prenda_id=prenda_id,
            talla=(self.talla_campo.value or "").strip(),
            color=(self.color_campo.value or "").strip(),
            cantidad_disponible=cantidad,
        )

    def _confirmar_crear_variante(self, _e: ft.ControlEvent) -> None:
        if not self._can_write:
            self.banner_estado.mostrar("Tu rol no tiene permiso para crear variantes.", nivel="warning")
            self._safe_page_update()
            return

        modelo = self._validar_form_variante()
        if modelo is None:
            return

        dialogo = DialogoConfirmacion(
            title="Confirmar variante",
            message=(
                f"¿Deseas agregar la variante talla '{modelo.talla}' / color '{modelo.color}' "
                f"({modelo.cantidad_disponible} disponibles)?"
            ),
            confirm_text="Agregar",
            on_confirm=lambda m=modelo: self._crear_variante(m),
        )
        self._page.show_dialog(dialogo)

    def _crear_variante(self, modelo: VarianteModel) -> None:
        self.banner_estado.ocultar()
        self.caja_carga.establecer_cargando(True, "Guardando variante...")
        self._safe_page_update()

        try:
            creada = self.variantes_service.create_variante(modelo)
            pendiente = self._es_id_temporal(creada.id)
            msg = (
                "Variante guardada sin conexión; se sincronizará al recuperar el internet."
                if pendiente
                else "Variante creada correctamente."
            )
            nivel = "warning" if pendiente else "success"

            self.talla_campo.value = ""
            self.color_campo.value = ""
            self.cantidad_disponible_campo.value = ""
            self.cargar_datos()
            self.banner_estado.mostrar(msg, nivel=nivel)
            self._safe_page_update()
            if self.on_data_changed:
                self.on_data_changed()
        except ApiUnauthorizedError as exc:
            self.caja_carga.establecer_cargando(False)
            self.on_unauthorized(exc.message)
        except ApiForbiddenError as exc:
            self._can_write = False
            self._establecer_escritura(False)
            self.caja_carga.establecer_cargando(False)
            self.banner_estado.mostrar(exc.message, nivel="warning")
            self._safe_page_update()
        except ApiValidationError as exc:
            self.caja_carga.establecer_cargando(False)
            for campo, msgs in exc.field_errors.items():
                msg = msgs[0] if msgs else None
                if campo in ("prenda_id", "prenda"):
                    self.prenda_dropdown.error_text = msg
                elif campo == "talla":
                    self.talla_campo.error_text = msg
                elif campo == "color":
                    self.color_campo.error_text = msg
                elif campo in ("cantidad_disponible", "cantidad", "stock"):
                    self.cantidad_disponible_campo.error_text = msg
            self.banner_estado.mostrar(exc.message, nivel="warning")
            self._safe_page_update()
        except ApiConnectionError as exc:
            self.caja_carga.establecer_cargando(False)
            self.banner_estado.mostrar(
                exc.message, nivel="error", on_retry=lambda m=modelo: self._crear_variante(m)
            )
            self._safe_page_update()
        except ApiError as exc:
            self.caja_carga.establecer_cargando(False)
            self.banner_estado.mostrar(exc.message, nivel="error")
            self._safe_page_update()

    def _abrir_dialogo_editar_variante(self, variante: VarianteModel) -> None:
        if not self._can_write or variante.id is None:
            self.banner_estado.mostrar("Tu rol no tiene permiso para editar variantes.", nivel="warning")
            self._safe_page_update()
            return

        prenda_inicial = (
            str(variante.prenda_id)
            if variante.prenda_id is not None
            else (self.prenda_dropdown.options[0].key if self.prenda_dropdown.options else None)
        )
        edit_prenda = ft.Dropdown(
            label="Prenda",
            value=prenda_inicial,
            leading_icon=ft.Icons.CHECKROOM_OUTLINED,
            border=ft.InputBorder.OUTLINE,
            options=[
                ft.dropdown.Option(key=opt.key, text=opt.text)
                for opt in self.prenda_dropdown.options
            ],
        )
        edit_talla = ft.TextField(
            label="Talla",
            value=variante.talla or "",
            prefix_icon=ft.Icons.STRAIGHTEN,
            border=ft.InputBorder.OUTLINE,
        )
        edit_color = ft.TextField(
            label="Color",
            value=variante.color or "",
            prefix_icon=ft.Icons.PALETTE_OUTLINED,
            border=ft.InputBorder.OUTLINE,
        )
        edit_cantidad = ft.TextField(
            label="Cantidad disponible",
            value=str(self._cantidad_variante(variante)),
            prefix_icon=ft.Icons.INVENTORY_2_OUTLINED,
            keyboard_type=ft.KeyboardType.NUMBER,
            border=ft.InputBorder.OUTLINE,
        )

        def cerrar_dialogo(_e: ft.ControlEvent | None = None) -> None:
            dialogo.open = False
            self._safe_page_update()

        def guardar_cambios(_e: ft.ControlEvent) -> None:
            edit_prenda.error_text = None
            edit_talla.error_text = None
            edit_color.error_text = None
            edit_cantidad.error_text = None

            err_p = validate_selection(edit_prenda.value, "La prenda")
            err_t = validate_text(edit_talla.value, "La talla", min_len=1, max_len=20)
            err_c = validate_text(edit_color.value, "El color", min_len=1, max_len=40)
            err_q = validate_number(
                edit_cantidad.value,
                "La cantidad disponible",
                allow_float=False,
                min_value=0.0,
            )

            if err_p:
                edit_prenda.error_text = err_p
            if err_t:
                edit_talla.error_text = err_t
            if err_c:
                edit_color.error_text = err_c
            if err_q:
                edit_cantidad.error_text = err_q

            if any([err_p, err_t, err_c, err_q]):
                self._safe_page_update()
                return

            actualizada = VarianteModel(
                id=variante.id,
                prenda_id=self._normalizar_id(edit_prenda.value),
                talla=(edit_talla.value or "").strip(),
                color=(edit_color.value or "").strip(),
                cantidad_disponible=int(float(str(edit_cantidad.value).strip().replace(",", "."))),
                extra=dict(variante.extra) if isinstance(variante.extra, dict) else {},
            )
            cerrar_dialogo()
            self._editar_variante(variante.id, actualizada)

        dialogo = ft.AlertDialog(
            modal=True,
            title=ft.Text("Editar variante", weight=ft.FontWeight.BOLD, color=PaletaApp.INK_DARK),
            content=ft.Column(
                controls=[
                    edit_prenda,
                    edit_talla,
                    edit_color,
                    edit_cantidad,
                ],
                spacing=10,
                tight=True,
                width=360,
            ),
            actions=[
                ft.TextButton("Cancelar", on_click=cerrar_dialogo),
                ft.FilledButton(
                    content=ft.Text("Guardar cambios", weight=ft.FontWeight.W_500),
                    bgcolor=PaletaApp.AQUA_PRIMARY,
                    color=ft.Colors.WHITE,
                    on_click=guardar_cambios,
                ),
            ],
            actions_alignment=ft.MainAxisAlignment.END,
        )
        self._page.show_dialog(dialogo)

    def _editar_variante(self, variante_id: int | str, modelo: VarianteModel) -> None:
        self.banner_estado.ocultar()
        self.caja_carga.establecer_cargando(True, "Actualizando variante...")
        self._safe_page_update()

        try:
            self.variantes_service.update_variante(variante_id, modelo)
            self.cargar_datos()
            self.banner_estado.mostrar("Variante actualizada correctamente.", nivel="success")
            self._safe_page_update()
            if self.on_data_changed:
                self.on_data_changed()
        except ApiUnauthorizedError as exc:
            self.caja_carga.establecer_cargando(False)
            self.on_unauthorized(exc.message)
        except ApiForbiddenError as exc:
            self._can_write = False
            self._establecer_escritura(False)
            self.caja_carga.establecer_cargando(False)
            self.banner_estado.mostrar(exc.message, nivel="warning")
            self._safe_page_update()
        except ApiValidationError as exc:
            self.caja_carga.establecer_cargando(False)
            self.banner_estado.mostrar(exc.message, nivel="warning")
            self._safe_page_update()
        except ApiConnectionError as exc:
            self.caja_carga.establecer_cargando(False)
            self.banner_estado.mostrar(
                exc.message,
                nivel="error",
                on_retry=lambda vid=variante_id, m=modelo: self._editar_variante(vid, m),
            )
            self._safe_page_update()
        except ApiError as exc:
            self.caja_carga.establecer_cargando(False)
            self.banner_estado.mostrar(exc.message, nivel="error")
            self._safe_page_update()

    def _confirmar_eliminar_variante(self, variante: VarianteModel) -> None:
        if not self._can_write or variante.id is None:
            self.banner_estado.mostrar("Tu rol no tiene permiso para eliminar variantes.", nivel="warning")
            self._safe_page_update()
            return

        dialogo = DialogoConfirmacion(
            title="Eliminar variante",
            message=f"¿Deseas eliminar la variante '{variante.talla} · {variante.color}'?",
            confirm_text="Eliminar",
            destructive=True,
            on_confirm=lambda vid=variante.id: self._eliminar_variante(vid),
        )
        self._page.show_dialog(dialogo)

    def _eliminar_variante(self, variante_id: int | str) -> None:
        self.banner_estado.ocultar()
        self.caja_carga.establecer_cargando(True, "Eliminando variante...")
        self._safe_page_update()

        try:
            self.variantes_service.delete_variante(variante_id)
            self.cargar_datos()
            self.banner_estado.mostrar("Variante eliminada correctamente.", nivel="success")
            self._safe_page_update()
            if self.on_data_changed:
                self.on_data_changed()
        except ApiUnauthorizedError as exc:
            self.caja_carga.establecer_cargando(False)
            self.on_unauthorized(exc.message)
        except ApiForbiddenError as exc:
            self._can_write = False
            self._establecer_escritura(False)
            self.caja_carga.establecer_cargando(False)
            self.banner_estado.mostrar(exc.message, nivel="warning")
            self._safe_page_update()
        except ApiConnectionError as exc:
            self.caja_carga.establecer_cargando(False)
            self.banner_estado.mostrar(
                exc.message,
                nivel="error",
                on_retry=lambda vid=variante_id: self._eliminar_variante(vid),
            )
            self._safe_page_update()
        except ApiError as exc:
            self.caja_carga.establecer_cargando(False)
            self.banner_estado.mostrar(exc.message, nivel="error")
            self._safe_page_update()

    # ------------------------------------------------------------------
    # Renderizado de resumen y variantes
    # ------------------------------------------------------------------
    def _renderizar_disponibilidad(self, filtradas: list[VarianteModel]) -> None:
        total_unidades = sum(self._cantidad_variante(v) for v in filtradas)
        disponibles_count = sum(1 for v in filtradas if self._cantidad_variante(v) > 0)

        tallas_unicas = sorted({(v.talla or "").strip() for v in filtradas if (v.talla or "").strip()})
        resumen_tallas = ", ".join(tallas_unicas[:5]) if tallas_unicas else "Sin tallas"

        self.resumen_disponibilidad_box.content = ft.Row(
            controls=[
                ft.Column(
                    controls=[
                        ft.Text(
                            "Disponibilidad consultada",
                            size=14,
                            weight=ft.FontWeight.BOLD,
                            color=PaletaApp.INK_DARK,
                        ),
                        ft.Text(
                            f"{len(filtradas)} variantes · {disponibles_count} con existencia · Tallas: {resumen_tallas}",
                            size=12,
                            color=PaletaApp.INK_MUTED,
                        ),
                    ],
                    spacing=2,
                    expand=True,
                ),
                ft.Column(
                    controls=[
                        ft.Text(
                            str(total_unidades),
                            size=20,
                            weight=ft.FontWeight.BOLD,
                            color=PaletaApp.AQUA_DARK,
                        ),
                        ft.Text("unidades", size=11, color=PaletaApp.INK_MUTED),
                    ],
                    horizontal_alignment=ft.CrossAxisAlignment.END,
                    spacing=0,
                ),
            ],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )

    def _renderizar_variantes(self) -> None:
        filtro_talla = (self.filtro_talla_campo.value or "").strip().lower()
        filtro_color = (self.filtro_color_campo.value or "").strip().lower()

        filtradas: list[VarianteModel] = []
        for v in self._variantes:
            if filtro_talla and filtro_talla not in (v.talla or "").lower():
                continue
            if filtro_color and filtro_color not in (v.color or "").lower():
                continue
            filtradas.append(v)

        self._renderizar_disponibilidad(filtradas)
        self.lista_variantes_col.controls.clear()

        if not filtradas:
            self.lista_variantes_col.controls.append(
                ft.Text(
                    "No hay variantes que coincidan con el filtro.",
                    size=12,
                    color=PaletaApp.INK_MUTED,
                )
            )
            self._safe_page_update()
            return

        for v in filtradas:
            cantidad = self._cantidad_variante(v)
            estado_disp = "Disponible" if cantidad > 0 else "Sin disponibilidad"
            color_disp = PaletaApp.AQUA_DARK if cantidad > 0 else ft.Colors.RED_800

            acciones_fila: list[ft.Control] = []
            if self._can_write and v.id is not None:
                acciones_fila.append(
                    ft.IconButton(
                        icon=ft.Icons.EDIT_OUTLINED,
                        icon_color=PaletaApp.AQUA_PRIMARY,
                        tooltip="Editar variante",
                        on_click=lambda _e, item=v: self._abrir_dialogo_editar_variante(item),
                    )
                )
                acciones_fila.append(
                    ft.IconButton(
                        icon=ft.Icons.DELETE_OUTLINE,
                        icon_color=ft.Colors.RED_800,
                        tooltip="Eliminar variante",
                        on_click=lambda _e, item=v: self._confirmar_eliminar_variante(item),
                    )
                )

            self.lista_variantes_col.controls.append(
                ft.Container(
                    content=ft.Row(
                        controls=[
                            ft.Icon(ft.Icons.STYLE_OUTLINED, size=18, color=PaletaApp.AQUA_PRIMARY),
                            ft.Column(
                                controls=[
                                    ft.Text(
                                        f"Talla {v.talla or '-'} · {v.color or '-'}",
                                        size=13,
                                        weight=ft.FontWeight.W_600,
                                        color=PaletaApp.INK_DARK,
                                    ),
                                    ft.Text(
                                        f"{self._nombre_prenda(v.prenda_id)} · {estado_disp}",
                                        size=11,
                                        color=PaletaApp.INK_MUTED,
                                    ),
                                ],
                                spacing=2,
                                expand=True,
                            ),
                            ft.Text(
                                f"{cantidad} disp.",
                                size=13,
                                weight=ft.FontWeight.BOLD,
                                color=color_disp,
                            ),
                            *acciones_fila,
                        ],
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    padding=10,
                    border_radius=10,
                    bgcolor=PaletaApp.BONE_LIGHT,
                    border=ft.Border.all(1, PaletaApp.BORDER_SOFT),
                )
            )
        self._safe_page_update()