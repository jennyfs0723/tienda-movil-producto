from typing import Any, Callable

import flet as ft

from models import PrendaModel
from services.api_client import (
    ApiConnectionError,
    ApiError,
    ApiForbiddenError,
    ApiUnauthorizedError,
)
from services.dashboard_service import DashboardService
from services.prendas_service import PrendasService
from ui.components import (
    BannerEstado,
    CajaCarga,
    PaletaApp,
    TarjetaIndicador,
)

try:
    import flet_charts as fch

    _CHARTS_DISPONIBLES = True
except ImportError:
    fch = None  # type: ignore[assignment]
    _CHARTS_DISPONIBLES = False


class PantallaDashboard(ft.Column):
    """Pantalla principal de indicadores, gráficos, últimos registros y API pública."""

    def __init__(
        self,
        page: ft.Page,
        dashboard_service: DashboardService,
        prendas_service: PrendasService,
        on_unauthorized: Callable[[str], None],
    ):
        self._page = page
        self.dashboard_service = dashboard_service
        self.prendas_service = prendas_service
        self.on_unauthorized = on_unauthorized

        self.banner_estado = BannerEstado(on_retry=self.cargar_datos)
        self.caja_carga = CajaCarga("Cargando indicadores, gráficos y datos públicos...")

        self._inicializar_kpis()
        self._inicializar_secciones()
        self._construir_layout()

    # ------------------------------------------------------------------
    # Construcción de UI
    # ------------------------------------------------------------------
    def _inicializar_kpis(self) -> None:
        self.kpi_prendas = TarjetaIndicador(
            title="Total prendas",
            value="0",
            subtitle="Sincronizado con API",
            icon=ft.Icons.CHECKROOM_OUTLINED,
            accent_color=PaletaApp.AQUA_PRIMARY,
        )
        self.kpi_stock = TarjetaIndicador(
            title="Disponibilidad",
            value="0",
            subtitle="Unidades reportadas",
            icon=ft.Icons.INVENTORY_2_OUTLINED,
            accent_color=PaletaApp.AQUA_DARK,
        )
        self.kpi_valor = TarjetaIndicador(
            title="Valor catálogo",
            value="$0",
            subtitle="Suma de precios",
            icon=ft.Icons.PAYMENTS_OUTLINED,
            accent_color=PaletaApp.AQUA_PRIMARY,
        )
        self.kpi_bajo_stock = TarjetaIndicador(
            title="Marcas registradas",
            value="0",
            subtitle="Marcas distintas",
            icon=ft.Icons.SELL_OUTLINED,
            accent_color=PaletaApp.AQUA_DARK,
        )

    def _crear_tarjeta_grafica(self) -> ft.Container:
        return ft.Container(
            padding=14,
            border_radius=12,
            bgcolor=PaletaApp.BONE_CARD,
            border=ft.Border.all(1, PaletaApp.BORDER_SOFT),
            expand=True,
        )

    def _inicializar_secciones(self) -> None:
        self.bar_chart_container = self._crear_tarjeta_grafica()
        self.pie_chart_container = self._crear_tarjeta_grafica()
        self.line_chart_container = self._crear_tarjeta_grafica()

        self.recent_list = ft.Column(spacing=8, tight=True)
        self.public_api_list = ft.Column(spacing=6, tight=True)

    def _construir_layout(self) -> None:
        refresh_btn = ft.OutlinedButton(
            content=ft.Text("Actualizar", color=PaletaApp.AQUA_PRIMARY),
            icon=ft.Icons.REFRESH,
            style=ft.ButtonStyle(
                side=ft.Border.all(1, PaletaApp.AQUA_PRIMARY),
                shape=ft.RoundedRectangleBorder(radius=8),
            ),
            on_click=lambda _e: self.cargar_datos(),
        )

        super().__init__(
            controls=[
                ft.Row(
                    controls=[
                        ft.Column(
                            controls=[
                                ft.Text(
                                    "Dashboard",
                                    size=22,
                                    weight=ft.FontWeight.BOLD,
                                    color=PaletaApp.INK_DARK,
                                ),
                                ft.Text(
                                    "Indicadores, comparativos, tendencias y API pública",
                                    size=12,
                                    color=PaletaApp.INK_MUTED,
                                ),
                            ],
                            spacing=2,
                            expand=True,
                        ),
                        refresh_btn,
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                ),
                self.banner_estado,
                self.caja_carga,
                ft.ResponsiveRow(
                    controls=[
                        ft.Container(content=self.kpi_prendas, col={"xs": 12, "sm": 6, "md": 3}),
                        ft.Container(content=self.kpi_stock, col={"xs": 12, "sm": 6, "md": 3}),
                        ft.Container(content=self.kpi_valor, col={"xs": 12, "sm": 6, "md": 3}),
                        ft.Container(content=self.kpi_bajo_stock, col={"xs": 12, "sm": 6, "md": 3}),
                    ],
                    run_spacing=10,
                ),
                ft.ResponsiveRow(
                    controls=[
                        ft.Container(content=self.bar_chart_container, col={"xs": 12, "md": 4}),
                        ft.Container(content=self.pie_chart_container, col={"xs": 12, "md": 4}),
                        ft.Container(content=self.line_chart_container, col={"xs": 12, "md": 4}),
                    ],
                    run_spacing=12,
                ),
                ft.ResponsiveRow(
                    controls=[
                        ft.Container(
                            content=ft.Column(
                                controls=[
                                    ft.Text(
                                        "Últimos registros",
                                        size=15,
                                        weight=ft.FontWeight.BOLD,
                                        color=PaletaApp.INK_DARK,
                                    ),
                                    ft.Divider(height=8, color=PaletaApp.BORDER_SOFT),
                                    self.recent_list,
                                ],
                                spacing=6,
                                tight=True,
                            ),
                            padding=16,
                            border_radius=12,
                            bgcolor=PaletaApp.BONE_CARD,
                            border=ft.Border.all(1, PaletaApp.BORDER_SOFT),
                            col={"xs": 12, "md": 7},
                        ),
                        ft.Container(
                            content=ft.Column(
                                controls=[
                                    ft.Text(
                                        "API Pública (Departamentos)",
                                        size=15,
                                        weight=ft.FontWeight.BOLD,
                                        color=PaletaApp.INK_DARK,
                                    ),
                                    ft.Text(
                                        "Consumida vía endpoint de tu API v1",
                                        size=11,
                                        color=PaletaApp.INK_MUTED,
                                    ),
                                    ft.Divider(height=8, color=PaletaApp.BORDER_SOFT),
                                    self.public_api_list,
                                ],
                                spacing=4,
                                tight=True,
                            ),
                            padding=16,
                            border_radius=12,
                            bgcolor=PaletaApp.BONE_CARD,
                            border=ft.Border.all(1, PaletaApp.BORDER_SOFT),
                            col={"xs": 12, "md": 5},
                        ),
                    ],
                    run_spacing=12,
                ),
            ],
            spacing=14,
            scroll=ft.ScrollMode.AUTO,
            expand=True,
        )

    # ------------------------------------------------------------------
    # Helpers de acceso seguro al modelo PrendaModel
    # ------------------------------------------------------------------
    @staticmethod
    def _marca_prenda(prenda: PrendaModel) -> str:
        val = getattr(prenda, "marca", None) or getattr(prenda, "brand", None) or ""
        return str(val).strip()

    @staticmethod
    def _tipo_prenda(prenda: PrendaModel) -> str:
        val = getattr(prenda, "tipo", None) or getattr(prenda, "type", None) or ""
        return str(val).strip()

    @staticmethod
    def _precio_prenda(prenda: PrendaModel) -> float:
        raw = getattr(prenda, "precio", None)
        if raw is None:
            raw = getattr(prenda, "price", 0)
        try:
            return float(raw or 0)
        except (TypeError, ValueError):
            return 0.0

    @staticmethod
    def _disponibilidad_prenda(prenda: PrendaModel) -> int:
        extra = getattr(prenda, "extra", {}) or {}
        if isinstance(extra, dict):
            for clave in ("cantidad_disponible", "cantidad", "stock", "total_stock"):
                if clave in extra and extra[clave] is not None:
                    try:
                        return int(float(extra[clave]))
                    except (TypeError, ValueError):
                        pass
        return 0

    # ------------------------------------------------------------------
    # Carga y renderizado de datos
    # ------------------------------------------------------------------
    def cargar_datos(self) -> None:
        self.banner_estado.ocultar()
        self.caja_carga.establecer_cargando(True)
        self._page.update()

        summary: dict[str, Any] = {}
        prendas: list[PrendaModel] = []
        departamentos: list[dict[str, Any]] = []

        try:
            summary = self.dashboard_service.get_summary()
        except ApiUnauthorizedError as exc:
            self.caja_carga.establecer_cargando(False)
            self.on_unauthorized(exc.message)
            return
        except ApiForbiddenError as exc:
            self.banner_estado.mostrar(exc.message, nivel="warning")
        except ApiConnectionError as exc:
            self.caja_carga.establecer_cargando(False)
            self.banner_estado.mostrar(exc.message, nivel="error", on_retry=self.cargar_datos)
            self._page.update()
            return
        except ApiError as exc:
            self.banner_estado.mostrar(exc.message, nivel="error", on_retry=self.cargar_datos)

        try:
            prendas, _ = self.prendas_service.list_prendas(params={"per_page": 50})
        except ApiUnauthorizedError as exc:
            self.caja_carga.establecer_cargando(False)
            self.on_unauthorized(exc.message)
            return
        except ApiError:
            prendas = []

        try:
            departamentos = self.dashboard_service.get_departamentos()
        except ApiUnauthorizedError as exc:
            self.caja_carga.establecer_cargando(False)
            self.on_unauthorized(exc.message)
            return
        except ApiError:
            departamentos = []

        self._render_kpis(summary, prendas)
        self._render_charts(summary, prendas)
        self._render_recent(prendas)
        self._render_public_api(departamentos)

        self.caja_carga.establecer_cargando(False)
        self._page.update()

    def _render_kpis(self, summary: dict[str, Any], prendas: list[PrendaModel]) -> None:
        total_prendas = summary.get("total_prendas", summary.get("prendas_count", len(prendas)))
        total_disp = summary.get(
            "total_disponible",
            summary.get("total_stock", sum(self._disponibilidad_prenda(p) for p in prendas)),
        )
        valor_total = summary.get(
            "valor_inventario",
            summary.get("total_valor", sum(self._precio_prenda(p) for p in prendas)),
        )
        marcas_unicas = {
            self._marca_prenda(p).lower()
            for p in prendas
            if self._marca_prenda(p)
        }
        total_marcas = summary.get("total_marcas", len(marcas_unicas))

        self.kpi_prendas.actualizar_valores(str(total_prendas), "Registros activos en API")
        self.kpi_stock.actualizar_valores(str(total_disp), "Unidades en variantes")
        self.kpi_valor.actualizar_valores(f"${float(valor_total or 0):,.0f}", "Precio acumulado")
        self.kpi_bajo_stock.actualizar_valores(str(total_marcas), "Marcas activas")

    def _render_charts(self, summary: dict[str, Any], prendas: list[PrendaModel]) -> None:
        self._render_barras(summary, prendas)
        self._render_distribucion(prendas)
        self._render_tendencia(summary, prendas)

    def _render_barras(self, summary: dict[str, Any], prendas: list[PrendaModel]) -> None:
        series_bar = summary.get("comparativo_periodos") or summary.get("bar_chart") or []
        puntos: list[tuple[str, float]] = []

        if isinstance(series_bar, list) and series_bar:
            for idx, item in enumerate(series_bar[:5]):
                val = float(
                    item.get("total", item.get("value", item.get("cantidad_disponible", item.get("stock", 0))))
                    or 0
                )
                lbl = str(item.get("label") or item.get("periodo") or item.get("mes") or f"P{idx + 1}")
                puntos.append((lbl, val))
        else:
            for idx, p in enumerate(prendas[:5]):
                puntos.append((p.nombre or f"#{idx + 1}", self._precio_prenda(p)))

        if not puntos or not _CHARTS_DISPONIBLES or fch is None:
            self.bar_chart_container.content = ft.Column(
                controls=[
                    ft.Text("Comparativo de precios", size=14, weight=ft.FontWeight.BOLD, color=PaletaApp.INK_DARK),
                    ft.Text(
                        "Sin datos disponibles." if not puntos else "flet-charts no disponible.",
                        size=12,
                        color=PaletaApp.INK_MUTED,
                    ),
                ],
                spacing=8,
                tight=True,
            )
            return

        max_val = max((v for _, v in puntos), default=1.0) or 1.0
        grupos = [
            fch.BarChartGroup(
                x=idx,
                rods=[
                    fch.BarChartRod(
                        from_y=0,
                        to_y=max(0.0, valor),
                        width=18,
                        color=PaletaApp.AQUA_PRIMARY if idx % 2 == 0 else PaletaApp.AQUA_DARK,
                        border_radius=4,
                    )
                ],
            )
            for idx, (_, valor) in enumerate(puntos)
        ]
        leyenda = ft.Row(
            controls=[
                ft.Text(f"{idx + 1}: {lbl}", size=10, color=PaletaApp.INK_MUTED)
                for idx, (lbl, _) in enumerate(puntos)
            ],
            wrap=True,
            spacing=8,
        )

        try:
            chart = fch.BarChart(
                groups=grupos,
                min_y=0,
                max_y=max(max_val * 1.2, 10.0),
                interactive=True,
                expand=True,
            )
            self.bar_chart_container.content = ft.Column(
                controls=[
                    ft.Text("Comparativo de precios", size=14, weight=ft.FontWeight.BOLD, color=PaletaApp.INK_DARK),
                    ft.Container(content=chart, height=155),
                    leyenda,
                ],
                spacing=8,
                tight=True,
            )
        except Exception as exc:
            self.bar_chart_container.content = ft.Text(
                f"No se pudo mostrar BarChart: {exc}",
                size=11,
                color=PaletaApp.INK_MUTED,
            )

    def _render_distribucion(self, prendas: list[PrendaModel]) -> None:
        tipo_counts: dict[str, int] = {}
        for p in prendas:
            tipo_name = self._tipo_prenda(p) or "Sin tipo"
            tipo_counts[tipo_name] = tipo_counts.get(tipo_name, 0) + 1

        colores = [
            PaletaApp.AQUA_PRIMARY,
            PaletaApp.AQUA_DARK,
            "#3B8EA5",
            "#7FB3B8",
            "#9E9582",
        ]

        if not tipo_counts or not _CHARTS_DISPONIBLES or fch is None:
            self.pie_chart_container.content = ft.Column(
                controls=[
                    ft.Text("Por tipo", size=14, weight=ft.FontWeight.BOLD, color=PaletaApp.INK_DARK),
                    ft.Text(
                        "Sin tipos registrados." if not tipo_counts else "flet-charts no disponible.",
                        size=12,
                        color=PaletaApp.INK_MUTED,
                    ),
                ],
                spacing=8,
                tight=True,
            )
            return

        secciones = [
            fch.PieChartSection(
                value=float(count),
                title=f"{tipo_label}: {count}",
                color=colores[idx % len(colores)],
                radius=52,
            )
            for idx, (tipo_label, count) in enumerate(list(tipo_counts.items())[:5])
        ]

        try:
            chart = fch.PieChart(
                sections=secciones,
                sections_space=2,
                center_space_radius=18,
                expand=True,
            )
            self.pie_chart_container.content = ft.Column(
                controls=[
                    ft.Text("Por tipo", size=14, weight=ft.FontWeight.BOLD, color=PaletaApp.INK_DARK),
                    ft.Container(content=chart, height=175),
                ],
                spacing=8,
                tight=True,
            )
        except Exception as exc:
            self.pie_chart_container.content = ft.Text(
                f"No se pudo mostrar PieChart: {exc}",
                size=11,
                color=PaletaApp.INK_MUTED,
            )

    def _render_tendencia(self, summary: dict[str, Any], prendas: list[PrendaModel]) -> None:
        series_line = summary.get("tendencia") or summary.get("line_chart") or []
        puntos: list[tuple[str, float]] = []

        if isinstance(series_line, list) and series_line:
            for idx, item in enumerate(series_line[:5]):
                y_val = float(item.get("total", item.get("value", item.get("valor", 0))) or 0)
                lbl = str(item.get("label") or item.get("fecha") or item.get("periodo") or f"#{idx + 1}")
                puntos.append((lbl, y_val))
        else:
            marcas_precio: dict[str, float] = {}
            for p in prendas:
                marca = self._marca_prenda(p) or "General"
                marcas_precio[marca] = marcas_precio.get(marca, 0.0) + self._precio_prenda(p)
            for marca, total_marca in list(marcas_precio.items())[:5]:
                puntos.append((marca, total_marca))

        if not puntos or not _CHARTS_DISPONIBLES or fch is None:
            self.line_chart_container.content = ft.Column(
                controls=[
                    ft.Text("Por marca", size=14, weight=ft.FontWeight.BOLD, color=PaletaApp.INK_DARK),
                    ft.Text(
                        "Sin datos por marca." if not puntos else "flet-charts no disponible.",
                        size=12,
                        color=PaletaApp.INK_MUTED,
                    ),
                ],
                spacing=8,
                tight=True,
            )
            return

        max_val = max((v for _, v in puntos), default=1.0) or 1.0
        data_points = [
            fch.LineChartDataPoint(x=float(idx), y=max(0.0, valor))
            for idx, (_, valor) in enumerate(puntos)
        ]
        leyenda = ft.Row(
            controls=[
                ft.Text(f"{idx}: {lbl}", size=10, color=PaletaApp.INK_MUTED)
                for idx, (lbl, _) in enumerate(puntos)
            ],
            wrap=True,
            spacing=8,
        )

        try:
            chart = fch.LineChart(
                data_series=[
                    fch.LineChartData(
                        points=data_points,
                        color=PaletaApp.AQUA_PRIMARY,
                        stroke_width=3,
                    )
                ],
                min_y=0,
                max_y=max(max_val * 1.2, 10.0),
                interactive=True,
                expand=True,
            )
            self.line_chart_container.content = ft.Column(
                controls=[
                    ft.Text("Por marca", size=14, weight=ft.FontWeight.BOLD, color=PaletaApp.INK_DARK),
                    ft.Container(content=chart, height=155),
                    leyenda,
                ],
                spacing=8,
                tight=True,
            )
        except Exception as exc:
            self.line_chart_container.content = ft.Text(
                f"No se pudo mostrar LineChart: {exc}",
                size=11,
                color=PaletaApp.INK_MUTED,
            )

    def _render_recent(self, prendas: list[PrendaModel]) -> None:
        self.recent_list.controls.clear()
        if not prendas:
            self.recent_list.controls.append(
                ft.Text("No hay registros recientes para mostrar.", size=12, color=PaletaApp.INK_MUTED)
            )
            return

        for p in prendas[:5]:
            marca = self._marca_prenda(p) or "Sin marca"
            tipo = self._tipo_prenda(p) or "Sin tipo"
            precio = self._precio_prenda(p)

            self.recent_list.controls.append(
                ft.Container(
                    content=ft.Row(
                        controls=[
                            ft.Icon(ft.Icons.LABEL_OUTLINE, size=18, color=PaletaApp.AQUA_PRIMARY),
                            ft.Column(
                                controls=[
                                    ft.Text(p.nombre, size=13, weight=ft.FontWeight.W_600, color=PaletaApp.INK_DARK),
                                    ft.Text(
                                        f"Marca: {marca} · Tipo: {tipo}",
                                        size=11,
                                        color=PaletaApp.INK_MUTED,
                                    ),
                                ],
                                spacing=1,
                                expand=True,
                            ),
                            ft.Text(f"${precio:,.0f}", size=13, weight=ft.FontWeight.BOLD, color=PaletaApp.AQUA_DARK),
                        ],
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    padding=10,
                    border_radius=8,
                    bgcolor=PaletaApp.BONE_LIGHT,
                )
            )

    def _render_public_api(self, departamentos: list[dict[str, Any]]) -> None:
        self.public_api_list.controls.clear()
        if not departamentos:
            self.public_api_list.controls.append(
                ft.Text(
                    "Sin datos de departamentos disponibles en este momento.",
                    size=12,
                    color=PaletaApp.INK_MUTED,
                )
            )
            return

        for item in departamentos[:8]:
            nombre = str(item.get("name") or item.get("nombre") or item.get("departamento") or "Registro")
            detalle = str(item.get("description") or item.get("codigo") or item.get("id") or "")
            self.public_api_list.controls.append(
                ft.Row(
                    controls=[
                        ft.Icon(ft.Icons.PUBLIC, size=15, color=PaletaApp.AQUA_PRIMARY),
                        ft.Text(nombre, size=12, weight=ft.FontWeight.W_500, color=PaletaApp.INK_DARK, expand=True),
                        ft.Text(detalle, size=11, color=PaletaApp.INK_MUTED),
                    ],
                    spacing=8,
                )
            )