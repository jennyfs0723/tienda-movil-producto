from typing import Any, Callable

import flet as ft

from models import PrendaModel, UserModel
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
from validators import validate_number, validate_text

TIPOS_PRENDA_BASE: list[str] = [
    "Camisa",
    "Pantalón",
    "Camiseta",
    "Chaqueta",
    "Vestido",
    "Buzo",
]


class PantallaPrendas(ft.Column):
    """Gestión de prendas (nombre, marca, tipo, precio) y variantes asociadas."""

    def __init__(
        self,
        page: ft.Page,
        prendas_service: PrendasService,
        variantes_service: VariantesService,
        current_user: UserModel | None,
        on_unauthorized: Callable[[str], None],
        on_data_changed: Callable[[], None] | None = None,
    ):
        self._page = page
        self.prendas_service = prendas_service
        self.variantes_service = variantes_service
        self.current_user = current_user
        self.on_unauthorized = on_unauthorized
        self.on_data_changed = on_data_changed

        self._editing_id: int | str | None = None
        self._prendas: list[PrendaModel] = []
        self._can_write = True

        self.banner_estado = BannerEstado(on_retry=self.cargar_datos)
        self.caja_carga = CajaCarga("Cargando prendas desde la API...")

        self._inicializar_controles()
        self._construir_layout()
        self._cargar_tipos_base()

    # ------------------------------------------------------------------
    # Construcción de interfaz (Flet Page / Controls)
    # ------------------------------------------------------------------
    def _inicializar_controles(self) -> None:
        self.form_title = ft.Text(
            "Nueva prenda",
            size=16,
            weight=ft.FontWeight.BOLD,
            color=PaletaApp.INK_DARK,
        )
        self.nombre_field = ft.TextField(
            label="Nombre",
            hint_text="Ej. Camisa Oxford",
            prefix_icon=ft.Icons.CHECKROOM_OUTLINED,
            border=ft.InputBorder.OUTLINE,
        )
        self.marca_field = ft.TextField(
            label="Marca",
            hint_text="Ej. Studio F, Koaj, Zara",
            prefix_icon=ft.Icons.SELL_OUTLINED,
            border=ft.InputBorder.OUTLINE,
        )
        self.tipo_dropdown = ft.Dropdown(
            label="Tipo",
            hint_text="Selecciona o usa un tipo",
            leading_icon=ft.Icons.STYLE_OUTLINED,
            border=ft.InputBorder.OUTLINE,
            options=[],
        )
        self.precio_field = ft.TextField(
            label="Precio",
            hint_text="Ej. 85000",
            prefix_icon=ft.Icons.ATTACH_MONEY,
            keyboard_type=ft.KeyboardType.NUMBER,
            border=ft.InputBorder.OUTLINE,
        )

        self.filtro_marca_field = ft.TextField(
            label="Consultar por marca",
            hint_text="Filtrar catálogo por marca...",
            prefix_icon=ft.Icons.SEARCH,
            border=ft.InputBorder.OUTLINE,
            expand=True,
            on_change=lambda _e: self._render_list(),
        )

        self.save_button = ft.FilledButton(
            content=ft.Text("Guardar prenda", weight=ft.FontWeight.W_500),
            icon=ft.Icons.SAVE_OUTLINED,
            bgcolor=PaletaApp.AQUA_PRIMARY,
            color=ft.Colors.WHITE,
            style=ft.ButtonStyle(
                shape=ft.RoundedRectangleBorder(radius=8),
                elevation=0,
            ),
            on_click=self._ask_save_confirmation,
        )
        self.cancel_edit_button = ft.OutlinedButton(
            content=ft.Text("Limpiar", color=PaletaApp.INK_DARK),
            icon=ft.Icons.CLOSE,
            style=ft.ButtonStyle(
                side=ft.Border.all(1, PaletaApp.BORDER_SOFT),
                shape=ft.RoundedRectangleBorder(radius=8),
            ),
            on_click=lambda _e: self._reset_form(),
        )

        self.summary_text = ft.Text(
            "0 prendas · Valor acumulado: $0",
            size=12,
            weight=ft.FontWeight.W_500,
            color=PaletaApp.AQUA_DARK,
        )
        self.items_column = ft.Column(spacing=8, tight=True)

    def _construir_layout(self) -> None:
        form_card = ft.Container(
            content=ft.Column(
                controls=[
                    ft.Row(
                        controls=[
                            self.form_title,
                            self.cancel_edit_button,
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    ),
                    ft.Divider(height=8, color=PaletaApp.BORDER_SOFT),
                    self.nombre_field,
                    ft.ResponsiveRow(
                        controls=[
                            ft.Container(content=self.marca_field, col={"xs": 12, "sm": 6}),
                            ft.Container(content=self.tipo_dropdown, col={"xs": 12, "sm": 6}),
                        ],
                        run_spacing=10,
                    ),
                    self.precio_field,
                    ft.Row(
                        controls=[self.save_button],
                        alignment=ft.MainAxisAlignment.END,
                    ),
                ],
                spacing=12,
                tight=True,
            ),
            padding=16,
            border_radius=12,
            bgcolor=PaletaApp.BONE_CARD,
            border=ft.Border.all(1, PaletaApp.BORDER_SOFT),
        )

        list_card = ft.Container(
            content=ft.Column(
                controls=[
                    ft.Row(
                        controls=[
                            ft.Text(
                                "Catálogo de prendas",
                                size=16,
                                weight=ft.FontWeight.BOLD,
                                color=PaletaApp.INK_DARK,
                            ),
                            self.summary_text,
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        wrap=True,
                    ),
                    self.filtro_marca_field,
                    ft.Divider(height=8, color=PaletaApp.BORDER_SOFT),
                    self.items_column,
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
                                    "Prendas",
                                    size=22,
                                    weight=ft.FontWeight.BOLD,
                                    color=PaletaApp.INK_DARK,
                                ),
                                ft.Text(
                                    "Administra nombre, marca, tipo y precio; gestiona sus variantes en Clasificación",
                                    size=12,
                                    color=PaletaApp.INK_MUTED,
                                ),
                            ],
                            spacing=2,
                            expand=True,
                        ),
                        ft.OutlinedButton(
                            content=ft.Text("Recargar", color=PaletaApp.AQUA_PRIMARY),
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
                ft.ResponsiveRow(
                    controls=[
                        ft.Container(content=form_card, col={"xs": 12, "lg": 5}),
                        ft.Container(content=list_card, col={"xs": 12, "lg": 7}),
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
    # Helpers de modelo y opciones de tipo
    # ------------------------------------------------------------------
    def _cargar_tipos_base(self, extras: list[str] | None = None) -> None:
        actual = self.tipo_dropdown.value
        tipos: list[str] = list(TIPOS_PRENDA_BASE)

        for t in extras or []:
            limpio = str(t).strip()
            if limpio and limpio.lower() not in {x.lower() for x in tipos}:
                tipos.append(limpio)

        for p in self._prendas:
            t_prenda = self._obtener_tipo(p)
            if t_prenda and t_prenda.lower() not in {x.lower() for x in tipos}:
                tipos.append(t_prenda)

        self.tipo_dropdown.options = [
            ft.dropdown.Option(key=t, text=t) for t in tipos
        ]
        if actual and any(opt.key == actual for opt in self.tipo_dropdown.options):
            self.tipo_dropdown.value = actual
        elif self.tipo_dropdown.options:
            self.tipo_dropdown.value = self.tipo_dropdown.options[0].key

    @staticmethod
    def _obtener_marca(prenda: PrendaModel) -> str:
        return str(
            getattr(prenda, "marca", None)
            or getattr(prenda, "brand", None)
            or ""
        ).strip()

    @staticmethod
    def _obtener_tipo(prenda: PrendaModel) -> str:
        return str(
            getattr(prenda, "tipo", None)
            or getattr(prenda, "type", None)
            or getattr(prenda, "categoria", None)
            or ""
        ).strip()

    @staticmethod
    def _obtener_precio(prenda: PrendaModel) -> float:
        raw = getattr(prenda, "precio", None)
        if raw is None:
            raw = getattr(prenda, "price", 0)
        try:
            return float(raw or 0)
        except (TypeError, ValueError):
            return 0.0

    @staticmethod
    def _es_id_temporal(prenda_id: Any) -> bool:
        return prenda_id is not None and str(prenda_id).startswith("temp_")

    # ------------------------------------------------------------------
    # Ciclo de datos y estado de usuario
    # ------------------------------------------------------------------
    def establecer_usuario(self, usuario: UserModel | None) -> None:
        self.current_user = usuario

    def cargar_para_editar(self, prenda: PrendaModel) -> None:
        self._start_edit(prenda)

    def cargar_datos(self) -> None:
        self.banner_estado.ocultar()
        self.caja_carga.establecer_cargando(True)
        self._safe_page_update()

        try:
            prendas, meta = self.prendas_service.list_prendas(params={"per_page": 50})
            self._prendas = prendas
            self._can_write = True
            self._set_write_enabled(True)
            self._cargar_tipos_base()
            self._render_list()
            if isinstance(meta, dict) and meta.get("desde_cache"):
                self.banner_estado.mostrar(
                    "Sin conexión: mostrando prendas guardadas en el dispositivo.",
                    nivel="warning",
                    on_retry=self.cargar_datos,
                )
        except ApiUnauthorizedError as exc:
            self.caja_carga.establecer_cargando(False)
            self.on_unauthorized(exc.message)
            return
        except ApiForbiddenError as exc:
            self._can_write = False
            self._set_write_enabled(False)
            self.banner_estado.mostrar(exc.message, nivel="warning")
        except ApiConnectionError as exc:
            self.banner_estado.mostrar(exc.message, nivel="error", on_retry=self.cargar_datos)
        except ApiError as exc:
            self.banner_estado.mostrar(exc.message, nivel="error", on_retry=self.cargar_datos)
        finally:
            self.caja_carga.establecer_cargando(False)
            self._safe_page_update()

    # ------------------------------------------------------------------
    # Formulario, validación y mutaciones
    # ------------------------------------------------------------------
    def _set_write_enabled(self, enabled: bool) -> None:
        self.save_button.visible = enabled
        self.cancel_edit_button.visible = enabled

    def _clear_field_errors(self) -> None:
        self.nombre_field.error_text = None
        self.marca_field.error_text = None
        self.tipo_dropdown.error_text = None
        self.precio_field.error_text = None

    def _reset_form(self) -> None:
        self._editing_id = None
        self.form_title.value = "Nueva prenda"
        self.nombre_field.value = ""
        self.marca_field.value = ""
        self.precio_field.value = ""
        self._cargar_tipos_base()
        self._clear_field_errors()
        self._safe_page_update()

    def _start_edit(self, prenda: PrendaModel) -> None:
        if not self._can_write:
            self.banner_estado.mostrar("Tu rol no tiene permisos para editar prendas.", nivel="warning")
            self._safe_page_update()
            return

        self._editing_id = prenda.id
        self.form_title.value = f"Editar prenda #{prenda.id}"
        self.nombre_field.value = prenda.nombre
        self.marca_field.value = self._obtener_marca(prenda)

        tipo_val = self._obtener_tipo(prenda)
        if tipo_val:
            self._cargar_tipos_base(extras=[tipo_val])
            for opt in self.tipo_dropdown.options:
                if opt.text and opt.text.lower() == tipo_val.lower():
                    self.tipo_dropdown.value = opt.key
                    break

        self.precio_field.value = str(self._obtener_precio(prenda))
        self._clear_field_errors()
        self._safe_page_update()

    def _construir_payload(self) -> dict[str, Any]:
        nombre = (self.nombre_field.value or "").strip()
        marca = (self.marca_field.value or "").strip()
        tipo = str(self.tipo_dropdown.value or TIPOS_PRENDA_BASE[0]).strip()
        for opt in self.tipo_dropdown.options:
            if opt.key == self.tipo_dropdown.value:
                tipo = (opt.text or opt.key).strip()
                break
        precio = float(str(self.precio_field.value).strip().replace(",", "."))
        return {
            "nombre": nombre,
            "marca": marca,
            "tipo": tipo,
            "precio": precio,
        }

    def _validate_payload(self) -> dict[str, Any] | None:
        self._clear_field_errors()

        err_nombre = validate_text(self.nombre_field.value, "El nombre", min_len=2, max_len=120)
        err_marca = validate_text(self.marca_field.value, "La marca", min_len=1, max_len=100)
        err_tipo = validate_text(self.tipo_dropdown.value, "El tipo", min_len=1, max_len=100)
        err_precio = validate_number(
            self.precio_field.value, "El precio", allow_float=True, min_value=0.0
        )

        if err_nombre:
            self.nombre_field.error_text = err_nombre
        if err_marca:
            self.marca_field.error_text = err_marca
        if err_tipo:
            self.tipo_dropdown.error_text = err_tipo
        if err_precio:
            self.precio_field.error_text = err_precio

        if any([err_nombre, err_marca, err_tipo, err_precio]):
            self._safe_page_update()
            return None

        return self._construir_payload()

    def _ask_save_confirmation(self, _e: ft.ControlEvent) -> None:
        if not self._can_write:
            self.banner_estado.mostrar("No tienes permisos para guardar cambios.", nivel="warning")
            self._safe_page_update()
            return

        payload = self._validate_payload()
        if payload is None:
            return

        is_edit = self._editing_id is not None
        dialog = DialogoConfirmacion(
            title="Confirmar actualización" if is_edit else "Confirmar registro",
            message=f"¿Deseas {'actualizar' if is_edit else 'registrar'} la prenda '{payload['nombre']}'?",
            confirm_text="Actualizar" if is_edit else "Guardar",
            on_confirm=lambda data=payload: self._save_prenda(data),
        )
        self._page.show_dialog(dialog)

    def _save_prenda(self, payload: dict[str, Any]) -> None:
        self.banner_estado.ocultar()
        self.caja_carga.establecer_cargando(True, "Guardando prenda...")
        self._safe_page_update()

        try:
            try:
                modelo = PrendaModel(
                    id=self._editing_id,
                    nombre=payload["nombre"],
                    marca=payload["marca"],
                    tipo=payload["tipo"],
                    precio=payload["precio"],
                )
            except TypeError:
                modelo = PrendaModel.from_dict({
                    "id": self._editing_id,
                    **payload,
                })

            if self._editing_id is not None:
                resultado = self.prendas_service.update_prenda(self._editing_id, modelo)
                pendiente = self._es_id_temporal(resultado.id) or self._es_id_temporal(self._editing_id)
                msg = (
                    "Prenda actualizada sin conexión; se sincronizará al volver el internet."
                    if pendiente
                    else "Prenda actualizada correctamente."
                )
                nivel_msg = "warning" if pendiente else "success"
            else:
                resultado = self.prendas_service.create_prenda(modelo)
                pendiente = self._es_id_temporal(resultado.id)
                msg = (
                    "Prenda guardada sin conexión; se sincronizará al recuperar la conexión."
                    if pendiente
                    else "Prenda registrada correctamente."
                )
                nivel_msg = "warning" if pendiente else "success"

            self._reset_form()
            self._refresh_after_mutation()
            self.banner_estado.mostrar(msg, nivel=nivel_msg)
            self._safe_page_update()
        except ApiUnauthorizedError as exc:
            self.caja_carga.establecer_cargando(False)
            self.on_unauthorized(exc.message)
        except ApiForbiddenError as exc:
            self._can_write = False
            self._set_write_enabled(False)
            self.caja_carga.establecer_cargando(False)
            self.banner_estado.mostrar(exc.message, nivel="warning")
            self._safe_page_update()
        except ApiValidationError as exc:
            self.caja_carga.establecer_cargando(False)
            self._apply_api_validation_errors(exc.field_errors)
            self.banner_estado.mostrar(exc.message, nivel="warning")
            self._safe_page_update()
        except ApiConnectionError as exc:
            self.caja_carga.establecer_cargando(False)
            self.banner_estado.mostrar(
                exc.message, nivel="error", on_retry=lambda data=payload: self._save_prenda(data)
            )
            self._safe_page_update()
        except ApiError as exc:
            self.caja_carga.establecer_cargando(False)
            self.banner_estado.mostrar(exc.message, nivel="error")
            self._safe_page_update()

    def _apply_api_validation_errors(self, field_errors: dict[str, list[str]]) -> None:
        for field_name, msgs in field_errors.items():
            msg = msgs[0] if msgs else None
            if field_name in ("nombre", "name"):
                self.nombre_field.error_text = msg
            elif field_name in ("marca", "brand"):
                self.marca_field.error_text = msg
            elif field_name in ("tipo", "type"):
                self.tipo_dropdown.error_text = msg
            elif field_name in ("precio", "price"):
                self.precio_field.error_text = msg

    def _ask_delete_confirmation(self, prenda: PrendaModel) -> None:
        if not self._can_write or prenda.id is None:
            self.banner_estado.mostrar("No tienes permisos para eliminar prendas.", nivel="warning")
            self._safe_page_update()
            return

        dialog = DialogoConfirmacion(
            title="Confirmar eliminación",
            message=f"¿Deseas eliminar la prenda '{prenda.nombre}' y sus variantes asociadas?",
            confirm_text="Eliminar",
            destructive=True,
            on_confirm=lambda pid=prenda.id: self._delete_prenda(pid),
        )
        self._page.show_dialog(dialog)

    def _delete_prenda(self, prenda_id: int | str) -> None:
        self.banner_estado.ocultar()
        self.caja_carga.establecer_cargando(True, "Eliminando prenda...")
        self._safe_page_update()

        try:
            self.prendas_service.delete_prenda(prenda_id)
            if self._editing_id == prenda_id:
                self._reset_form()
            self._refresh_after_mutation()
            self.banner_estado.mostrar("Prenda eliminada correctamente.", nivel="success")
            self._safe_page_update()
        except ApiUnauthorizedError as exc:
            self.caja_carga.establecer_cargando(False)
            self.on_unauthorized(exc.message)
        except ApiForbiddenError as exc:
            self._can_write = False
            self._set_write_enabled(False)
            self.caja_carga.establecer_cargando(False)
            self.banner_estado.mostrar(exc.message, nivel="warning")
            self._safe_page_update()
        except ApiConnectionError as exc:
            self.caja_carga.establecer_cargando(False)
            self.banner_estado.mostrar(
                exc.message,
                nivel="error",
                on_retry=lambda pid=prenda_id: self._delete_prenda(pid),
            )
            self._safe_page_update()
        except ApiError as exc:
            self.caja_carga.establecer_cargando(False)
            self.banner_estado.mostrar(exc.message, nivel="error")
            self._safe_page_update()

    def _refresh_after_mutation(self) -> None:
        self.cargar_datos()
        if self.on_data_changed:
            self.on_data_changed()

    # ------------------------------------------------------------------
    # Renderizado de lista
    # ------------------------------------------------------------------
    def _render_list(self) -> None:
        consulta_marca = (self.filtro_marca_field.value or "").strip().lower()
        filtradas = [
            p
            for p in self._prendas
            if not consulta_marca or consulta_marca in self._obtener_marca(p).lower()
        ]

        suma_precios = sum(self._obtener_precio(p) for p in filtradas)
        self.summary_text.value = (
            f"{len(filtradas)} de {len(self._prendas)} prendas · Total: ${suma_precios:,.0f}"
        )
        self.items_column.controls.clear()

        if not filtradas:
            self.items_column.controls.append(
                ft.Text(
                    "No hay prendas que coincidan con el filtro."
                    if consulta_marca
                    else "No hay prendas registradas aún.",
                    size=12,
                    color=PaletaApp.INK_MUTED,
                )
            )
            self._safe_page_update()
            return

        for p in filtradas:
            marca = self._obtener_marca(p) or "Sin marca"
            tipo = self._obtener_tipo(p) or "Sin tipo"
            precio = self._obtener_precio(p)

            actions: list[ft.Control] = []
            if self._can_write:
                actions.extend(
                    [
                        ft.IconButton(
                            icon=ft.Icons.EDIT_OUTLINED,
                            icon_color=PaletaApp.AQUA_PRIMARY,
                            tooltip="Editar prenda",
                            on_click=lambda _e, item=p: self._start_edit(item),
                        ),
                        ft.IconButton(
                            icon=ft.Icons.DELETE_OUTLINE,
                            icon_color=ft.Colors.RED_800,
                            tooltip="Eliminar prenda",
                            on_click=lambda _e, item=p: self._ask_delete_confirmation(item),
                        ),
                    ]
                )

            self.items_column.controls.append(
                ft.Container(
                    content=ft.Row(
                        controls=[
                            ft.Column(
                                controls=[
                                    ft.Text(
                                        p.nombre,
                                        size=14,
                                        weight=ft.FontWeight.W_600,
                                        color=PaletaApp.INK_DARK,
                                    ),
                                    ft.Text(
                                        f"Marca: {marca} · Tipo: {tipo}",
                                        size=12,
                                        color=PaletaApp.INK_MUTED,
                                    ),
                                ],
                                spacing=2,
                                expand=True,
                            ),
                            ft.Text(
                                f"${precio:,.0f}",
                                size=14,
                                weight=ft.FontWeight.BOLD,
                                color=PaletaApp.AQUA_DARK,
                            ),
                            *actions,
                        ],
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    padding=12,
                    border_radius=10,
                    bgcolor=PaletaApp.BONE_LIGHT,
                    border=ft.Border.all(1, PaletaApp.BORDER_SOFT),
                )
            )

        self._safe_page_update()