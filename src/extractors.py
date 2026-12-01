"""Extracción de texto desde archivos PDF, DOCX y TXT."""

from pathlib import Path

import pymupdf
from docx import Document as DocxDocument

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt"}


class ExtractionError(Exception):
    """No se pudo extraer texto del archivo."""


def extract_pdf(path: Path) -> str:
    """Extrae el texto de todas las páginas de un PDF."""
    try:
        doc = pymupdf.open(path)
    except Exception as exc:
        raise ExtractionError(f"No se pudo abrir el PDF: {exc}") from exc

    pages = []
    with doc:
        for page in doc:
            pages.append(page.get_text().strip())

    text = "\n\n".join(part for part in pages if part).strip()
    if not text:
        raise ExtractionError(
            "El PDF no contiene texto extraíble (probablemente sea un documento escaneado)."
        )
    return text


def extract_docx(path: Path) -> str:
    """Extrae párrafos y tablas de un documento de Word (.docx)."""
    try:
        doc = DocxDocument(str(path))
    except Exception as exc:
        raise ExtractionError(f"No se pudo abrir el documento de Word: {exc}") from exc

    parts = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
    for table in doc.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if cells:
                parts.append(" | ".join(cells))

    text = "\n".join(parts).strip()
    if not text:
        raise ExtractionError("El documento de Word no contiene texto.")
    return text


def extract_txt(path: Path) -> str:
    """Lee un archivo de texto probando codificaciones habituales."""
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            text = path.read_text(encoding=encoding)
        except (UnicodeDecodeError, LookupError):
            continue
        text = text.strip()
        if text:
            return text
        raise ExtractionError("El archivo de texto está vacío.")
    raise ExtractionError("No se pudo leer el archivo de texto (codificación no soportada).")


def extract(path: str | Path) -> str:
    """Detecta el formato por extensión y devuelve el texto del archivo."""
    file_path = Path(path)
    if not file_path.is_file():
        raise ExtractionError(f"El archivo no existe: {file_path}")

    suffix = file_path.suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        raise ExtractionError(
            f"Formato no soportado '{suffix}'. Formatos admitidos: PDF, DOCX y TXT."
        )
    if suffix == ".pdf":
        return extract_pdf(file_path)
    if suffix == ".docx":
        return extract_docx(file_path)
    return extract_txt(file_path)
