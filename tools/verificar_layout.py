"""Verificación de layout: mide posiciones reales de los widgets y detecta solapes.

Ejecutar: .venv\\Scripts\\python.exe tools\\verificar_layout.py

Comprueba objetivamente (sin depender de capturas visuales):
1. Ningún par de botones se solapa en pantalla.
2. Todos los botones quedan dentro de la ventana.
3. El panel de texto conserva una altura mínima razonable.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import customtkinter as ctk  # noqa: E402

from src.app import LectorApp  # noqa: E402


def rects_de_botones(raiz) -> dict[str, tuple[int, int, int, int]]:
    """Recorre el árbol y devuelve {nombre del control: (x, y, ancho, alto)}.

    Incluye todos los controles interactivos: botones, interruptores,
    menús desplegables, sliders y el panel de texto.
    """
    encontrados: dict[str, tuple[int, int, int, int]] = {}

    def nombre_de(widget) -> str:
        if isinstance(widget, (ctk.CTkButton, ctk.CTkSwitch)):
            return str(widget.cget("text"))
        if isinstance(widget, ctk.CTkOptionMenu):
            return f"menú: {widget.cget('variable').get()}"
        if isinstance(widget, ctk.CTkSlider):
            return f"slider({widget.cget('from_')}..{widget.cget('to')})"
        if isinstance(widget, ctk.CTkTextbox):
            return "panel de texto"
        return None

    def recorrer(widget) -> None:
        for hijo in widget.winfo_children():
            nombre = nombre_de(hijo)
            if nombre is not None:
                encontrados[nombre] = (
                    hijo.winfo_rootx(),
                    hijo.winfo_rooty(),
                    hijo.winfo_width(),
                    hijo.winfo_height(),
                )
            recorrer(hijo)

    recorrer(raiz)
    return encontrados


Rect = tuple[int, int, int, int]


def se_solapan(a: Rect, b: Rect, tolerancia: int = 2) -> bool:
    ax, ay, aa, ah = a
    bx, by, ba, bh = b
    return (
        ax < bx + ba - tolerancia
        and bx < ax + aa - tolerancia
        and ay < by + bh - tolerancia
        and by < ay + ah - tolerancia
    )


def main() -> int:
    app = LectorApp()
    try:
        app.update()
        time.sleep(1.0)  # dejar que la geometría y las voces se asienten
        app.update()

        try:
            escala = ctk.ScalingTracker.get_window_scaling(app)
        except AttributeError:
            escala = 1.0
        ventana = (app.winfo_rootx(), app.winfo_rooty(), app.winfo_width(), app.winfo_height())
        print(f"Escala de ventana (DPI): {escala}")
        print(f"Ventana: {ventana[2]}x{ventana[3]} px")
        print(f"Alto del panel de texto: {app._textbox.winfo_height()} px")
        print("Botones:")
        botones = rects_de_botones(app)
        fallos = 0
        for texto, rect in botones.items():
            dentro = (
                rect[0] >= ventana[0]
                and rect[1] >= ventana[1]
                and rect[0] + rect[2] <= ventana[0] + ventana[2] + 2
                and rect[1] + rect[3] <= ventana[1] + ventana[3] + 2
            )
            marca = "OK " if dentro else "FUERA"
            print(f"  [{marca}] {texto!r}: x={rect[0]} y={rect[1]} ancho={rect[2]} alto={rect[3]}")
            if not dentro:
                fallos += 1

        textos = list(botones)
        for i in range(len(textos)):
            for j in range(i + 1, len(textos)):
                if se_solapan(botones[textos[i]], botones[textos[j]]):
                    print(f"SOLAPE: {textos[i]!r} se cruza con {textos[j]!r}")
                    fallos += 1

        if app._textbox.winfo_height() < 150:
            print("ALTO: el panel de texto quedó demasiado pequeño (<150 px)")
            fallos += 1

        if fallos:
            print(f"LAYOUT FALLA: {fallos} problema(s)")
            return 1
        print("LAYOUT OK: sin solapes, todo dentro de la ventana")
        return 0
    finally:
        app._on_close()


if __name__ == "__main__":
    raise SystemExit(main())
