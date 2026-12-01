"""Tests de integración: requieren internet y el servicio de edge-tts.

Ejecutar explícitamente:
    .venv\\Scripts\\python.exe -m pytest -m integration
"""

import pytest

from src import tts

pytestmark = pytest.mark.integration


def test_list_voices_trae_voces_espanolas_reales():
    voces = tts.list_voices()
    ids = {v.voice_id: v for v in voces}
    assert "es-ES-ElviraNeural" in ids
    assert ids["es-ES-ElviraNeural"].label == "España · Elvira (Mujer)"
    assert any(v.gender == "Hombre" for v in voces)
    assert len(voces) >= 20  # hay decenas de voces es-* en el servicio


def test_sintetizar_audio_real(tmp_path):
    salida = tmp_path / "audio.mp3"
    progreso = []
    tts.synthesize_to_mp3(
        "Hola, esta es una prueba de lectura en voz alta con acentos: día, niño, corazón.",
        "es-ES-ElviraNeural",
        salida,
        rate="+0%",
        progress=lambda actual, total: progreso.append((actual, total)),
    )
    assert salida.stat().st_size > 5000  # un MP3 hablado real pesa varios KB
    assert progreso and progreso[-1][0] == progreso[-1][1]


def test_velocidad_lenta_produce_audio(tmp_path):
    salida = tmp_path / "audio_lenta.mp3"
    tts.synthesize_to_mp3("Frase de prueba.", "es-MX-JorgeNeural", salida, rate="-25%")
    assert salida.stat().st_size > 2000


def test_sintetizar_con_tono_grave(tmp_path):
    """El modo locutor usa tono grave: el servicio debe aceptar pitch."""
    salida = tmp_path / "audio_locutor.mp3"
    tts.synthesize_to_mp3(
        "Prueba de voz de locutor con tono grave.",
        "es-ES-AlvaroNeural",
        salida,
        rate="-10%",
        pitch="-15Hz",
    )
    assert salida.stat().st_size > 5000
