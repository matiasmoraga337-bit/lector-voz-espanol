"""Genera los archivos de muestra (TXT, DOCX y PDF) usados para probar la app.

Ejecutar desde la raíz del proyecto:
    .venv\\Scripts\\python.exe tools\\crear_muestras.py
"""

from pathlib import Path

import pymupdf
from docx import Document

CARPETA = Path(__file__).parent.parent / "muestras"

TXT = (
    "El emprendedor sabía que el café de la mañana era la mejor hora para leer.\n\n"
    "Abrió su documento con ilusión: ¡hoy terminaría de revisar el plan de negocio!\n\n"
    "¿Traerás más ideas mañana? Sí, y también más pan para acompañarlas."
)

DOCX_PARRAFOS = [
    "Plan de negocio: Lector de Voz Español",
    "Este documento de ejemplo sirve para probar la lectura en voz alta de la aplicación.",
    "Contiene acentos (á, é, í, ó, ú), eñes (ñoño, ñandú) y signos ¿de interrogación!",
]
DOCX_TABLA = [["Tarea", "Estado"], ["Escribir el guion", "Completado"]]

PDF_TITULO = "Lector de Voz Español"
PDF_PARRAFO_ENVUELTO = [
    "Este párrafo es lo bastante largo para que un PDF real lo envuelva en",
    "varias líneas visuales. La extracción debe reunirlo en una sola frase",
    "fluida, recomponiendo incluso una palabra cortada como desarro-",
    "llo para que la voz no suene entrecortada.",
]
PDF_PARRAFO_CORTO = "Segundo párrafo: mañana, niño, corazón, ¿estás listo?"


def main() -> None:
    CARPETA.mkdir(exist_ok=True)

    (CARPETA / "ejemplo.txt").write_text(TXT, encoding="utf-8")

    doc = Document()
    for parrafo in DOCX_PARRAFOS:
        doc.add_paragraph(parrafo)
    tabla = doc.add_table(rows=len(DOCX_TABLA), cols=len(DOCX_TABLA[0]))
    for fila, valores in enumerate(DOCX_TABLA):
        for columna, valor in enumerate(valores):
            tabla.rows[fila].cells[columna].text = valor
    doc.save(str(CARPETA / "ejemplo.docx"))

    pdf = pymupdf.open()
    pagina = pdf.new_page()
    pagina.insert_text((72, 90), PDF_TITULO, fontsize=18)
    for i, linea in enumerate(PDF_PARRAFO_ENVUELTO):
        pagina.insert_text((72, 130 + i * 15), linea, fontsize=11)
    pagina.insert_text(
        (72, 130 + len(PDF_PARRAFO_ENVUELTO) * 15 + 12), PDF_PARRAFO_CORTO, fontsize=11
    )
    pdf.save(str(CARPETA / "ejemplo.pdf"))
    pdf.close()

    print(f"Muestras regeneradas en {CARPETA}")


if __name__ == "__main__":
    main()
