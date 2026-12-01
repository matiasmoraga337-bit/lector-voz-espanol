"""Tests del módulo TTS: fragmentación, voces y velocidad."""

import re
import threading

import pytest

from src import tts

# ---- fragmentación ----


def test_texto_corto_queda_en_un_fragmento():
    assert tts.split_text("Hola mundo.") == ["Hola mundo."]


def test_fragmentos_respetan_el_limite():
    parrafos = "\n\n".join(f"Párrafo {i} con varias frases. Segunda frase {i}." for i in range(200))
    for chunk in tts.split_text(parrafos, limit=100):
        assert len(chunk) <= 100


def test_no_se_pierde_contenido():
    texto = "Primera línea.\n\nSegundo párrafo con ñandú y ¿interrogación? Tercera frase."
    chunks = tts.split_text(texto, limit=30)
    normalizado = re.sub(r"\s+", "", texto)
    reconstruido = re.sub(r"\s+", "", " ".join(chunks))
    assert normalizado == reconstruido


def test_parrafo_largo_se_divide_por_frases():
    parrafo = " ".join(f"Frase número {i}." for i in range(50))
    chunks = tts.split_text(parrafo, limit=80)
    assert len(chunks) > 1
    assert all(c.endswith(".") for c in chunks)


def test_frase_mas_larga_que_el_limite_se_corta():
    sin_puntos = "a" * 250
    chunks = tts.split_text(sin_puntos, limit=100)
    assert chunks == ["a" * 100, "a" * 100, "a" * 50]


def test_limite_invalido_lanza_error():
    with pytest.raises(ValueError, match="positivo"):
        tts.split_text("texto", limit=0)


def test_texto_vacio_no_produce_fragmentos():
    assert tts.split_text("   \n\n  ") == []


# ---- velocidad ----


def test_format_rate_cero():
    assert tts.format_rate(0) == "+0%"


def test_format_rate_negativo_y_positivo():
    assert tts.format_rate(-25) == "-25%"
    assert tts.format_rate(50) == "+50%"


def test_format_rate_fuera_de_rango_lanza_error():
    with pytest.raises(ValueError, match="velocidad"):
        tts.format_rate(101)


# ---- voces ----


def test_fallback_tiene_voces_masculinas_y_femeninas():
    voces = tts.fallback_voices()
    assert any(v.gender == "Mujer" for v in voces)
    assert any(v.gender == "Hombre" for v in voces)


def test_fallback_tiene_ids_validos_de_edge_tts():
    for voz in tts.fallback_voices():
        assert voz.voice_id.startswith("es-")
        assert voz.voice_id.endswith("Neural")
        assert voz.locale in tts.COUNTRY_NAMES


def test_etiqueta_de_voz_es_legible():
    voces = {v.voice_id: v for v in tts.fallback_voices()}
    elvira = voces["es-ES-ElviraNeural"]
    assert elvira.label == "España · Elvira (Mujer)"


def test_list_voices_sin_internet_devuelve_fallback(monkeypatch):
    async def sin_red():
        raise OSError("sin conexión")

    monkeypatch.setattr(tts, "_fetch_spanish_voices", sin_red)
    assert tts.list_voices() == tts.fallback_voices()


# ---- tono (modo locutor) ----


def test_format_pitch():
    assert tts.format_pitch(0) == "+0Hz"
    assert tts.format_pitch(-15) == "-15Hz"
    assert tts.format_pitch(15) == "+15Hz"


def test_format_pitch_fuera_de_rango_lanza_error():
    with pytest.raises(ValueError, match="tono"):
        tts.format_pitch(51)


def test_ordenar_por_locucion_las_prioriza():
    voces = tts.fallback_voices()
    desordenadas = list(reversed(voces))
    ordenadas = tts.ordenar_por_locucion(desordenadas)
    assert [v.voice_id for v in ordenadas[:6]] == list(tts.VOCES_LOCUCION)
    # el resto conserva su orden relativo (en 'desordenadas' va primero)
    ajenas = [v for v in desordenadas if v.voice_id not in tts.VOCES_LOCUCION]
    assert ordenadas[6:] == ajenas


def test_ordenar_por_locucion_sin_conocidas_no_cambia_nada():
    voces = tts.fallback_voices()
    ajenas = [v for v in voces if v.voice_id not in tts.VOCES_LOCUCION]
    assert tts.ordenar_por_locucion(ajenas) == ajenas


# ---- validaciones de entrada ----


def test_sintetizar_texto_vacio_lanza_error(tmp_path):
    with pytest.raises(ValueError, match="No hay texto"):
        tts.synthesize_to_mp3("   ", "es-ES-ElviraNeural", tmp_path / "out.mp3")


def test_sintetizar_sin_voz_lanza_error(tmp_path):
    with pytest.raises(ValueError, match="voz"):
        tts.synthesize_to_mp3("Hola", "", tmp_path / "out.mp3")


def test_cancelacion_previa_no_toca_red_ni_archivo(tmp_path):
    salida = tmp_path / "out.mp3"
    evento = threading.Event()
    evento.set()
    with pytest.raises(tts.SynthesisCancelled):
        tts.synthesize_to_mp3(
            "Texto de prueba.", "es-ES-ElviraNeural", salida, cancel_event=evento
        )
    assert not salida.exists()


def test_fallo_a_media_sintesis_elimina_archivo_parcial(tmp_path, monkeypatch):
    """Si la red falla a mitad de la síntesis, no queda un MP3 a medias."""

    class ComunicadoFalso:
        def __init__(self, texto: str, voz: str, rate: str = "+0%", pitch: str = "+0Hz") -> None:
            self.texto = texto

        async def stream(self):
            yield {"type": "audio", "data": b"\xff\xfb\x90" + b"x" * 200}
            raise OSError("sin red a mitad de la sintesis")

    monkeypatch.setattr(tts.edge_tts, "Communicate", ComunicadoFalso)
    salida = tmp_path / "parcial.mp3"
    with pytest.raises(OSError, match="mitad"):
        tts.synthesize_to_mp3("Frase de prueba.", "es-ES-ElviraNeural", salida)
    assert not salida.exists()
