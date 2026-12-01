"""Tests de exportación de audio (MP3/MP4) y utilidades de ffmpeg."""

import shutil
import subprocess
from pathlib import Path

import pytest

from src import audio

pytest.importorskip("pygame")


def crear_mp3_de_prueba(tmp_path: Path) -> Path:
    """Genera un MP3 válido (tono de 0.3 s) con el ffmpeg del sistema."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        pytest.skip("ffmpeg no está disponible en el sistema")
    salida = tmp_path / "tono.mp3"
    subprocess.run(
        [ffmpeg, "-y", "-loglevel", "error", "-f", "lavfi",
         "-i", "sine=frequency=440:duration=0.3", "-b:a", "64k", str(salida)],
        check=True, capture_output=True, timeout=60,
    )
    return salida


# ---- ffmpeg ----


def test_find_ffmpeg_encuentra_el_del_sistema():
    if shutil.which("ffmpeg") is None:
        pytest.skip("ffmpeg no está disponible en el sistema")
    assert "ffmpeg" in audio.find_ffmpeg().lower()


def test_find_ffmpeg_sin_ffmpeg_lanza_error(monkeypatch):
    monkeypatch.setattr(audio.shutil, "which", lambda _: None)
    with pytest.raises(audio.AudioExportError, match="No se encontró ffmpeg"):
        audio.find_ffmpeg()


# ---- export MP3 ----


def test_export_mp3_copia_el_archivo(tmp_path):
    origen = tmp_path / "audio.mp3"
    origen.write_bytes(b"\xff\xfb\x90\x00" + b"0" * 100)
    destino = tmp_path / "carpeta" / "audio_final.mp3"
    audio.export_mp3(origen, destino)
    assert destino.read_bytes() == origen.read_bytes()


def test_export_mp3_sin_origen_lanza_error(tmp_path):
    with pytest.raises(audio.AudioExportError, match="No existe el audio de origen"):
        audio.export_mp3(tmp_path / "fantasma.mp3", tmp_path / "destino.mp3")


# ---- export MP4 ----


def test_export_mp4_produce_contenedor_valido(tmp_path):
    mp3 = crear_mp3_de_prueba(tmp_path)
    destino = tmp_path / "salida" / "audio.mp4"
    audio.export_mp4(mp3, destino)
    assert destino.is_file() and destino.stat().st_size > 0
    # un MP4 real lleva la firma 'ftyp' al inicio del contenedor
    assert b"ftyp" in destino.read_bytes()[:64]


def test_export_mp4_sin_origen_lanza_error(tmp_path):
    with pytest.raises(audio.AudioExportError, match="No existe el audio de origen"):
        audio.export_mp4(tmp_path / "fantasma.mp3", tmp_path / "destino.mp4")


def test_export_mp4_sin_ffmpeg_lanza_error_clara(tmp_path, monkeypatch):
    mp3 = crear_mp3_de_prueba(tmp_path)
    monkeypatch.setattr(audio.shutil, "which", lambda _: None)
    with pytest.raises(audio.AudioExportError, match="No se encontró ffmpeg"):
        audio.export_mp4(mp3, tmp_path / "destino.mp4")


# ---- duración y formato de tiempo ----


def test_formatear_tiempo():
    assert audio.formatear_tiempo(0) == "0:00"
    assert audio.formatear_tiempo(65) == "1:05"
    assert audio.formatear_tiempo(600) == "10:00"
    assert audio.formatear_tiempo(83.4) == "1:23"


def test_formatear_tiempo_negativo_no_explota():
    assert audio.formatear_tiempo(-5) == "0:00"


def test_get_duration_seconds_lee_el_mp3(tmp_path):
    mp3 = crear_mp3_de_prueba(tmp_path)
    duracion = audio.get_duration_seconds(mp3)
    assert 0.2 < duracion < 0.4  # el tono de prueba dura 0.3 s


def test_get_duration_seconds_sin_archivo(tmp_path):
    with pytest.raises(audio.AudioExportError, match="No existe el audio"):
        audio.get_duration_seconds(tmp_path / "fantasma.mp3")
