"""Prueba E2E de la GUI sin interacción humana.

Ejecutar: .venv\\Scripts\\python.exe tools\\verificar_gui.py

Simula el flujo real: escribir texto, Leer en voz alta, pausar/reanudar/detener
y exportar MP4. Los cuadros de diálogo se sustituyen por registros para no
bloquear la ejecución.
"""

from __future__ import annotations

import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from tkinter import messagebox  # noqa: E402

AVISOS: list[str] = []


def _registrar(titulo: str) -> None:
    AVISOS.append(titulo)


messagebox.showinfo = lambda titulo, mensaje, **_: _registrar(titulo)
messagebox.showerror = lambda titulo, mensaje, **_: _registrar(titulo)

from src.app import LectorApp  # noqa: E402

FUERA_DE_TIEMPO = 120


def bombear(app: LectorApp, maximo_segundos: float, condicion) -> float:
    """Procesa eventos de tkinter hasta que `condicion` sea verdadera."""
    inicio = time.time()
    while time.time() - inicio < maximo_segundos:
        app.update()
        time.sleep(0.03)
        if condicion():
            return time.time() - inicio
    raise AssertionError("Se agotó el tiempo esperando una condición de la GUI.")


def main() -> int:
    app = LectorApp()
    try:
        # 1) escribir texto
        texto = "Prueba completa de la aplicación. ¡Funciona la lectura en voz alta!"
        app._textbox.insert("1.0", texto)

        # 2) Leer en voz alta (genera y reproduce)
        app._on_read()
        assert app._generating, "no se inició la generación"
        bombear(app, FUERA_DE_TIEMPO, lambda: not app._generating)
        assert app._audio_file is not None and app._audio_file.stat().st_size > 5000, "audio vacío"
        bombear(app, 10, lambda: app._playing)
        assert app._playing, "no se inició la reproducción"
        print("OK  lectura en voz alta (generó y reprodujo)")

        # 3) pausar / reanudar / detener
        app._on_pause()
        assert app._paused, "no se pausó"
        app._on_pause()
        assert not app._paused, "no se reanudó"
        app._on_stop()
        assert not app._playing, "no se detuvo"
        print("OK  pausar / reanudar / detener")

        # 4) el audio sigue siendo válido para el mismo texto (no regenera)
        assert app._audio_is_current(texto), "perdió el audio válido"
        # cambiar el texto lo invalida
        app._textbox.insert("end", " Texto nuevo.")
        assert not app._audio_is_current(app._current_text()), "no detectó texto editado"
        app._textbox.delete("1.0", "end")
        app._textbox.insert("1.0", texto)
        print("OK  detección de texto editado")

        # 5) guardar como MP4 usando el audio ya generado
        salida = Path("salida_e2e") / "prueba.mp4"
        app._format_var.set("MP4")
        app._export_async(salida, "MP4")
        bombear(app, FUERA_DE_TIEMPO, lambda: salida.is_file() and salida.stat().st_size > 0)
        bombear(app, 10, lambda: str(app._save_button.cget("state")) == "normal")
        assert b"ftyp" in salida.read_bytes()[:64], "MP4 inválido"
        assert any("Guardado" in a for a in AVISOS), "no confirmó el guardado"
        print("OK  guardar audio en MP4 (contenedor válido)")
    finally:
        app._on_close()  # destroy + limpieza del directorio temporal de sesión
        shutil.rmtree("salida_e2e", ignore_errors=True)

    print("E2E COMPLETO: todo OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
