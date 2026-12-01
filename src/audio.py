"""Exportación de audio (MP3/MP4 con ffmpeg) y reproducción con pygame.

La reproducción mantiene estado interno (posición actual y pausa) para
permitir buscar en el audio: adelantar, retroceder o empezar donde quieras.
pygame/SDL_mixer no ofrece posición real ni búsqueda directa en MP3, así
que se lleva la cuenta aquí: cada play() parte de un offset conocido y la
posición es offset + tiempo reproducido; buscar consiste en relanzar el
stream desde el punto elegido (método estándar para MP3).
"""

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


# ---- duración y formato de tiempo ----


def formatear_tiempo(segundos: float) -> str:
    """Convierte segundos a texto 'm:ss' para la interfaz."""
    total = max(0, int(round(segundos)))
    return f"{total // 60}:{total % 60:02d}"


def get_duration_seconds(path: str | Path) -> float:
    """Duración total del MP3, leída con mutagen (sin decodificar el audio)."""
    from mutagen.mp3 import MP3 as Mp3Meta

    path = Path(path)
    if not path.is_file():
        raise AudioExportError(f"No existe el audio: {path}")
    try:
        return float(Mp3Meta(str(path)).info.length)
    except Exception as exc:
        raise AudioExportError(f"No se pudo leer la duración del audio: {exc}") from exc


# ---- reproducción (pygame.mixer) ----

_player_ready = False

# estado interno de reproducción: posición actual y pausa
_state: dict = {
    "path": None,  # último archivo cargado
    "loaded": False,  # ¿hay música cargada en el mezclador?
    "offset": 0.0,  # segundo desde el que partió el último play()
    "paused": False,  # ¿está en pausa?
    "pos_pausa": 0.0,  # posición capturada al pausar / a reanudar
}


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


def play_file(path: str | Path, start: float = 0.0) -> None:
    """Carga un archivo y lo reproduce desde `start` segundos."""
    init_player()
    path = Path(path)
    try:
        pygame.mixer.music.stop()
        pygame.mixer.music.load(str(path))
        pygame.mixer.music.play(0, max(0.0, float(start)))
    except pygame.error as exc:
        raise AudioExportError(f"No se pudo reproducir el audio: {exc}") from exc
    _state["path"] = path
    _state["loaded"] = True
    _state["offset"] = max(0.0, float(start))
    _state["paused"] = False


def get_position_seconds() -> float:
    """Posición actual dentro del archivo, en segundos."""
    if _state["paused"]:
        return _state["pos_pausa"]
    if not is_busy():
        return _state["offset"]
    transcurrido_ms = pygame.mixer.music.get_pos()
    if transcurrido_ms < 0:
        return _state["offset"]
    return _state["offset"] + transcurrido_ms / 1000.0


def esta_pausado() -> bool:
    """True si la reproducción está en pausa (según el estado interno)."""
    return _state["paused"]


def pause_playback() -> None:
    """Pausa y captura la posición actual para poder reanudar exactamente ahí."""
    if not is_busy() or _state["paused"]:
        return
    _state["pos_pausa"] = get_position_seconds()
    try:
        pygame.mixer.music.pause()
    except pygame.error:
        pass
    _state["paused"] = True


def resume_playback() -> None:
    """Reanuda desde la posición capturada (relanza el stream: determinista)."""
    if not _state["paused"] or not _state["loaded"]:
        return
    try:
        pygame.mixer.music.play(0, _state["pos_pausa"])
    except pygame.error:
        return
    _state["offset"] = _state["pos_pausa"]
    _state["paused"] = False


def seek_playback(segundos: float) -> None:
    """Salta a `segundos` del archivo.

    - en pausa: fija el punto de reanudación (sigue en pausa)
    - reproduciendo: relanza desde ahí al instante
    - detenido: recarga el archivo y empieza a sonar desde ahí
    """
    if not _state["loaded"] and _state["path"] is None:
        raise AudioExportError("No hay ningún audio cargado para buscar.")
    posicion = max(0.0, float(segundos))

    if _state["paused"]:
        _state["pos_pausa"] = posicion
        return

    if not _state["loaded"] and _state["path"] is not None:
        try:
            pygame.mixer.music.load(str(_state["path"]))
        except pygame.error as exc:
            raise AudioExportError(f"No se pudo recargar el audio: {exc}") from exc
        _state["loaded"] = True
    try:
        pygame.mixer.music.play(0, posicion)
    except pygame.error as exc:
        raise AudioExportError(f"No se pudo saltar a esa posición: {exc}") from exc
    _state["offset"] = posicion


def stop_playback() -> None:
    """Detiene la reproducción y libera el archivo (se puede volver a buscar)."""
    try:
        pygame.mixer.music.stop()
        pygame.mixer.music.unload()
    except pygame.error:
        pass
    _state["loaded"] = False
    _state["offset"] = 0.0
    _state["paused"] = False
    _state["pos_pausa"] = 0.0


def is_busy() -> bool:
    """True si hay reproducción activa (sin contar pausas)."""
    try:
        return pygame.mixer.music.get_busy()
    except pygame.error:
        return False
