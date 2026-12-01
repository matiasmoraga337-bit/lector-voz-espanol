"""Lector de Voz Español — interfaz gráfica (CustomTkinter).

Ejecutar: python -m src.app
"""

from __future__ import annotations

import hashlib
import queue
import shutil
import tempfile
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

from src import audio, extractors, tts

VOZ_POR_DEFECTO = "España · Elvira (Mujer)"
PREFIJO_TEMPORAL = "lector-voz-"


class LectorApp(ctk.CTk):
    """Ventana principal: cargar documento, elegir voz, leer y guardar audio."""

    def __init__(self) -> None:
        super().__init__()
        self.title("Lector de Voz Español — PDF · Word · Texto")
        self.geometry("960x680")
        self.minsize(760, 560)

        self._events: queue.Queue = queue.Queue()
        self._cancel_event = threading.Event()
        self._generating = False
        self._exporting = False
        self._playing = False
        self._paused = False
        self._open_seq = 0
        self._voices: list[tts.Voice] = tts.fallback_voices()
        self._voice_var = tk.StringVar(value=VOZ_POR_DEFECTO)
        self._rate_var = tk.IntVar(value=0)
        self._locutor_var = tk.BooleanVar(value=False)
        self._format_var = tk.StringVar(value="MP3")
        self._audio_file: Path | None = None
        self._audio_key: str | None = None
        self._loaded_name: str | None = None
        self._pending: str | tuple[Path, str] | None = None
        self._duration = 0.0
        self._scrub_pending: float | None = None
        self._scrub_job: str | None = None

        # directorio de sesión único (evita colisiones entre instancias)
        # y limpieza de restos de sesiones que terminaron mal.
        self._limpiar_temporales_antiguos()
        self._session_dir = Path(tempfile.mkdtemp(prefix=PREFIJO_TEMPORAL))

        self._build_ui()
        self._refresh_voices_async()
        self.after(100, self._poll_events)
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._set_status("Abre un PDF, Word o TXT, o escribe texto aquí abajo.")

    # ---- construcción de la interfaz ----

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1, minsize=220)  # el panel de texto nunca colapsa

        encabezado = ctk.CTkFrame(self, fg_color="transparent")
        encabezado.grid(row=0, column=0, sticky="ew", padx=24, pady=(18, 4))
        encabezado.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            encabezado, text="Lector de Voz Español", font=("Segoe UI", 24, "bold")
        ).grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(
            encabezado,
            text="Convierte PDF, Word y texto en voz natural · exporta MP3 o MP4",
            font=("Segoe UI", 12),
            text_color="#9a9a9a",
        ).grid(row=1, column=0, sticky="w")

        barra = ctk.CTkFrame(self, fg_color="transparent")
        barra.grid(row=1, column=0, sticky="ew", padx=24, pady=(4, 6))
        barra.grid_columnconfigure(1, weight=1)

        ctk.CTkButton(
            barra, text="📂 Abrir archivo…", width=170, command=self._on_open
        ).grid(row=0, column=0, padx=(0, 10))
        self._file_label = ctk.CTkLabel(
            barra, text="Ningún archivo cargado", font=("Segoe UI", 12), text_color="#9a9a9a"
        )
        self._file_label.grid(row=0, column=1, sticky="w")

        self._textbox = ctk.CTkTextbox(self, wrap="word", font=("Segoe UI", 13))
        self._textbox.grid(row=2, column=0, sticky="nsew", padx=24, pady=(0, 8))

        controles = ctk.CTkFrame(self, fg_color="transparent")
        controles.grid(row=3, column=0, sticky="ew", padx=24, pady=(0, 4))
        for i in (1, 3, 5):
            controles.grid_columnconfigure(i, weight=1)

        ctk.CTkLabel(controles, text="Voz:", font=("Segoe UI", 12)).grid(
            row=0, column=0, padx=(0, 6)
        )
        etiquetas = [v.label for v in self._voices]
        self._voice_menu = ctk.CTkOptionMenu(
            controles, values=etiquetas, variable=self._voice_var, width=250
        )
        self._voice_menu.grid(row=0, column=1, sticky="w")

        ctk.CTkLabel(controles, text="Velocidad:", font=("Segoe UI", 12)).grid(
            row=0, column=2, padx=(16, 6)
        )
        self._rate_slider = ctk.CTkSlider(
            controles,
            from_=-50,
            to=50,
            number_of_steps=10,
            variable=self._rate_var,
            width=170,
            command=self._on_rate_change,
        )
        self._rate_slider.grid(row=0, column=3, sticky="w")
        self._rate_label = ctk.CTkLabel(controles, text="+0%", font=("Segoe UI", 12), width=44)
        self._rate_label.grid(row=0, column=4, padx=(6, 0))

        self._locutor_switch = ctk.CTkSwitch(
            controles,
            text="🎙️ Modo locutor",
            variable=self._locutor_var,
            command=self._on_locutor_toggle,
        )
        self._locutor_switch.grid(row=0, column=5, sticky="w", padx=(16, 0))

        botones = ctk.CTkFrame(controles, fg_color="transparent")
        botones.grid(row=1, column=0, columnspan=6, sticky="ew", pady=(8, 0))
        botones.grid_columnconfigure(4, weight=1)

        self._read_button = ctk.CTkButton(
            botones, text="▶ Leer en voz alta", width=150, height=34, command=self._on_read
        )
        self._read_button.grid(row=0, column=0, padx=(0, 8))
        self._pause_button = ctk.CTkButton(
            botones, text="⏸ Pausar", width=110, height=34, command=self._on_pause
        )
        self._pause_button.grid(row=0, column=1, padx=(0, 8))
        self._stop_button = ctk.CTkButton(
            botones, text="⏹ Detener", width=110, height=34, command=self._on_stop
        )
        self._stop_button.grid(row=0, column=2)
        ctk.CTkOptionMenu(
            botones, values=["MP3", "MP4"], variable=self._format_var, width=84
        ).grid(row=0, column=3, padx=(16, 8))
        self._save_button = ctk.CTkButton(
            botones, text="💾 Guardar audio…", width=160, height=34, command=self._on_save
        )
        self._save_button.grid(row=0, column=5, sticky="e")

        reproduccion = ctk.CTkFrame(self, fg_color="transparent")
        reproduccion.grid(row=4, column=0, sticky="ew", padx=24, pady=(6, 0))
        reproduccion.grid_columnconfigure(1, weight=1)

        self._back_button = ctk.CTkButton(
            reproduccion,
            text="⏪ 10 s",
            width=80,
            height=28,
            state="disabled",
            command=lambda: self._seek_relativo(-10),
        )
        self._back_button.grid(row=0, column=0, padx=(0, 8))

        self._seek_slider = ctk.CTkSlider(
            reproduccion, from_=0, to=1, state="disabled", command=self._on_scrub
        )
        self._seek_slider.grid(row=0, column=1, sticky="ew")

        self._fwd_button = ctk.CTkButton(
            reproduccion,
            text="10 s ⏩",
            width=80,
            height=28,
            state="disabled",
            command=lambda: self._seek_relativo(10),
        )
        self._fwd_button.grid(row=0, column=2, padx=(8, 8))

        self._time_label = ctk.CTkLabel(
            reproduccion, text="0:00 / 0:00", font=("Segoe UI", 12), width=100, anchor="e"
        )
        self._time_label.grid(row=0, column=3)

        pie = ctk.CTkFrame(self, fg_color="transparent")
        pie.grid(row=5, column=0, sticky="ew", padx=24, pady=(2, 12))

        self._progress = ctk.CTkProgressBar(pie)
        self._progress.set(0)
        self._progress.grid(row=0, column=0, sticky="ew")
        pie.grid_columnconfigure(0, weight=1)

        self._status_label = ctk.CTkLabel(
            pie, text="", font=("Segoe UI", 12), anchor="w", justify="left"
        )
        self._status_label.grid(row=1, column=0, sticky="ew", pady=(4, 0))
        ctk.CTkLabel(
            pie,
            text="Las voces se generan online con el servicio gratuito de Microsoft Edge "
            "(el texto se envía para sintetizarlo).",
            font=("Segoe UI", 10),
            text_color="#6f6f6f",
            anchor="w",
            justify="left",
        ).grid(row=2, column=0, sticky="ew", pady=(2, 0))

    # ---- cola de eventos de los hilos de trabajo ----

    def _poll_events(self) -> None:
        try:
            while True:
                self._dispatch(self._events.get_nowait())
        except queue.Empty:
            pass
        if self._playing and not self._paused and not audio.is_busy():
            self._playing = False
            self._set_status("Reproducción finalizada.")
        elif (
            self._playing
            and not self._paused
            and self._duration > 0
            and self._scrub_pending is None
        ):
            posicion = audio.get_position_seconds()
            self._seek_slider.set(min(posicion, self._duration))
            self._time_label.configure(
                text=f"{audio.formatear_tiempo(posicion)} / "
                f"{audio.formatear_tiempo(self._duration)}"
            )
        self.after(100, self._poll_events)

    def _dispatch(self, event: tuple) -> None:
        tipo = event[0]
        if tipo == "voices":
            self._on_voices_ready(event[1])
        elif tipo == "loaded":
            self._on_loaded(event[1], event[2], event[3])
        elif tipo == "open_error":
            self._set_status("No se pudo abrir el archivo.")
            messagebox.showerror("Error al abrir", event[1])
        elif tipo == "progress":
            self._on_progress(event[1], event[2])
        elif tipo == "gen_done":
            self._on_generation_done(event[1], event[2])
        elif tipo == "gen_cancelled":
            self._on_generation_cancelled()
        elif tipo == "gen_error":
            self._on_generation_error(event[1])
        elif tipo == "save_done":
            self._on_save_done(event[1])
        elif tipo == "save_error":
            self._on_save_error(event[1])

    # ---- gestión de estado de los controles ----

    def _sync_controls(self) -> None:
        """Único lugar que decide qué botones están activos según el estado."""
        ocupado = self._generating or self._exporting
        self._read_button.configure(state="disabled" if ocupado else "normal")
        self._save_button.configure(state="disabled" if ocupado else "normal")
        self._stop_button.configure(text="⏹ Cancelar" if self._generating else "⏹ Detener")

    # ---- carga de voces ----

    def _refresh_voices_async(self) -> None:
        def worker() -> None:
            self._events.put(("voices", tts.list_voices()))

        threading.Thread(target=worker, daemon=True).start()

    def _on_voices_ready(self, voces: list[tts.Voice]) -> None:
        if not voces:
            return
        self._voices = voces
        etiquetas = [v.label for v in voces]
        self._voice_menu.configure(values=etiquetas)
        actual = self._voice_var.get()
        if actual not in etiquetas:
            self._voice_var.set(VOZ_POR_DEFECTO if VOZ_POR_DEFECTO in etiquetas else etiquetas[0])
        if voces == tts.fallback_voices():
            self._set_status("Sin conexión: usando el catálogo básico de voces.")
        else:
            self._set_status(f"{len(voces)} voces en español disponibles.")

    def _selected_voice(self) -> tts.Voice:
        etiqueta = self._voice_var.get()
        for voz in self._voices:
            if voz.label == etiqueta:
                return voz
        return self._voices[0]

    # ---- abrir archivo ----

    def _on_open(self) -> None:
        ruta = filedialog.askopenfilename(
            title="Abrir documento",
            filetypes=[
                ("Documentos compatibles", "*.pdf *.docx *.txt"),
                ("PDF", "*.pdf"),
                ("Word", "*.docx"),
                ("Texto", "*.txt"),
                ("Todos los archivos", "*.*"),
            ],
        )
        if not ruta:
            return
        self._set_status("Extrayendo texto…")
        nombre = Path(ruta).name
        # secuencia: si se abren varios archivos, gana el ÚLTIMO elegido
        self._open_seq += 1
        secuencia = self._open_seq

        def worker() -> None:
            try:
                texto = extractors.extract(ruta)
            except extractors.ExtractionError as exc:
                self._events.put(("open_error", str(exc)))
                return
            except Exception as exc:  # error no previsto al parsear
                self._events.put(("open_error", f"Error inesperado al leer el archivo: {exc}"))
                return
            self._events.put(("loaded", secuencia, nombre, texto))

        threading.Thread(target=worker, daemon=True).start()

    def _on_loaded(self, secuencia: int, nombre: str, texto: str) -> None:
        if secuencia != self._open_seq:
            return  # llegó un archivo abierto con posterioridad: ignorar
        if self._generating:
            # el documento nuevo reemplaza al anterior: cancelar su generación
            self._pending = None
            self._cancel_event.set()
        if self._playing:
            self._stop_playback()
        self._loaded_name = nombre
        self._file_label.configure(text=nombre, text_color="#e0e0e0")
        self._textbox.delete("1.0", "end")
        self._textbox.insert("1.0", texto)
        self._progress.set(0)
        palabras = len(texto.split())
        self._set_status(f"Texto cargado ({palabras} palabras). Listo para leer en voz alta.")

    # ---- lectura en voz alta ----

    def _on_read(self) -> None:
        if self._generating:
            self._set_status("Espera: todavía se está generando el audio…")
            return
        if self._exporting:
            self._set_status("Espera a que termine la exportación en curso…")
            return
        texto = self._current_text()
        if not texto:
            self._set_status("Abre un archivo o escribe texto para poder leerlo.")
            return
        if self._audio_is_current(texto):
            self._start_playback()
            return
        self._generate_async(texto, action="play")

    def _on_pause(self) -> None:
        if self._generating or not self._playing:
            return
        if self._paused:
            audio.resume_playback()
            self._paused = False
            self._pause_button.configure(text="⏸ Pausar")
            self._set_status("Reproduciendo…")
        else:
            audio.pause_playback()
            self._paused = True
            self._pause_button.configure(text="▶ Reanudar")
            self._set_status("En pausa.")

    def _on_stop(self) -> None:
        if self._generating:
            self._cancel_event.set()
            self._set_status("Cancelando generación…")
        if self._playing:
            self._stop_playback()
            if not self._generating:
                self._set_status("Reproducción detenida.")

    def _start_playback(self) -> None:
        if self._audio_file is None:
            return
        try:
            audio.play_file(self._audio_file)
        except audio.AudioExportError as exc:
            messagebox.showerror("Error de audio", str(exc))
            return
        self._playing = True
        self._paused = False
        self._pause_button.configure(text="⏸ Pausar")
        self._seek_slider.set(0)
        self._set_status("Reproduciendo en voz alta… (⏸ para pausar)")

    def _stop_playback(self) -> None:
        audio.stop_playback()
        self._playing = False
        self._paused = False
        self._pause_button.configure(text="⏸ Pausar")
        if self._duration > 0:
            self._seek_slider.set(0)
            self._time_label.configure(
                text=f"0:00 / {audio.formatear_tiempo(self._duration)}"
            )

    # ---- barra de posición (buscar, adelantar, retroceder) ----

    def _on_scrub(self, valor: float) -> None:
        """Arrastre del slider: refresca el tiempo y aplaza la búsqueda real."""
        if self._duration <= 0:
            return
        self._scrub_pending = max(0.0, min(float(valor), self._duration))
        self._time_label.configure(
            text=f"{audio.formatear_tiempo(self._scrub_pending)} / "
            f"{audio.formatear_tiempo(self._duration)}"
        )
        if self._scrub_job is not None:
            self.after_cancel(self._scrub_job)
        self._scrub_job = self.after(150, self._ejecutar_scrub)

    def _ejecutar_scrub(self) -> None:
        """Ejecuta la búsqueda cuando el arrastre se detiene 150 ms."""
        self._scrub_job = None
        pendiente = self._scrub_pending
        self._scrub_pending = None
        if pendiente is not None:
            self._seek(pendiente)

    def _seek(self, segundos: float) -> None:
        """Salta a un punto exacto del audio (en pausa, reproducción o parado)."""
        if self._audio_file is None or self._duration <= 0:
            return
        posicion = max(0.0, min(segundos, self._duration))
        try:
            audio.seek_playback(posicion)
        except audio.AudioExportError as exc:
            messagebox.showerror("Error de audio", str(exc))
            return
        self._seek_slider.set(posicion)
        self._time_label.configure(
            text=f"{audio.formatear_tiempo(posicion)} / "
            f"{audio.formatear_tiempo(self._duration)}"
        )
        if audio.esta_pausado():
            self._set_status(f"En pausa en {audio.formatear_tiempo(posicion)}.")
        elif audio.is_busy():
            self._playing = True
            self._paused = False
            self._pause_button.configure(text="⏸ Pausar")

    def _seek_relativo(self, delta: int) -> None:
        """Salta `delta` segundos desde la posición actual (botones ⏪/⏩)."""
        if self._audio_file is None or self._duration <= 0:
            return
        if self._playing or self._paused:
            base = audio.get_position_seconds()
        else:
            base = 0.0
        self._seek(base + delta)

    def _activar_controles_reproduccion(self) -> None:
        """Habilita la barra de posición con la duración del audio actual."""
        try:
            self._duration = audio.get_duration_seconds(self._audio_file)
        except (audio.AudioExportError, TypeError):
            self._duration = 0.0
        if self._duration > 0:
            self._seek_slider.configure(
                to=self._duration, number_of_steps=max(1, int(self._duration)), state="normal"
            )
            self._back_button.configure(state="normal")
            self._fwd_button.configure(state="normal")
        else:
            self._seek_slider.configure(to=1, state="disabled")
            self._back_button.configure(state="disabled")
            self._fwd_button.configure(state="disabled")
        self._seek_slider.set(0)
        self._time_label.configure(
            text=f"0:00 / {audio.formatear_tiempo(self._duration)}"
        )

    def _resetear_controles_reproduccion(self) -> None:
        """Deja la barra de posición inerte (sin audio válido)."""
        self._duration = 0.0
        self._scrub_pending = None
        if self._scrub_job is not None:
            self.after_cancel(self._scrub_job)
            self._scrub_job = None
        self._seek_slider.configure(to=1, state="disabled")
        self._seek_slider.set(0)
        self._back_button.configure(state="disabled")
        self._fwd_button.configure(state="disabled")
        self._time_label.configure(text="0:00 / 0:00")

    # ---- generación de audio ----

    def _current_text(self) -> str:
        return self._textbox.get("1.0", "end").strip()

    def _pitch_actual(self) -> str:
        """Tono para la síntesis: más profundo si el modo locutor está activo."""
        return tts.format_pitch(-15) if self._locutor_var.get() else tts.format_pitch(0)

    def _on_locutor_toggle(self) -> None:
        """Modo locutor: tono grave; sugiere ritmo pausado (una sola vez)."""
        if self._locutor_var.get():
            if self._rate_var.get() == 0:
                self._rate_var.set(-10)
                self._rate_slider.set(-10)
                self._rate_label.configure(text="-10%")
            self._set_status("Modo locutor activo: tono más profundo y ritmo pausado.")
        else:
            if self._rate_var.get() == -10:
                self._rate_var.set(0)
                self._rate_slider.set(0)
                self._rate_label.configure(text="+0%")
            self._set_status("Modo locutor desactivado.")

    def _audio_key_for(self, texto: str) -> str:
        digest = hashlib.sha256(texto.encode("utf-8")).hexdigest()
        return (
            f"{digest}|{self._selected_voice().voice_id}"
            f"|{tts.format_rate(self._rate_var.get())}|{self._pitch_actual()}"
        )

    def _audio_is_current(self, texto: str) -> bool:
        return self._audio_file is not None and self._audio_key == self._audio_key_for(texto)

    def _audio_path_for_key(self, key: str) -> Path:
        """Nombre de archivo único por (texto, voz, velocidad).

        Cada generación escribe un archivo distinto: una exportación o una
        reproducción en curso nunca leen un archivo que se está reescribiendo.
        """
        stem = hashlib.sha256(key.encode("utf-8")).hexdigest()[:24]
        return self._session_dir / f"{stem}.mp3"

    def _generate_async(self, texto: str, action: str | tuple[Path, str]) -> None:
        # leer la voz y la velocidad AQUÍ (hilo principal): tkinter no es thread-safe
        voz = self._selected_voice().voice_id
        rate = tts.format_rate(self._rate_var.get())
        pitch = self._pitch_actual()
        key = self._audio_key_for(texto)
        if self._playing and key != self._audio_key:
            self._stop_playback()  # el audio que suena ya no corresponde
        self._pending = action
        self._generating = True
        self._cancel_event = threading.Event()
        self._sync_controls()
        self._progress.set(0)
        self._set_status("Generando audio…")
        salida = self._audio_path_for_key(key)

        def worker() -> None:
            try:
                tts.synthesize_to_mp3(
                    texto,
                    voz,
                    salida,
                    rate=rate,
                    pitch=pitch,
                    progress=self._post_progress,
                    cancel_event=self._cancel_event,
                )
            except tts.SynthesisCancelled:
                self._events.put(("gen_cancelled",))
                return
            except Exception as exc:
                self._events.put(("gen_error", str(exc)))
                return
            self._events.put(("gen_done", key, salida))

        threading.Thread(target=worker, daemon=True).start()

    def _post_progress(self, actual: int, total: int) -> None:
        self._events.put(("progress", actual, total))

    def _on_progress(self, actual: int, total: int) -> None:
        if self._generating:
            self._progress.set(actual / total if total else 0)
            self._set_status(f"Generando audio… fragmento {actual} de {total}")

    def _on_generation_done(self, key: str, path: Path) -> None:
        self._audio_file = path
        self._audio_key = key
        self._generating = False
        self._progress.set(1)
        self._sync_controls()
        self._activar_controles_reproduccion()
        pendiente = self._pending
        self._pending = None

        if pendiente is not None and key != self._audio_key_for(self._current_text()):
            # el usuario editó el texto o cambió la voz mientras se generaba
            self._set_status("El texto o la voz cambiaron durante la generación: "
                             "pulsa Leer de nuevo para oír la versión actual.")
            return

        if pendiente == "play":
            self._start_playback()
        elif isinstance(pendiente, tuple):
            destino, formato = pendiente
            self._set_status("Audio listo. Guardando…")
            self._export_async(destino, formato)
        else:
            self._set_status("Audio listo.")

    def _on_generation_cancelled(self) -> None:
        self._generating = False
        self._pending = None
        self._progress.set(0)
        self._sync_controls()
        self._resetear_controles_reproduccion()
        self._set_status("Generación cancelada.")

    def _on_generation_error(self, mensaje: str) -> None:
        self._generating = False
        self._pending = None
        self._progress.set(0)
        self._sync_controls()
        self._resetear_controles_reproduccion()
        self._set_status("No se pudo generar el audio.")
        messagebox.showerror(
            "Error al generar audio",
            f"{mensaje}\n\nRevisa tu conexión a internet e inténtalo de nuevo.",
        )

    # ---- guardar audio ----

    def _on_rate_change(self, _valor: float) -> None:
        self._rate_label.configure(text=f"{self._rate_var.get():+d}%")

    def _on_save(self) -> None:
        if self._generating:
            self._set_status("Espera: todavía se está generando el audio…")
            return
        if self._exporting:
            self._set_status("Espera a que termine la exportación en curso…")
            return
        texto = self._current_text()
        if not texto:
            self._set_status("No hay texto que convertir en audio.")
            return
        formato = self._format_var.get()
        base = Path(self._loaded_name).stem if self._loaded_name else "audio"
        destino_str = filedialog.asksaveasfilename(
            title="Guardar audio",
            defaultextension=f".{formato.lower()}",
            initialfile=f"{base}.{formato.lower()}",
            filetypes=[(f"Audio {formato}", f"*.{formato.lower()}")],
        )
        if not destino_str:
            return
        destino = Path(destino_str)
        if self._audio_is_current(texto):
            self._export_async(destino, formato)
        else:
            self._generate_async(texto, action=(destino, formato))

    def _export_async(self, destino: Path, formato: str) -> None:
        origen = self._audio_file
        if origen is None:
            return
        self._exporting = True
        self._sync_controls()
        self._progress.configure(mode="indeterminate")
        self._progress.start()

        def worker() -> None:
            try:
                if formato == "MP4":
                    audio.export_mp4(origen, destino)
                else:
                    audio.export_mp3(origen, destino)
            except audio.AudioExportError as exc:
                self._events.put(("save_error", str(exc)))
                return
            except Exception as exc:
                self._events.put(("save_error", f"Error inesperado al guardar: {exc}"))
                return
            self._events.put(("save_done", destino))

        threading.Thread(target=worker, daemon=True).start()

    def _on_save_done(self, destino: Path) -> None:
        self._exporting = False
        self._progress.stop()
        self._progress.configure(mode="determinate")
        self._progress.set(1)
        self._sync_controls()
        self._set_status(f"Audio guardado en: {destino}")
        messagebox.showinfo("Guardado", f"El audio se guardó correctamente en:\n{destino}")

    def _on_save_error(self, mensaje: str) -> None:
        self._exporting = False
        self._progress.stop()
        self._progress.configure(mode="determinate")
        self._progress.set(0)
        self._sync_controls()
        self._set_status("No se pudo guardar el audio.")
        messagebox.showerror("Error al guardar", mensaje)

    # ---- utilidades ----

    def _set_status(self, mensaje: str) -> None:
        self._status_label.configure(text=mensaje)

    def _limpiar_temporales_antiguos(self) -> None:
        """Borra restos de sesiones anteriores que terminaron mal (>24 h)."""
        hace_un_dia = time.time() - 24 * 3600
        for ruta in Path(tempfile.gettempdir()).glob(f"{PREFIJO_TEMPORAL}*"):
            try:
                if ruta.is_dir() and ruta.stat().st_mtime < hace_un_dia:
                    shutil.rmtree(ruta, ignore_errors=True)
            except OSError:
                pass  # ruta inaccesible u ocupada: no es crítico

    def _on_close(self) -> None:
        self._cancel_event.set()
        if self._scrub_job is not None:
            self.after_cancel(self._scrub_job)
            self._scrub_job = None
        try:
            self._stop_playback()
        except Exception:
            pass
        self.destroy()
        shutil.rmtree(self._session_dir, ignore_errors=True)


