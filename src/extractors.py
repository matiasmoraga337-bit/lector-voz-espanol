"""Extracción de texto desde archivos PDF, DOCX y TXT.

Incluye límites de recurso (tamaño, páginas, caracteres) para que un
documento malicioso o gigante no bloquee la aplicación (CWE-400).
"""

import zipfile
from pathlib import Path

import pymupdf
from docx import Document as DocxDocument

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt"}

# Límites de recurso: proteger la app ante documentos gigantes o maliciosos.
MAX_FILE_BYTES = 100 * 1024 * 1024  # 100 MB en disco
MAX_PDF_PAGES = 500
MAX_TEXT_CHARS = 500_000
MAX_DOCX_UNCOMPRESSED_BYTES = 200 * 1024 * 1024  # guarda anti zip-bomb


class ExtractionError(Exception):
    """No se pudo extraer texto del archivo."""


def _unir_lineas_envueltas(texto_bloque: str) -> str:
    """Reúne en un párrafo continuo las líneas cortadas por el ancho de página.

    Los PDFs guardan el salto visual de cada línea; leído en voz alta suena
    entrecortado. Se unen las líneas con espacios y se recompone la palabra
    cortada por guion de fin de línea ("desarro-\\nllo" → "desarrollo"),
    siempre que la línea siguiente empiece en minúscula (un guion seguido de
    mayúscula o cifra se considera legítimo y se conserva).
    """
    lineas = [linea.strip() for linea in texto_bloque.splitlines() if linea.strip()]
    if not lineas:
        return ""
    acumulado = lineas[0]
    for linea in lineas[1:]:
        if acumulado.endswith("-") and linea[:1].islower():
            acumulado = acumulado[:-1] + linea  # palabra cortada por guion
        else:
            acumulado = f"{acumulado} {linea}"
    return acumulado


def extract_pdf(path: Path) -> str:
    """Extrae el texto del PDF por párrafos reales (bloques de la página).

    Cada bloque es un párrafo tal como lo diseñó el autor; sus líneas internas
    se reúnen para que la lectura en voz alta fluya sin cortes artificiales.
    """
    try:
        doc = pymupdf.open(path)
    except Exception as exc:
        raise ExtractionError(f"No se pudo abrir el PDF: {exc}") from exc

    partes: list[str] = []
    total = 0
    with doc:
        if doc.page_count > MAX_PDF_PAGES:
            raise ExtractionError(
                f"El PDF tiene {doc.page_count} páginas y el límite es {MAX_PDF_PAGES}."
            )
        try:
            for page in doc:
                for bloque in page.get_text("blocks", sort=True):
                    if bloque[6] != 0:  # 0 = texto; ignora bloques de imagen
                        continue
                    texto_bloque = _unir_lineas_envueltas(bloque[4])
                    if not texto_bloque:
                        continue
                    total += len(texto_bloque)
                    if total > MAX_TEXT_CHARS:
                        raise ExtractionError(
                            "El texto del PDF supera el límite de "
                            f"{MAX_TEXT_CHARS} caracteres. Divide el documento en partes."
                        )
                    partes.append(texto_bloque)
        except ExtractionError:
            raise
        except Exception as exc:
            raise ExtractionError(f"No se pudo leer el contenido del PDF: {exc}") from exc

    texto = "\n\n".join(partes).strip()
    if not texto:
        raise ExtractionError(
            "El PDF no contiene texto extraíble (probablemente sea un documento escaneado)."
        )
    return texto


def extract_docx(path: Path) -> str:
    """Extrae párrafos y tablas de un documento de Word (.docx)."""
    # comprobación previa del tamaño descomprimido (guarda anti zip-bomb)
    try:
        with zipfile.ZipFile(path) as comprimido:
            descomprimido = sum(info.file_size for info in comprimido.infolist())
    except zipfile.BadZipFile as exc:
        raise ExtractionError(
            "El documento de Word no es un archivo .docx válido (estructura ZIP corrupta)."
        ) from exc
    if descomprimido > MAX_DOCX_UNCOMPRESSED_BYTES:
        raise ExtractionError(
            "El documento de Word contiene demasiado contenido descomprimido "
            "(¿archivo corrupto o malintencionado?)."
        )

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

    texto = "\n".join(parts).strip()
    if not texto:
        raise ExtractionError("El documento de Word no contiene texto.")
    if len(texto) > MAX_TEXT_CHARS:
        raise ExtractionError(
            "El texto del documento supera el límite de "
            f"{MAX_TEXT_CHARS} caracteres. Divide el documento en partes."
        )
    return texto


def extract_txt(path: Path) -> str:
    """Lee un archivo de texto probando codificaciones habituales.

    Rechaza bytes nulos: un binario renombrado a .txt no se acepta como texto.
    UTF-16 solo se acepta con BOM; sin BOM, cp1252 es el último recurso válido,
    así que una codificación desconocida da el error pensado en vez de basura.
    """
    encodings = ["utf-8-sig", "utf-8", "cp1252"]
    try:
        with path.open("rb") as binario:
            bom = binario.read(2)
        if bom in (b"\xff\xfe", b"\xfe\xff"):
            encodings.insert(0, "utf-16")
    except OSError:
        pass  # se reporta abajo al intentar leer

    for encoding in encodings:
        try:
            text = path.read_text(encoding=encoding)
        except (OSError, UnicodeDecodeError, LookupError):
            continue
        if "\x00" in text:
            raise ExtractionError(
                "El archivo contiene bytes nulos: parece un archivo binario, no texto."
            )
        text = text.strip()
        if text:
            if len(text) > MAX_TEXT_CHARS:
                raise ExtractionError(
                    f"El texto supera el límite de {MAX_TEXT_CHARS} caracteres. "
                    "Divide el archivo en partes."
                )
            return text
        raise ExtractionError("El archivo de texto está vacío.")
    raise ExtractionError("No se pudo leer el archivo de texto (codificación no soportada).")


def extract(path: str | Path) -> str:
    """Detecta el formato por extensión y devuelve el texto del archivo."""
    file_path = Path(path)
    if not file_path.is_file():
        raise ExtractionError(f"El archivo no existe: {file_path}")

    try:
        tamano = file_path.stat().st_size
    except OSError as exc:
        raise ExtractionError(f"No se pudo acceder al archivo: {exc}") from exc
    if tamano > MAX_FILE_BYTES:
        raise ExtractionError(
            f"El archivo pesa {tamano / (1024 * 1024):.0f} MB y el límite es "
            f"{MAX_FILE_BYTES // (1024 * 1024)} MB."
        )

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
