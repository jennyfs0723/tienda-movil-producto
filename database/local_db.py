from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any


def _default_db_path() -> Path:
    base_dir = Path(
        os.getenv("FLET_APP_STORAGE_DATA")
        or os.getenv("APP_DATA_DIR")
        or Path(__file__).resolve().parent.parent
    )
    return base_dir / "database" / "tienda_movil_cache.db"


class LocalDatabase:
    """Almacenamiento local con SQLite para respaldo sin conexión y sincronización."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        self.db_path = Path(db_path) if db_path else _default_db_path()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    # ------------------------------------------------------------------
    # Conexión e inicialización del esquema SQLite
    # ------------------------------------------------------------------
    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS cache_entidades (
                    clave TEXT PRIMARY KEY,
                    payload_json TEXT NOT NULL,
                    actualizado_en TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS estado_sync (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    en_linea INTEGER NOT NULL DEFAULT 1,
                    ultima_sincronizacion TEXT,
                    ultimo_mensaje TEXT
                )
                """
            )
            conn.execute(
                """
                INSERT OR IGNORE INTO estado_sync (id, en_linea, ultima_sincronizacion, ultimo_mensaje)
                VALUES (1, 1, NULL, 'Listo para sincronizar')
                """
            )
            conn.commit()

    # ------------------------------------------------------------------
    # Caché de entidades y colas locales
    # ------------------------------------------------------------------
    def guardar_datos(self, clave: str, datos: Any, marcar_sync: bool = True) -> str:
        ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        serializado = json.dumps(datos, ensure_ascii=False, default=str)
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO cache_entidades (clave, payload_json, actualizado_en)
                VALUES (?, ?, ?)
                ON CONFLICT(clave) DO UPDATE SET
                    payload_json = excluded.payload_json,
                    actualizado_en = excluded.actualizado_en
                """,
                (clave, serializado, ahora),
            )
            if marcar_sync:
                conn.execute(
                    """
                    UPDATE estado_sync
                    SET en_linea = 1,
                        ultima_sincronizacion = ?,
                        ultimo_mensaje = 'Sincronizado con la API'
                    WHERE id = 1
                    """,
                    (ahora,),
                )
            conn.commit()
        return ahora

    def obtener_datos(self, clave: str, por_defecto: Any = None) -> Any:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT payload_json FROM cache_entidades WHERE clave = ?",
                (clave,),
            ).fetchone()
        if not row:
            return por_defecto
        try:
            return json.loads(row["payload_json"])
        except (ValueError, TypeError):
            return por_defecto

    def limpiar_cache(self) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM cache_entidades")
            conn.commit()

    # ------------------------------------------------------------------
    # Estado de conexión y sincronización
    # ------------------------------------------------------------------
    def registrar_estado_conexion(self, en_linea: bool, mensaje: str = "") -> None:
        with self._connect() as conn:
            if mensaje:
                conn.execute(
                    """
                    UPDATE estado_sync
                    SET en_linea = ?, ultimo_mensaje = ?
                    WHERE id = 1
                    """,
                    (1 if en_linea else 0, mensaje),
                )
            else:
                conn.execute(
                    """
                    UPDATE estado_sync
                    SET en_linea = ?
                    WHERE id = 1
                    """,
                    (1 if en_linea else 0,),
                )
            conn.commit()

    def obtener_estado_sync(self) -> dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT en_linea, ultima_sincronizacion, ultimo_mensaje FROM estado_sync WHERE id = 1"
            ).fetchone()
        if not row:
            return {
                "en_linea": True,
                "ultima_sincronizacion": None,
                "ultimo_mensaje": "",
            }
        return {
            "en_linea": bool(row["en_linea"]),
            "ultima_sincronizacion": row["ultima_sincronizacion"],
            "ultimo_mensaje": row["ultimo_mensaje"] or "",
        }


local_db = LocalDatabase()