def _modo_verificacion() -> int:
    """Prueba automatizada del programa empaquetado (se invoca con --verificar).

    Ejercita toda la cadena: extracción de PDF (pymupdf), síntesis de voz
    (edge-tts) y exportación MP3/MP4 (ffmpeg). Devuelve 0 si todo funciona.
    En un .exe --windowed no hay consola: el diagnóstico se escribe en
    'verificacion.log' junto al ejecutable.
    """
    import sys

    import pymupdf

    with tempfile.TemporaryDirectory(prefix=f"{PREFIJO_TEMPORAL}verificar-") as tmp:
        try:
            # 1) generar un PDF al vuelo y extraer su texto
            documento = pymupdf.open()
            pagina = documento.new_page()
            pagina.insert_text((72, 96), "Prueba de extracción del PDF.", fontsize=12)
            ruta_pdf = Path(tmp) / "prueba.pdf"
            documento.save(str(ruta_pdf))
            documento.close()
            texto = extractors.extract(ruta_pdf)
            assert "extracción" in texto, "la extracción del PDF falló"

            # 2) sintetizar voz y 3) exportar MP3/MP4
            mp3 = tts.synthesize_to_mp3(texto, "es-ES-ElviraNeural", Path(tmp) / "verificacion.mp3")
            mp4 = audio.export_mp4(mp3, Path(tmp) / "verificacion.mp4")
            assert mp3.stat().st_size > 5000, "el MP3 quedó demasiado pequeño"
            assert b"ftyp" in mp4.read_bytes()[:64], "el MP4 no es un contenedor válido"
            return 0
        except Exception as exc:
            mensaje = f"FALLO: {exc}"
            try:
                log = Path(sys.executable).with_name("verificacion.log")
                log.write_text(mensaje, encoding="utf-8")
            except OSError:
                pass
            print(mensaje, file=sys.stderr)
            return 1


def main() -> None:
    import sys

    if "--verificar" in sys.argv:
        raise SystemExit(_modo_verificacion())

    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("blue")
    app = LectorApp()
    app.mainloop()


if __name__ == "__main__":
    main()
