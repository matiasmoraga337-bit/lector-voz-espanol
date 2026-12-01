"""Síntesis de voz con edge-tts (voces neuronales de Microsoft, servicio gratuito).

Requiere internet: el texto se envía al servicio público de Microsoft Edge TTS.
Si no hay conexión, la lista de voces cae a un catálogo estático.
"""

from __future__ import annotations

import asyncio
import re
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import edge_tts

# Voces recomendadas para locución (descritas por Microsoft como orientadas a
# narración/noticias); van primero en el selector.
VOCES_LOCUCION = (
    "es-ES-ElviraNeural",
    "es-ES-AlvaroNeural",
    "es-MX-DaliaNeural",
    "es-MX-JorgeNeural",
    "es-AR-ElenaNeural",
    "es-AR-TomasNeural",
)

MAX_CHUNK_CHARS = 1500

COUNTRY_NAMES = {
    "es-AR": "Argentina",
    "es-BO": "Bolivia",
    "es-CL": "Chile",
    "es-CO": "Colombia",
    "es-CR": "Costa Rica",
    "es-CU": "Cuba",
    "es-DO": "Rep. Dominicana",
    "es-EC": "Ecuador",
    "es-ES": "España",
    "es-GT": "Guatemala",
    "es-HN": "Honduras",
    "es-MX": "México",
    "es-NI": "Nicaragua",
    "es-PA": "Panamá",
    "es-PE": "Perú",
    "es-PR": "Puerto Rico",
    "es-PY": "Paraguay",
    "es-SV": "El Salvador",
    "es-US": "EE. UU.",
    "es-UY": "Uruguay",
    "es-VE": "Venezuela",
}

# Nombres que edge-tts devuelve sin tildes; se restauran para mostrar en la UI.
_ACCENT_FIXUPS = {
    "Alvaro": "Álvaro",
    "Andres": "Andrés",
    "Dario": "Darío",
    "Elias": "Elías",
    "Lia": "Lía",
    "Maria": "María",
    "Nicolas": "Nicolás",
    "Rocio": "Rocío",
    "Salome": "Salomé",
    "Saul": "Saúl",
    "Sebastian": "Sebastián",
    "Sofia": "Sofía",
    "Tomas": "Tomás",
    "Tristan": "Tristán",
    "Victor": "Víctor",
}

# Catálogo estático (subconjunto estable de voces) por si no hay conexión.
_FALLBACK_RAW = [
    ("es-ES", "ElviraNeural", "Elvira", "Female"),
    ("es-ES", "AlvaroNeural", "Álvaro", "Male"),
    ("es-MX", "DaliaNeural", "Dalia", "Female"),
    ("es-MX", "JorgeNeural", "Jorge", "Male"),
    ("es-AR", "ElenaNeural", "Elena", "Female"),
    ("es-AR", "TomasNeural", "Tomás", "Male"),
    ("es-CO", "SalomeNeural", "Salomé", "Female"),
    ("es-CO", "GonzaloNeural", "Gonzalo", "Male"),
    ("es-CL", "CatalinaNeural", "Catalina", "Female"),
    ("es-CL", "LorenzoNeural", "Lorenzo", "Male"),
    ("es-PE", "CamilaNeural", "Camila", "Female"),
    ("es-PE", "AlexNeural", "Alex", "Male"),
    ("es-US", "PalomaNeural", "Paloma", "Female"),
    ("es-US", "AlonsoNeural", "Alonso", "Male"),
]

_SENTENCE_SPLIT = re.compile(r"(?<=[.!?…])\s+")


class SynthesisCancelled(Exception):
    """La síntesis fue cancelada por el usuario."""


@dataclass(frozen=True)
class Voice:
    """Una voz de edge-tts lista para mostrar en la UI."""

    voice_id: str  # "es-ES-ElviraNeural": identificador para edge-tts
    display_name: str  # "Elvira"
    gender: str  # "Mujer" o "Hombre"
    locale: str  # "es-ES"
    country: str  # "España"

    @property
    def label(self) -> str:
        """Etiqueta para el selector de la GUI, p. ej. 'España · Elvira (Mujer)'."""
        return f"{self.country} · {self.display_name} ({self.gender})"


def fallback_voices() -> list[Voice]:
    """Catálogo estático de voces en español (mínimo garantizado sin internet)."""
    return [
        Voice(f"{locale}-{short}", name, "Mujer" if gender == "Female" else "Hombre",
              locale, COUNTRY_NAMES.get(locale, locale))
        for locale, short, name, gender in _FALLBACK_RAW
    ]


async def _fetch_spanish_voices() -> list[Voice]:
    """Obtiene de edge-tts todas las voces con locale es-*."""
    raw = await edge_tts.list_voices()
    spanish = sorted(
        (v for v in raw if v["Locale"].startswith("es-")),
        key=lambda v: (v["Locale"], v["ShortName"]),
    )
    voices = []
    for v in spanish:
        locale: str = v["Locale"]
        voice_id: str = v["ShortName"]
        base = voice_id.removeprefix(f"{locale}-").removesuffix("Neural")
        gender = {"Female": "Mujer", "Male": "Hombre"}.get(v["Gender"], v["Gender"])
        voices.append(
            Voice(voice_id, _ACCENT_FIXUPS.get(base, base), gender, locale,
                  COUNTRY_NAMES.get(locale, locale))
        )
    return voices


