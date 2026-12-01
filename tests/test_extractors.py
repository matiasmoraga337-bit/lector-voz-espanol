"""Tests de extracción de texto (PDF, DOCX y TXT)."""

from pathlib import Path

import pymupdf
import pytest
from docx import Document

from src import extractors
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
        for fila, valores in enumerate(tabla):
            for celda, valor in enumerate(valores):
                t.rows[fila].cells[celda].text = valor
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


def test_pdf_reune_lineas_envueltas(tmp_path):
    """Un párrafo que envuelve en varias líneas debe salir continuo."""
    pagina = (
        "Este párrafo ocupa en el PDF varias\n"
        "líneas visuales y contiene una palabra corta-\n"
        "da por guion de fin de línea."
    )
    archivo = crear_pdf(tmp_path, [pagina])
    texto = extract_pdf(archivo)
    assert "\n" not in texto, "el párrafo envuelto salió cortado"
    assert "varias líneas visuales" in texto  # líneas unidas con espacio
    assert "cortada por guion" in texto  # palabra recomuesta


def test_pdf_conserva_guiones_legitimos(tmp_path):
    """Un guion seguido de cifra no se recomposta (p. ej. rangos de años)."""
    pagina = "Rango de años 2020-\n2021 en cifras."
    archivo = crear_pdf(tmp_path, [pagina])
    texto = extract_pdf(archivo)
    assert "2020- 2021" in texto


def test_pdf_separa_parrafos_reales(tmp_path):
    """Los párrafos de verdad siguen separados (pausa natural al leer)."""
    archivo = crear_pdf(tmp_path, ["Primer párrafo.", "Segundo párrafo."])
    texto = extract_pdf(archivo)
    assert "Primer párrafo.\n\nSegundo párrafo." in texto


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


# ---- límites de recurso (protección ante documentos gigantes o maliciosos) ----


def test_txt_con_byte_nulo_lanza_error(tmp_path):
    archivo = tmp_path / "binario.txt"
    archivo.write_bytes(b"hola\x00mundo")
    with pytest.raises(ExtractionError, match="binario"):
        extract(archivo)


def test_txt_utf16_con_bom(tmp_path):
    archivo = tmp_path / "utf16.txt"
    archivo.write_text("Día de ñandú.", encoding="utf-16")
    assert "ñandú" in extract(archivo)


def test_tamano_maximo_de_archivo(tmp_path, monkeypatch):
    monkeypatch.setattr(extractors, "MAX_FILE_BYTES", 10)
    archivo = crear_txt(tmp_path, "Este texto pesa mas de diez bytes en disco.")
    with pytest.raises(ExtractionError, match="límite"):
        extract(archivo)


def test_pdf_con_demasiadas_paginas(tmp_path, monkeypatch):
    monkeypatch.setattr(extractors, "MAX_PDF_PAGES", 1)
    archivo = crear_pdf(tmp_path, ["Página uno", "Página dos"])
    with pytest.raises(ExtractionError, match="páginas"):
        extract(archivo)


def test_pdf_con_demasiado_texto(tmp_path, monkeypatch):
    monkeypatch.setattr(extractors, "MAX_TEXT_CHARS", 10)
    archivo = crear_pdf(tmp_path, ["Texto de mas de diez caracteres."])
    with pytest.raises(ExtractionError, match="caracteres"):
        extract(archivo)


def test_docx_con_demasiado_texto(tmp_path, monkeypatch):
    monkeypatch.setattr(extractors, "MAX_TEXT_CHARS", 10)
    archivo = crear_docx(tmp_path, [TEXTO])
    with pytest.raises(ExtractionError, match="caracteres"):
        extract(archivo)


def test_docx_zip_bomb_guard(tmp_path, monkeypatch):
    archivo = crear_docx(tmp_path, ["Contenido normal."])
    monkeypatch.setattr(extractors, "MAX_DOCX_UNCOMPRESSED_BYTES", 10)
    with pytest.raises(ExtractionError, match="descomprimido"):
        extract(archivo)


def test_docx_invalido_lanza_error_claro(tmp_path):
    archivo = tmp_path / "falso.docx"
    archivo.write_bytes(b"esto no es un zip")
    with pytest.raises(ExtractionError, match="no es un archivo .docx válido"):
        extract(archivo)
