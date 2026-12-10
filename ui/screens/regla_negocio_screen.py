import json
import os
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
from services.variantes_service import VariantesService
from ui.components import (
    BannerEstado,
    CajaCarga,
    CampoFecha,
    DialogoConfirmacion,
    PaletaApp,
)
from validators import validate_number

CLAVE_EVENTOS_REGLA = "tienda_movil_eventos_regla_negocio"


class PantallaReglaNegocio(ft.Column):
    """Regla de negocio especial: detección de disponibilidad crítica/agotada e historial de eventos."""

    def __init__(
        self,
        page: ft.Page,
        variantes_service: VariantesService,
        prendas_service: PrendasService,
        on_unauthorized: Callable[[str], None],
        current_user: UserModel | None = None,
        on_data_changed: Callable[[], None] | None = None,
    ):
        self._page = page
        self.variantes_service = variantes_service
        self.prendas_service = prendas_service
        self.on_unauthorized = on_unauthorized
        self.current_user = current_user
        self.on_data_changed = on_data_changed

        self._umbral = 3
        self._variantes: list[VarianteModel] = []
        self._prendas_por_id: dict[str, PrendaModel] = {}
        self._alertas_actuales: list[dict[str, Any]] = []
        self._historial_eventos: list[dict[str, Any]] = self._cargar_historial_eventos()

        self.banner_estado = BannerEstado(on_retry=self.cargar_datos)
        self.caja_carga = CajaCarga("Evaluando regla de disponibilidad en variantes...")

        self._inicializar_controles()
        self._construir_layout()
        self._renderizar_historial_eventos()

    # ------------------------------------------------------------------
    # Persistencia local del historial de eventos generados
    # ------------------------------------------------------------------
    @property
    def _ruta_eventos(self) -> Path:
        return Path(os.getenv("APPDATA", ".")) / "TiendaMovilFlet" / "eventos_regla.json"

    def _cargar_historial_eventos(self) -> list[dict[str, Any]]:
        try:
            raw_storage = self._page.client_storage.get(CLAVE_EVENTOS_REGLA)
            if isinstance(raw_storage, str) and raw_storage:
                parsed = json.loads(raw_storage)
                if isinstance(parsed, list):
                    return [x for x in parsed if isinstance(x, dict)]
            elif isinstance(raw_storage, list):
                return [x for x in raw_storage if isinstance(x, dict)]
        except Exception:
            pass

        try:
            if self._ruta_eventos.exists():
                parsed = json.loads(self._ruta_eventos.read_text(encoding="utf-8"))
                if isinstance(parsed, list):
                    return [x for x in parsed if isinstance(x, dict)]
        except Exception:
            pass
        return []

    def _guardar_historial_eventos(self) -> None:
        payload_json = json.dumps(self._historial_eventos[:100], ensure_ascii=False)
        try:
            self._page.client_storage.set(CLAVE_EVENTOS_REGLA, payload_json)
        except Exception:
            pass
        try:
            self._ruta_eventos.parent.mkdir(parents=True, exist_ok=True)
            self._ruta_eventos.write_text(payload_json, encoding="utf-8")
        except Exception:
            pass

    # ------------------------------------------------------------------
    # Helper seguro para CampoFecha
    # ------------------------------------------------------------------
    def _obtener_fecha_filtro(self) -> str:
        campo = getattr(self, "filtro_fecha_campo", None)
        if campo is None:
            return ""
        for attr in ("value", "fecha", "valor", "date_str"):
            val = getattr(campo, attr, None)
            if isinstance(val, str) and val.strip():
                return val.strip()
        for sub_attr in ("campo_texto", "campo", "text_field", "input_field"):
            sub = getattr(campo, sub_attr, None)
            if sub is not None and getattr(sub, "value", None):
                return str(sub.value).strip()
        return ""

    def _limpiar_filtro_fecha(self, _e: ft.ControlEvent) -> None:
        campo = getattr(self, "filtro_fecha_campo", None)
        if campo is not None:
            if hasattr(campo, "set_value") and callable(campo.set_value):
                campo.set_value("")
            for attr in ("value", "fecha", "valor"):
                if hasattr(campo, attr):
                    try:
                        setattr(campo, attr, "")
                    except Exception:
                        pass
            for sub_attr in ("campo_texto", "campo", "text_field", "input_field"):
                sub = getattr(campo, sub_attr, None)
                if sub is not None and hasattr(sub, "value"):
                    sub.value = ""
        self._renderizar_historial_eventos()
        self._page.update()

    # ------------------------------------------------------------------
    # Construcción de UI (Flet 1.1.4)
    # ------------------------------------------------------------------
    def _inicializar_controles(self) -> None:
        self.umbral_campo = ft.TextField(
            label="Umbral mínimo de unidades",
            value=str(self._umbral),
            hint_text="Ej. 3",
            prefix_icon=ft.Icons.TUNE,
            keyboard_type=ft.KeyboardType.NUMBER,
            border=ft.InputBorder.OUTLINE,
            width=220,
        )
        self.filtro_fecha_campo = CampoFecha(
            page=self._page,
            label="Filtrar eventos por fecha",
            on_change=lambda _e: self._renderizar_historial_eventos(),
        )
        self.limpiar_fecha_btn = ft.IconButton(
            icon=ft.Icons.EVENT_BUSY,
            icon_color=PaletaApp.INK_MUTED,
            tooltip="Quitar filtro de fecha",
            on_click=self._limpiar_filtro_fecha,
        )
        self.evaluar_btn = ft.FilledButton(
            content=ft.Text("Evaluar y registrar alerta", weight=ft.FontWeight.W_500),
            icon=ft.Icons.NOTIFICATION_IMPORTANT_OUTLINED,
            bgcolor=PaletaApp.AQUA_PRIMARY,
            color=ft.Colors.WHITE,
            style=ft.ButtonStyle(
                shape=ft.RoundedRectangleBorder(radius=8),
                elevation=0,
            ),
            on_click=self._ejecutar_evaluacion_manual,
        )
        self.limpiar_eventos_btn = ft.OutlinedButton(
            content=ft.Text("Limpiar historial", color=PaletaApp.INK_DARK),
            icon=ft.Icons.DELETE_SWEEP_OUTLINED,
            style=ft.ButtonStyle(
                side=ft.Border.all(1, PaletaApp.BORDER_SOFT),
                shape=ft.RoundedRectangleBorder(radius=8),
            ),
            on_click=self._confirmar_limpiar_eventos,
        )

        self.aviso_regla_box = ft.Container(
            padding=14,
            border_radius=12,
            border=ft.Border.all(1, PaletaApp.BORDER_SOFT),
            bgcolor=PaletaApp.BONE_CARD,
        )
        self.alertas_col = ft.Column(spacing=8, tight=True)
        self.eventos_col = ft.Column(spacing=8, tight=True)
        self.contador_eventos_txt = ft.Text(
            "0 eventos registrados",
            size=12,
            weight=ft.FontWeight.W_500,
            color=PaletaApp.AQUA_DARK,
        )

    def _construir_layout(self) -> None:
        config_card = ft.Container(
            content=ft.Column(
                controls=[
                    ft.Text(
                        "Parámetros de la regla",
                        size=15,
                        weight=ft.FontWeight.BOLD,
                        color=PaletaApp.INK_DARK,
                    ),
                    ft.Text(
                        "Si una variante tiene disponibilidad igual o menor al umbral (o 0 unidades), se genera alerta y queda registrada en el historial de eventos.",
                        size=12,
                        color=PaletaApp.INK_MUTED,
                    ),
                    ft.Divider(height=8, color=PaletaApp.BORDER_SOFT),
                    ft.Row(
                        controls=[
                            self.umbral_campo,
                            self.evaluar_btn,
                        ],
                        wrap=True,
                        spacing=10,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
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

        alertas_card = ft.Container(
            content=ft.Column(
                controls=[
                    ft.Text(
                        "Variantes que activan la regla actualmente",
                        size=15,
                        weight=ft.FontWeight.BOLD,
                        color=PaletaApp.INK_DARK,
                    ),
                    ft.Divider(height=8, color=PaletaApp.BORDER_SOFT),
                    self.alertas_col,
                ],
                spacing=10,
                tight=True,
            ),
            padding=16,
            border_radius=12,
            bgcolor=PaletaApp.BONE_CARD,
            border=ft.Border.all(1, PaletaApp.BORDER_SOFT),
        )

        historial_card = ft.Container(
            content=ft.Column(
                controls=[
                    ft.Row(
                        controls=[
                            ft.Column(
                                controls=[
                                    ft.Text(
                                        "Historial de eventos generados",
                                        size=15,
                                        weight=ft.FontWeight.BOLD,
                                        color=PaletaApp.INK_DARK,
                                    ),
                                    self.contador_eventos_txt,
                                ],
                                spacing=2,
                                expand=True,
                            ),
                            self.limpiar_eventos_btn,
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    ),
                    ft.Row(
                        controls=[
                            ft.Container(content=self.filtro_fecha_campo, expand=True),
                            self.limpiar_fecha_btn,
                        ],
                        spacing=4,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    ft.Divider(height=8, color=PaletaApp.BORDER_SOFT),
                    self.eventos_col,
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
                                    "Regla de Negocio: Stock Crítico",
                                    size=22,
                                    weight=ft.FontWeight.BOLD,
                                    color=PaletaApp.INK_DARK,
                                ),
                                ft.Text(
                                    "Aviso visual automático y bitácora de eventos por disponibilidad baja o agotada",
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
                self.aviso_regla_box,
                config_card,
                ft.ResponsiveRow(
                    controls=[
                        ft.Container(content=alertas_card, col={"xs": 12, "lg": 6}),
                        ft.Container(content=historial_card, col={"xs": 12, "lg": 6}),
                    ],
                    run_spacing=12,
                ),
            ],
            spacing=14,
            scroll=ft.ScrollMode.AUTO,
            expand=True,
        )

    # ------------------------------------------------------------------
    # Lógica de negocio y evaluación
    # ------------------------------------------------------------------
    def establecer_usuario(self, usuario: UserModel | None) -> None:
        self.current_user = usuario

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

    def _obtener_umbral_valido(self) -> int | None:
        self.umbral_campo.error_text = None
        err = validate_number(
            self.umbral_campo.value,
            "El umbral",
            allow_float=False,
            min_value=0.0,
        )
        if err:
            self.umbral_campo.error_text = err
            return None
        return int(float(str(self.umbral_campo.value).strip().replace(",", ".")))

    def cargar_datos(self) -> None:
        self.banner_estado.ocultar()
        self.caja_carga.establecer_cargando(True)
        self._page.update()

        umbral_validado = self._obtener_umbral_valido()
        if umbral_validado is not None:
            self._umbral = umbral_validado

        try:
            prendas, _ = self.prendas_service.list_prendas(params={"per_page": 100})
            self._prendas_por_id = {str(p.id): p for p in prendas if p.id is not None}
            self._variantes = self.variantes_service.list_variantes()
            self._evaluar_regla(registrar_en_historial=True)
        except ApiUnauthorizedError as exc:
            self.caja_carga.establecer_cargando(False)
            self.on_unauthorized(exc.message)
            return
        except ApiForbiddenError as exc:
            self.banner_estado.mostrar(exc.message, nivel="warning")
        except ApiConnectionError as exc:
            self.banner_estado.mostrar(exc.message, nivel="error", on_retry=self.cargar_datos)
        except ApiError as exc:
            self.banner_estado.mostrar(exc.message, nivel="error", on_retry=self.cargar_datos)
        finally:
            self.caja_carga.establecer_cargando(False)
            self._page.update()

    def _ejecutar_evaluacion_manual(self, _e: ft.ControlEvent) -> None:
        umbral_validado = self._obtener_umbral_valido()
        if umbral_validado is None:
            self._page.update()
            return
        self._umbral = umbral_validado
        self._evaluar_regla(registrar_en_historial=True)
        self.banner_estado.mostrar(
            f"Regla evaluada con umbral <= {self._umbral}. Eventos actualizados.",
            nivel="info",
        )
        self._page.update()

    def _evaluar_regla(self, registrar_en_historial: bool = True) -> None:
        alertas: list[dict[str, Any]] = []
        for v in self._variantes:
            cant = self._cantidad_variante(v)
            if cant <= self._umbral:
                nivel = "AGOTADA" if cant == 0 else "BAJA"
                prenda_label = self._nombre_prenda(v.prenda_id)
                variante_label = f"Talla {v.talla or '-'} · {v.color or '-'}"
                alertas.append(
                    {
                        "variante_id": v.id,
                        "prenda": prenda_label,
                        "variante": variante_label,
                        "cantidad": cant,
                        "umbral": self._umbral,
                        "nivel": nivel,
                    }
                )

        self._alertas_actuales = alertas
        self._renderizar_aviso_visual()
        self._renderizar_alertas_actuales()

        if registrar_en_historial and alertas:
            marca_tiempo = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            for a in alertas:
                self._historial_eventos.insert(
                    0,
                    {
                        "fecha": marca_tiempo,
                        "nivel": a["nivel"],
                        "prenda": a["prenda"],
                        "variante": a["variante"],
                        "cantidad": a["cantidad"],
                        "umbral": a["umbral"],
                    },
                )
            self._guardar_historial_eventos()

        self._renderizar_historial_eventos()

    def _renderizar_aviso_visual(self) -> None:
        agotadas = sum(1 for a in self._alertas_actuales if a["nivel"] == "AGOTADA")
        bajas = sum(1 for a in self._alertas_actuales if a["nivel"] == "BAJA")
        total = len(self._alertas_actuales)

        if total > 0:
            self.aviso_regla_box.bgcolor = ft.Colors.with_opacity(0.12, ft.Colors.AMBER_700)
            self.aviso_regla_box.border = ft.Border.all(
                1, ft.Colors.with_opacity(0.45, ft.Colors.AMBER_800)
            )
            self.aviso_regla_box.content = ft.Row(
                controls=[
                    ft.Icon(
                        ft.Icons.WARNING_AMBER_ROUNDED,
                        color=ft.Colors.AMBER_900,
                        size=24,
                    ),
                    ft.Column(
                        controls=[
                            ft.Text(
                                f"Regla activada: {total} variante(s) con disponibilidad <= {self._umbral}",
                                size=13,
                                weight=ft.FontWeight.BOLD,
                                color=ft.Colors.AMBER_900,
                            ),
                            ft.Text(
                                f"{agotadas} agotada(s) (0 uds.) · {bajas} con disponibilidad baja.",
                                size=12,
                                color=PaletaApp.INK_DARK,
                            ),
                        ],
                        spacing=2,
                        expand=True,
                    ),
                ],
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            )
        else:
            self.aviso_regla_box.bgcolor = PaletaApp.AQUA_SOFT
            self.aviso_regla_box.border = ft.Border.all(1, PaletaApp.AQUA_PRIMARY)
            self.aviso_regla_box.content = ft.Row(
                controls=[
                    ft.Icon(
                        ft.Icons.VERIFIED_USER_OUTLINED,
                        color=PaletaApp.AQUA_DARK,
                        size=22,
                    ),
                    ft.Column(
                        controls=[
                            ft.Text(
                                f"Sin alertas activas (umbral actual: <= {self._umbral} uds.)",
                                size=13,
                                weight=ft.FontWeight.BOLD,
                                color=PaletaApp.AQUA_DARK,
                            ),
                            ft.Text(
                                "Todas las variantes evaluadas superan el umbral mínimo configurado.",
                                size=12,
                                color=PaletaApp.INK_MUTED,
                            ),
                        ],
                        spacing=2,
                        expand=True,
                    ),
                ],
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            )

    def _renderizar_alertas_actuales(self) -> None:
        self.alertas_col.controls.clear()
        if not self._alertas_actuales:
            self.alertas_col.controls.append(
                ft.Text(
                    "No hay variantes por debajo o en el umbral definido.",
                    size=12,
                    color=PaletaApp.INK_MUTED,
                )
            )
            return

        for a in self._alertas_actuales:
            es_agotada = a["nivel"] == "AGOTADA"
            color_estado = ft.Colors.RED_800 if es_agotada else ft.Colors.AMBER_900
            self.alertas_col.controls.append(
                ft.Container(
                    content=ft.Row(
                        controls=[
                            ft.Icon(
                                ft.Icons.ERROR_OUTLINE if es_agotada else ft.Icons.WARNING_AMBER_OUTLINED,
                                color=color_estado,
                                size=18,
                            ),
                            ft.Column(
                                controls=[
                                    ft.Text(
                                        f"{a['prenda']} · {a['variante']}",
                                        size=13,
                                        weight=ft.FontWeight.W_600,
                                        color=PaletaApp.INK_DARK,
                                    ),
                                    ft.Text(
                                        f"Estado: {a['nivel']} · Umbral: <= {a['umbral']}",
                                        size=11,
                                        color=PaletaApp.INK_MUTED,
                                    ),
                                ],
                                spacing=1,
                                expand=True,
                            ),
                            ft.Text(
                                f"{a['cantidad']} uds.",
                                size=13,
                                weight=ft.FontWeight.BOLD,
                                color=color_estado,
                            ),
                        ],
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    padding=10,
                    border_radius=10,
                    bgcolor=PaletaApp.BONE_LIGHT,
                    border=ft.Border.all(1, PaletaApp.BORDER_SOFT),
                )
            )

    def _renderizar_historial_eventos(self) -> None:
        fecha_filtro = self._obtener_fecha_filtro()
        eventos_filtrados = [
            ev
            for ev in self._historial_eventos
            if not fecha_filtro or str(ev.get("fecha") or "").startswith(fecha_filtro)
        ]

        if fecha_filtro:
            self.contador_eventos_txt.value = (
                f"{len(eventos_filtrados)} evento(s) en {fecha_filtro} ({len(self._historial_eventos)} total)"
            )
        else:
            self.contador_eventos_txt.value = f"{len(self._historial_eventos)} evento(s) en bitácora"

        self.eventos_col.controls.clear()

        if not eventos_filtrados:
            mensaje_vacio = (
                f"No hay eventos registrados para la fecha {fecha_filtro}."
                if fecha_filtro
                else "Aún no se han registrado eventos de regla de negocio."
            )
            self.eventos_col.controls.append(
                ft.Text(
                    mensaje_vacio,
                    size=12,
                    color=PaletaApp.INK_MUTED,
                )
            )
            return

        for ev in eventos_filtrados[:15]:
            nivel = str(ev.get("nivel") or "BAJA")
            es_agotada = nivel == "AGOTADA"
            color_ev = ft.Colors.RED_800 if es_agotada else ft.Colors.AMBER_900
            self.eventos_col.controls.append(
                ft.Container(
                    content=ft.Row(
                        controls=[
                            ft.Icon(
                                ft.Icons.HISTORY_TOGGLE_OFF,
                                color=color_ev,
                                size=18,
                            ),
                            ft.Column(
                                controls=[
                                    ft.Text(
                                        f"[{nivel}] {ev.get('prenda', '')} · {ev.get('variante', '')}",
                                        size=12,
                                        weight=ft.FontWeight.W_600,
                                        color=PaletaApp.INK_DARK,
                                    ),
                                    ft.Text(
                                        f"{ev.get('fecha', '')} · Disp: {ev.get('cantidad', 0)} (umbral <= {ev.get('umbral', 0)})",
                                        size=11,
                                        color=PaletaApp.INK_MUTED,
                                    ),
                                ],
                                spacing=1,
                                expand=True,
                            ),
                        ],
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    padding=10,
                    border_radius=8,
                    bgcolor=PaletaApp.BONE_LIGHT,
                )
            )

    def _confirmar_limpiar_eventos(self, _e: ft.ControlEvent) -> None:
        if not self._historial_eventos:
            return
        dialogo = DialogoConfirmacion(
            title="Limpiar historial de eventos",
            message="¿Deseas borrar el historial local de eventos generados por la regla de negocio?",
            confirm_text="Limpiar",
            destructive=True,
            on_confirm=self._limpiar_eventos,
        )
        self._page.show_dialog(dialogo)

    def _limpiar_eventos(self) -> None:
        self._historial_eventos = []
        self._guardar_historial_eventos()
        self._renderizar_historial_eventos()
        self.banner_estado.mostrar("Historial de eventos limpiado.", nivel="info")
        self._page.update()