def list_voices() -> list[Voice]:
    """Voces de español disponibles, con las de locución primero.

    Si falla la conexión devuelve el catálogo estático (mismo criterio de orden).
    """
    try:
        voces = asyncio.run(_fetch_spanish_voices())
    except Exception:
        voces = fallback_voices()
    return ordenar_por_locucion(voces)


def format_rate(pct: int) -> str:
    """Convierte un porcentaje entero (-100..100) al formato de edge-tts: '+10%'."""
    if not -100 <= pct <= 100:
        raise ValueError("La velocidad debe estar entre -100 y 100.")
    return f"{pct:+d}%"


def format_pitch(hz: int) -> str:
    """Convierte hercios enteros (-50..50) al formato de edge-tts: '-15Hz'."""
    if not -50 <= hz <= 50:
        raise ValueError("El tono debe estar entre -50 y 50 Hz.")
    return f"{hz:+d}Hz"


def ordenar_por_locucion(voces: list[Voice]) -> list[Voice]:
    """Pone primero las voces recomendadas para locución; el resto conserva su orden."""
    prioritarias = [v for v in voces if v.voice_id in VOCES_LOCUCION]
    resto = [v for v in voces if v.voice_id not in VOCES_LOCUCION]
    prioritarias.sort(key=lambda v: VOCES_LOCUCION.index(v.voice_id))
    return prioritarias + resto


def _split_long_paragraph(paragraph: str, limit: int) -> list[str]:
    """Divide un párrafo largo por frases; si una frase excede el límite, la corta."""
    if len(paragraph) <= limit:
        return [paragraph]

    pieces: list[str] = []
    for sentence in (s for s in _SENTENCE_SPLIT.split(paragraph) if s.strip()):
        if len(sentence) <= limit:
            pieces.append(sentence)
        else:
            pieces.extend(sentence[i : i + limit] for i in range(0, len(sentence), limit))
    return pieces or [paragraph]


def split_text(text: str, limit: int = MAX_CHUNK_CHARS) -> list[str]:
    """Fragmenta el texto en pedazos <= limit conservando párrafos y frases.

    edge-tts acepta textos largos, pero fragmentar permite reportar progreso,
    cancelar entre pedazos y evitar tiempos de espera excesivos.
    """
    if limit <= 0:
        raise ValueError("El límite de fragmento debe ser positivo.")

    pieces: list[str] = []
    for paragraph in re.split(r"\n\s*\n", text):
        stripped = paragraph.strip()
        if stripped:
            pieces.extend(_split_long_paragraph(stripped, limit))

    chunks: list[str] = []
    current = ""
    for piece in pieces:
        if current and len(current) + 1 + len(piece) > limit:
            chunks.append(current)
            current = piece
        else:
            current = f"{current} {piece}".strip()
    if current:
        chunks.append(current)
    return [c for c in chunks if c.strip()]


ProgressCallback = Callable[[int, int], None]


async def _synthesize_chunks(
    chunks: list[str],
    voice_id: str,
    rate: str,
    pitch: str,
    out_path: Path,
    progress: ProgressCallback | None,
    cancel_event: threading.Event | None,
) -> None:
    """Sintetiza cada fragmento y concatena el audio MP3 en un único archivo."""
    with out_path.open("wb") as out:
        for index, chunk in enumerate(chunks, start=1):
            if cancel_event is not None and cancel_event.is_set():
                raise SynthesisCancelled
            communicate = edge_tts.Communicate(chunk, voice_id, rate=rate, pitch=pitch)
            async for message in communicate.stream():
                if cancel_event is not None and cancel_event.is_set():
                    raise SynthesisCancelled
                if message["type"] == "audio":
                    out.write(message["data"])
            if progress is not None:
                progress(index, len(chunks))


def synthesize_to_mp3(
    text: str,
    voice_id: str,
    out_path: str | Path,
    rate: str = "+0%",
    pitch: str = "+0Hz",
    progress: ProgressCallback | None = None,
    cancel_event: threading.Event | None = None,
) -> Path:
    """Sintetiza `text` con la voz `voice_id` y guarda el audio en `out_path` (.mp3).

    `rate` (p. ej. '-10%') y `pitch` (p. ej. '-15Hz') usan el formato de edge-tts.
    `progress(actual, total)` se invoca tras cada fragmento; se ejecuta en el hilo
    llamador. `cancel_event` detiene la síntesis (raise SynthesisCancelled).
    """
    text = (text or "").strip()
    if not text:
        raise ValueError("No hay texto para sintetizar.")
    if not voice_id:
        raise ValueError("No se seleccionó ninguna voz.")

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    chunks = split_text(text)

    try:
        asyncio.run(
            _synthesize_chunks(chunks, voice_id, rate, pitch, out_path, progress, cancel_event)
        )
    except Exception:
        out_path.unlink(missing_ok=True)  # eliminar audio parcial
        raise

    if not out_path.is_file() or out_path.stat().st_size == 0:
        raise RuntimeError("La síntesis no produjo audio.")
    return out_path
