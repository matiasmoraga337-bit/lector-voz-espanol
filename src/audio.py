"""Exportación de audio (MP3/MP4 con ffmpeg) y reproducción con pygame."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pygame


class AudioExportError(Exception):
    """No se pudo exportar o reproducir el audio."""


# ---- exportación ----


def find_ffmpeg() -> str:
    """Devuelve la ruta de ffmpeg del sistema o lanza AudioExportError."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise AudioExportError(
            "No se encontró ffmpeg en el sistema. Instálalo (p. ej. desde ffmpeg.org) "
            "y vuelve a intentarlo para exportar MP4."
        )
    return ffmpeg


def export_mp3(source: str | Path, destination: str | Path) -> Path:
    """Guarda el MP3 ya generado en la ubicación elegida por el usuario."""
    source = Path(source)
    destination = Path(destination)
    if not source.is_file():
        raise AudioExportError(f"No existe el audio de origen: {source}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination)
    return destination


def export_mp4(source: str | Path, destination: str | Path, bitrate: str = "192k") -> Path:
    """Convierte un MP3 a MP4 (audio AAC) usando el ffmpeg del sistema."""
    source = Path(source)
    destination = Path(destination)
    if not source.is_file():
        raise AudioExportError(f"No existe el audio de origen: {source}")

    ffmpeg = find_ffmpeg()
    destination.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        ffmpeg, "-y", "-loglevel", "error",
        "-i", str(source),
        "-c:a", "aac", "-b:a", bitrate,
        str(destination),
    ]
    try:
        subprocess.run(cmd, check=True, capture_output=True, timeout=600)
    except subprocess.TimeoutExpired as exc:
        destination.unlink(missing_ok=True)  # no dejar un MP4 a medias
        raise AudioExportError("La conversión a MP4 tardó demasiado.") from exc
    except subprocess.CalledProcessError as exc:
        destination.unlink(missing_ok=True)
        detalle = exc.stderr.decode(errors="replace").strip()[-400:] if exc.stderr else ""
        raise AudioExportError(f"FFmpeg falló al convertir a MP4: {detalle}") from exc

    if not destination.is_file() or destination.stat().st_size == 0:
        raise AudioExportError("La conversión a MP4 no produjo ningún archivo.")
    return destination


# ---- reproducción (pygame.mixer) ----

_player_ready = False


def init_player() -> None:
    """Prepara el mezclador de pygame (una sola vez)."""
    global _player_ready
    if _player_ready:
        return
    try:
        pygame.mixer.init()
    except pygame.error as exc:
        raise AudioExportError(f"No se pudo inicializar el audio del sistema: {exc}") from exc
    _player_ready = True


def play_file(path: str | Path) -> None:
    """Reproduce un archivo de audio desde el principio."""
    init_player()
    stop_playback()
    try:
        pygame.mixer.music.load(str(path))
        pygame.mixer.music.play()
    except pygame.error as exc:
        raise AudioExportError(f"No se pudo reproducir el audio: {exc}") from exc


def pause_playback() -> None:
    """Pausa la reproducción actual."""
    try:
        pygame.mixer.music.pause()
    except pygame.error:
        pass


def resume_playback() -> None:
    """Reanuda la reproducción pausada."""
    try:
        pygame.mixer.music.unpause()
    except pygame.error:
        pass


def stop_playback() -> None:
    """Detiene la reproducción y libera el archivo."""
    try:
        pygame.mixer.music.stop()
        pygame.mixer.music.unload()
    except pygame.error:
        pass


def is_busy() -> bool:
    """True si hay reproducción activa (sin contar pausas)."""
    try:
        return pygame.mixer.music.get_busy()
    except pygame.error:
        return False
