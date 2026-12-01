"""Prueba E2E de la GUI sin interacción humana.

Ejecutar: .venv\\Scripts\\python.exe tools\\verificar_gui.py

Simula el flujo real: escribir texto, Leer en voz alta, buscar posición
(saltar a un punto, ⏪10 s, buscar en pausa, arrastrar el slider), pausar,
detener y exportar MP4. Los cuadros de diálogo se sustituyen por registros
para no bloquear la ejecución.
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

from src import audio  # noqa: E402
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
        # 1) escribir texto (largo: el audio debe durar lo suficiente para buscar)
        texto = (
            "Prueba completa de la aplicación. ¡Funciona la lectura en voz alta! "
            "Este texto es un poco más largo, con varias frases, para poder probar "
            "la barra de posición del audio generado."
        )
        app._textbox.insert("1.0", texto)

        # 2) Leer en voz alta (genera y reproduce)
        app._on_read()
        assert app._generating, "no se inició la generación"
        bombear(app, FUERA_DE_TIEMPO, lambda: not app._generating)
        assert app._audio_file is not None and app._audio_file.stat().st_size > 5000, "audio vacío"
        bombear(app, 10, lambda: app._playing)
        assert app._playing, "no se inició la reproducción"
        print("OK  lectura en voz alta (generó y reprodujo)")

        # 3) barra de posición: buscar la mitad exacta del audio
        duracion = app._duration
        assert duracion >= 6, f"audio demasiado corto ({duracion:.1f} s) para probar la búsqueda"
        mitad = duracion / 2
        app._seek(mitad)
        time.sleep(0.6)
        app.update()
        posicion = audio.get_position_seconds()
        assert abs(posicion - mitad) <= 1.0, f"seek: pos={posicion:.1f}, esperado≈{mitad:.1f}"
        assert app._playing, "el seek no dejó la reproducción activa"
        print(f"OK  buscar posición exacta ({mitad:.1f} s de {duracion:.1f} s)")

        # 4) ⏪ 10 s
        app._seek_relativo(-10)
        time.sleep(0.4)
        app.update()
        posicion = audio.get_position_seconds()
        assert posicion <= 1.0, f"⏪10s: pos={posicion:.1f}, esperado≈0"
        print("OK  ⏪ 10 s (retrocedió hasta el principio)")

        # 5) buscar en pausa y reanudar desde el punto elegido
        app._on_pause()
        assert app._paused, "no se pausó"
        app._seek(mitad)
        assert audio.esta_pausado(), "el seek en pausa debería mantener la pausa"
        app._on_pause()  # reanudar
        time.sleep(0.4)
        app.update()
        posicion = audio.get_position_seconds()
        assert abs(posicion - mitad) <= 1.2, f"reanudar: pos={posicion:.1f}, esperado≈{mitad:.1f}"
        print("OK  buscar en pausa + reanudar desde el punto elegido")

        # 6) arrastre del slider (con anti-rebote)
        objetivo = mitad + 1.5
        app._on_scrub(objetivo)
        assert app._scrub_pending is not None, "el arrastre no registró la posición"
        time.sleep(0.3)
        app.update()
        time.sleep(0.1)
        app.update()
        assert app._scrub_pending is None, "el anti-rebote no ejecutó la búsqueda"
        posicion = audio.get_position_seconds()
        assert (
            abs(posicion - objetivo) <= 1.2
        ), f"scrub: pos={posicion:.1f}, esperado≈{objetivo:.1f}"
        print("OK  arrastre del slider con anti-rebote")

        # 7) detener deja la barra en cero (con tolerancia: el slider cuantiza en pasos)
        app._on_stop()
        assert not app._playing, "no se detuvo"
        assert abs(app._seek_slider.get()) < 0.05, "detener no volvió la barra a cero"
        print("OK  pausar / reanudar / detener")

        # 8) el audio sigue siendo válido para el mismo texto (no regenera)
        assert app._audio_is_current(texto), "perdió el audio válido"
        # cambiar el texto lo invalida
        app._textbox.insert("end", " Texto nuevo.")
        assert not app._audio_is_current(app._current_text()), "no detectó texto editado"
        app._textbox.delete("1.0", "end")
        app._textbox.insert("1.0", texto)
        print("OK  detección de texto editado")

        # 8b) modo locutor: tono grave genera un audio DISTINTO
        audio_normal = app._audio_file
        app._locutor_var.set(True)
        app._on_locutor_toggle()
        assert app._pitch_actual() == "-15Hz", "el tono grave no se aplicó"
        assert app._rate_var.get() == -10, "la sugerencia de ritmo pausado no se aplicó"
        app._on_read()
        assert app._generating, "el modo locutor no regeneró el audio"
        bombear(app, FUERA_DE_TIEMPO, lambda: not app._generating)
        bombear(app, 10, lambda: app._playing)
        assert app._audio_file != audio_normal, "el audio de locutor debería ser otro archivo"
        print("OK  modo locutor (tono grave, audio distinto, reproduce)")

        # 8c) volver a modo normal restaura tono y velocidad
        app._locutor_var.set(False)
        app._on_locutor_toggle()
        assert app._pitch_actual() == "+0Hz", "el tono no volvió a normal"
        assert app._rate_var.get() == 0, "la velocidad no se restauró"
        print("OK  desactivar modo locutor restaura los valores")

        # 9) guardar como MP4 usando el audio ya generado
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
