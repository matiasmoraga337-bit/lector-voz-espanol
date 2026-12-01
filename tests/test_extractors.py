"""Tests de extracción de texto (PDF, DOCX y TXT)."""

from pathlib import Path

import pymupdf
import pytest
from docx import Document

from src.extractors import ExtractionError, extract, extract_docx, extract_pdf, extract_txt

TEXTO = "El café de la mañana estaba frío. ¡Qué desastre!\n¿Traerás más pan?"


# ---- helpers para generar archivos de prueba ----


def crear_txt(tmp_path: Path, contenido: str, encoding: str = "utf-8") -> Path:
    archivo = tmp_path / "prueba.txt"
    archivo.write_text(contenido, encoding=encoding)
    return archivo


def crear_docx(tmp_path: Path, parrafos: list[str], tabla: list[list[str]] | None = None) -> Path:
    doc = Document()
    for parrafo in parrafos:
        doc.add_paragraph(parrafo)
    if tabla:
        t = doc.add_table(rows=len(tabla), cols=len(tabla[0]))
        for fila in tabla:
            for celda, valor in enumerate(fila):
                t.rows[tabla.index(fila)].cells[celda].text = valor
    archivo = tmp_path / "prueba.docx"
    doc.save(str(archivo))
    return archivo


def crear_pdf(tmp_path: Path, paginas: list[str]) -> Path:
    doc = pymupdf.open()
    for contenido in paginas:
        pagina = doc.new_page()
        pagina.insert_text((72, 96), contenido, fontsize=12)
    archivo = tmp_path / "prueba.pdf"
    doc.save(str(archivo))
    doc.close()
    return archivo


# ---- TXT ----


def test_txt_utf8_con_acentos(tmp_path):
    archivo = crear_txt(tmp_path, TEXTO)
    assert extract_txt(archivo) == TEXTO.strip()


def test_txt_cp1252_fallback(tmp_path):
    archivo = crear_txt(tmp_path, TEXTO, encoding="cp1252")
    assert "café de la mañana" in extract_txt(archivo)


def test_txt_vacio_lanza_error(tmp_path):
    archivo = crear_txt(tmp_path, "   ")
    with pytest.raises(ExtractionError, match="vacío"):
        extract_txt(archivo)


# ---- DOCX ----


def test_docx_extrae_parrafos(tmp_path):
    archivo = crear_docx(tmp_path, [TEXTO, "Segundo párrafo con ñandú."])
    texto = extract_docx(archivo)
    assert "café de la mañana" in texto
    assert "Segundo párrafo con ñandú." in texto


def test_docx_extrae_tablas(tmp_path):
    archivo = crear_docx(tmp_path, ["Lista:"], tabla=[["Día", "Tarea"], ["Lunes", "Leer PDF"]])
    texto = extract_docx(archivo)
    assert "Día | Tarea" in texto
    assert "Lunes | Leer PDF" in texto


def test_docx_vacio_lanza_error(tmp_path):
    archivo = crear_docx(tmp_path, [""])
    with pytest.raises(ExtractionError, match="no contiene texto"):
        extract_docx(archivo)


# ---- PDF ----


def test_pdf_extrae_texto_de_varias_paginas(tmp_path):
    archivo = crear_pdf(tmp_path, ["Página uno: ¡Hola mundo!", "", "Página tres: ¿Cómo estás?"])
    texto = extract_pdf(archivo)
    assert "¡Hola mundo!" in texto
    assert "¿Cómo estás?" in texto


def test_pdf_sin_texto_lanza_error(tmp_path):
    archivo = crear_pdf(tmp_path, ["", ""])
    with pytest.raises(ExtractionError, match="escaneado"):
        extract_pdf(archivo)


# ---- despachador extract() ----


def test_extract_detecta_formato_por_extension(tmp_path):
    txt = crear_txt(tmp_path, TEXTO)
    assert "café" in extract(txt)


def test_extract_rechaza_formato_no_soportado(tmp_path):
    archivo = tmp_path / "datos.xlsx"
    archivo.write_text("x")
    with pytest.raises(ExtractionError, match="no soportado"):
        extract(archivo)


def test_extract_rechaza_archivo_inexistente(tmp_path):
    with pytest.raises(ExtractionError, match="no existe"):
        extract(tmp_path / "fantasma.pdf")


def test_extract_ignora_mayusculas_en_extension(tmp_path):
    archivo = crear_txt(tmp_path, TEXTO)
    renombrado = archivo.with_name("PRUEBA.TXT")
    archivo.rename(renombrado)
    assert "café" in extract(renombrado)
