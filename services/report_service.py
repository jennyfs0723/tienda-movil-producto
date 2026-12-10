from __future__ import annotations

import csv
import os
from datetime import datetime
from pathlib import Path
from typing import Any


class ReportService:
    """Genera reportes locales (CSV/Excel y PDF) en una ruta accesible del dispositivo."""

    def __init__(self, base_dir: str | Path | None = None) -> None:
        self.output_dir = self._resolver_directorio_salida(base_dir)

    # ------------------------------------------------------------------
    # Resolución de directorio de salida (Android / Desktop)
    # ------------------------------------------------------------------
    @staticmethod
    def _directorio_respaldo() -> Path:
        root = Path(
            os.getenv("FLET_APP_STORAGE_DATA")
            or os.getenv("APP_DATA_DIR")
            or os.getenv("APPDATA")
            or "."
        )
        return root / "TiendaMovilFlet" / "reportes"

    @classmethod
    def _resolver_directorio_salida(cls, base_dir: str | Path | None) -> Path:
        if base_dir is not None:
            destino = Path(base_dir)
            destino.mkdir(parents=True, exist_ok=True)
            return destino

        # En Android intentamos guardar en carpetas visibles por el gestor de archivos
        candidatos_android = [
            Path("/storage/emulated/0/Download/TiendaMovilFlet"),
            Path("/storage/emulated/0/Documents/TiendaMovilFlet"),
        ]
        for candidato in candidatos_android:
            try:
                if candidato.parent.exists():
                    candidato.mkdir(parents=True, exist_ok=True)
                    prueba = candidato / ".write_test"
                    prueba.write_text("ok", encoding="utf-8")
                    prueba.unlink(missing_ok=True)
                    return candidato
            except Exception:
                continue

        respaldo = cls._directorio_respaldo()
        respaldo.mkdir(parents=True, exist_ok=True)
        return respaldo

    def _nombre_archivo(self, prefijo: str, extension: str) -> Path:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return self.output_dir / f"{prefijo}_{stamp}.{extension.lstrip('.')}"

    # ------------------------------------------------------------------
    # Serialización de registros
    # ------------------------------------------------------------------
    @staticmethod
    def _serializar_prenda(
        prenda: Any,
        variantes_por_prenda: dict[str, int],
        disponibilidad_por_prenda: dict[str, int],
    ) -> dict[str, Any]:
        if isinstance(prenda, dict):
            pid = str(prenda.get("id") or "")
            return {
                "ID": prenda.get("id", ""),
                "Prenda": prenda.get("nombre", ""),
                "Marca": prenda.get("marca", "") or "-",
                "Tipo": prenda.get("tipo", "") or "-",
                "Precio": prenda.get("precio", 0),
                "Variantes": variantes_por_prenda.get(pid, 0),
                "Disponible": disponibilidad_por_prenda.get(pid, 0),
            }

        pid = str(getattr(prenda, "id", "") or "")
        return {
            "ID": getattr(prenda, "id", ""),
            "Prenda": getattr(prenda, "nombre", ""),
            "Marca": getattr(prenda, "marca", "") or "-",
            "Tipo": getattr(prenda, "tipo", "") or "-",
            "Precio": getattr(prenda, "precio", 0),
            "Variantes": variantes_por_prenda.get(pid, 0),
            "Disponible": disponibilidad_por_prenda.get(pid, 0),
        }

    # ------------------------------------------------------------------
    # Exportación CSV (compatible con Excel) y PDF
    # ------------------------------------------------------------------
    def exportar_excel_csv(
        self,
        prendas: list[Any],
        variantes_por_prenda: dict[str, int] | None = None,
        disponibilidad_por_prenda: dict[str, int] | None = None,
        filtros: dict[str, Any] | None = None,
    ) -> str:
        ruta = self._nombre_archivo("reporte_historial", "csv")
        var_map = variantes_por_prenda or {}
        disp_map = disponibilidad_por_prenda or {}
        filas = [self._serializar_prenda(p, var_map, disp_map) for p in prendas]

        with ruta.open("w", newline="", encoding="utf-8-sig") as f:
            columnas = ["ID", "Prenda", "Marca", "Tipo", "Precio", "Variantes", "Disponible"]
            writer = csv.DictWriter(f, fieldnames=columnas)
            writer.writeheader()
            for fila in filas:
                writer.writerow(fila)

        return str(ruta)

    def exportar_pdf(
        self,
        prendas: list[Any],
        variantes_por_prenda: dict[str, int] | None = None,
        disponibilidad_por_prenda: dict[str, int] | None = None,
        filtros: dict[str, Any] | None = None,
    ) -> str:
        ruta = self._nombre_archivo("reporte_historial", "pdf")
        var_map = variantes_por_prenda or {}
        disp_map = disponibilidad_por_prenda or {}
        filas = [self._serializar_prenda(p, var_map, disp_map) for p in prendas]

        lineas_texto: list[str] = ["Reporte de Historial - Tienda Movil"]
        if filtros:
            activos = [f"{k}={v}" for k, v in filtros.items() if v]
            if activos:
                lineas_texto.append("Filtros: " + ", ".join(activos))
        lineas_texto.append("-" * 70)

        if filas:
            for idx, fila in enumerate(filas, start=1):
                linea = (
                    f"{idx}. {fila['Prenda']} | Marca: {fila['Marca']} | "
                    f"Tipo: {fila['Tipo']} | Precio: ${fila['Precio']} | "
                    f"Var: {fila['Variantes']} | Disp: {fila['Disponible']}"
                )
                lineas_texto.append(linea[:105])
        else:
            lineas_texto.append("Sin registros para exportar.")

        contenido_stream = ["BT", "/F1 10 Tf", "40 750 Td", "14 TL"]
        for i, linea in enumerate(lineas_texto[:45]):
            limpia = (
                linea.encode("latin-1", errors="replace")
                .decode("latin-1")
                .replace("\\", "\\\\")
                .replace("(", "\\(")
                .replace(")", "\\)")
            )
            if i == 0:
                contenido_stream.append(f"({limpia}) Tj")
            else:
                contenido_stream.append(f"T* ({limpia}) Tj")
        contenido_stream.append("ET")
        stream_bytes = "\n".join(contenido_stream).encode("latin-1")

        objetos = [
            b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
            b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
            b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n",
            b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
            f"5 0 obj\n<< /Length {len(stream_bytes)} >>\nstream\n".encode("latin-1")
            + stream_bytes
            + b"\nendstream\nendobj\n",
        ]

        pdf = bytearray(b"%PDF-1.4\n")
        offsets = [0]
        for obj in objetos:
            offsets.append(len(pdf))
            pdf.extend(obj)

        xref_pos = len(pdf)
        pdf.extend(f"xref\n0 {len(objetos) + 1}\n".encode("latin-1"))
        pdf.extend(b"0000000000 65535 f \n")
        for off in offsets[1:]:
            pdf.extend(f"{off:010d} 00000 n \n".encode("latin-1"))

        pdf.extend(
            f"trailer\n<< /Size {len(objetos) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode(
                "latin-1"
            )
        )
        ruta.write_bytes(bytes(pdf))
        return str(ruta)