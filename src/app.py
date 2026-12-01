"""Lector de Voz Español — interfaz gráfica (CustomTkinter).

Ejecutar: python -m src.app
"""

from __future__ import annotations

import hashlib
import queue
import shutil
import tempfile
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

from src import audio, extractors, tts

TEMP_DIR = Path(tempfile.gettempdir()) / "lector-voz-espanol"
VOZ_POR_DEFECTO = "España · Elvira (Mujer)"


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
        self._playing = False
        self._paused = False
        self._voices: list[tts.Voice] = tts.fallback_voices()
        self._voice_var = tk.StringVar(value=VOZ_POR_DEFECTO)
        self._rate_var = tk.IntVar(value=0)
        self._format_var = tk.StringVar(value="MP3")
        self._audio_file: Path | None = None
        self._audio_key: str | None = None
        self._loaded_name: str | None = None
        self._pending: str | tuple[str, Path, str] | None = None

        self._build_ui()
        self._refresh_voices_async()
        self.after(100, self._poll_events)
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._set_status("Abre un PDF, Word o TXT, o escribe texto aquí abajo.")

    # ---- construcción de la interfaz ----

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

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

        self._open_button = ctk.CTkButton(
            barra, text="📂 Abrir archivo…", width=170, command=self._on_open
        )
        self._open_button.grid(row=0, column=0, padx=(0, 10))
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

        botones = ctk.CTkFrame(self, fg_color="transparent")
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
        self._format_menu = ctk.CTkOptionMenu(
            botones, values=["MP3", "MP4"], variable=self._format_var, width=84
        )
        self._format_menu.grid(row=0, column=3, padx=(16, 8))
        self._save_button = ctk.CTkButton(
            botones, text="💾 Guardar audio…", width=160, height=34, command=self._on_save
        )
        self._save_button.grid(row=0, column=5, sticky="e")

        pie = ctk.CTkFrame(self, fg_color="transparent")
        pie.grid(row=4, column=0, sticky="ew", padx=24, pady=(2, 12))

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
        self.after(100, self._poll_events)

    def _dispatch(self, event: tuple) -> None:
        tipo = event[0]
        if tipo == "voices":
            self._on_voices_ready(event[1])
        elif tipo == "loaded":
            self._on_loaded(event[1], event[2])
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
        if actual in etiquetas:
            pass
        elif VOZ_POR_DEFECTO in etiquetas:
            self._voice_var.set(VOZ_POR_DEFECTO)
        else:
            self._voice_var.set(etiquetas[0])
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

        def worker() -> None:
            try:
                texto = extractors.extract(ruta)
            except extractors.ExtractionError as exc:
                self._events.put(("open_error", str(exc)))
                return
            except Exception as exc:  # error no previsto al parsear
                self._events.put(("open_error", f"Error inesperado al leer el archivo: {exc}"))
                return
            self._events.put(("loaded", nombre, texto))

        threading.Thread(target=worker, daemon=True).start()

    def _on_loaded(self, nombre: str, texto: str) -> None:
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
            return
        if self._playing:
            self._stop_playback()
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
        self._set_status("Reproduciendo en voz alta… (⏸ para pausar)")

    def _stop_playback(self) -> None:
        audio.stop_playback()
        self._playing = False
        self._paused = False
        self._pause_button.configure(text="⏸ Pausar")

    # ---- generación de audio ----

    def _current_text(self) -> str:
        return self._textbox.get("1.0", "end").strip()

    def _audio_key_for(self, texto: str) -> str:
        digest = hashlib.sha256(texto.encode("utf-8")).hexdigest()
        return f"{digest}|{self._selected_voice().voice_id}|{tts.format_rate(self._rate_var.get())}"

    def _audio_is_current(self, texto: str) -> bool:
        return self._audio_file is not None and self._audio_key == self._audio_key_for(texto)

    def _generate_async(self, texto: str, action: str | tuple[str, Path, str]) -> None:
        # leer la voz y la velocidad AQUÍ (hilo principal): tkinter no es thread-safe
        voz = self._selected_voice().voice_id
        rate = tts.format_rate(self._rate_var.get())
        key = self._audio_key_for(texto)
        self._pending = action
        self._generating = True
        self._cancel_event = threading.Event()
        self._read_button.configure(state="disabled")
        self._save_button.configure(state="disabled")
        self._stop_button.configure(text="⏹ Cancelar")
        self._progress.set(0)
        self._set_status("Generando audio…")
        salida = TEMP_DIR / "audio.mp3"

        def worker() -> None:
            try:
                tts.synthesize_to_mp3(
                    texto,
                    voz,
                    salida,
                    rate=rate,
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
        self._progress.set(actual / total if total else 0)
        self._set_status(f"Generando audio… fragmento {actual} de {total}")

    def _on_generation_done(self, key: str, path: Path) -> None:
        self._audio_file = path
        self._audio_key = key
        self._generating = False
        self._read_button.configure(state="normal")
        self._save_button.configure(state="normal")
        self._stop_button.configure(text="⏹ Detener")
        self._progress.set(1)
        pendiente = self._pending
        self._pending = None
        if pendiente == "play":
            self._start_playback()
        elif isinstance(pendiente, tuple) and pendiente[0] == "save":
            _, destino, formato = pendiente
            self._set_status("Audio listo. Convirtiendo…")
            self._export_async(destino, formato)

    def _on_generation_cancelled(self) -> None:
        self._generating = False
        self._pending = None
        self._read_button.configure(state="normal")
        self._save_button.configure(state="normal")
        self._stop_button.configure(text="⏹ Detener")
        self._progress.set(0)
        self._set_status("Generación cancelada.")

    def _on_generation_error(self, mensaje: str) -> None:
        self._generating = False
        self._pending = None
        self._read_button.configure(state="normal")
        self._save_button.configure(state="normal")
        self._stop_button.configure(text="⏹ Detener")
        self._progress.set(0)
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
            self._generate_async(texto, action=("save", destino, formato))

    def _export_async(self, destino: Path, formato: str) -> None:
        origen = self._audio_file
        if origen is None:
            return
        self._save_button.configure(state="disabled")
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
        self._progress.stop()
        self._progress.configure(mode="determinate")
        self._progress.set(1)
        self._save_button.configure(state="normal")
        self._set_status(f"Audio guardado en: {destino}")
        messagebox.showinfo("Guardado", f"El audio se guardó correctamente en:\n{destino}")

    def _on_save_error(self, mensaje: str) -> None:
        self._progress.stop()
        self._progress.configure(mode="determinate")
        self._progress.set(0)
        self._save_button.configure(state="normal")
        self._set_status("No se pudo guardar el audio.")
        messagebox.showerror("Error al guardar", mensaje)

    # ---- utilidades ----

    def _set_status(self, mensaje: str) -> None:
        self._status_label.configure(text=mensaje)

    def _on_close(self) -> None:
        self._cancel_event.set()
        try:
            self._stop_playback()
        except Exception:
            pass
        self.destroy()
        shutil.rmtree(TEMP_DIR, ignore_errors=True)


def _modo_verificacion() -> int:
    """Prueba automatizada del programa empaquetado (se invoca con --verificar).

    Sintetiza un texto real, exporta MP3 y MP4 y devuelve 0 si todo funciona.
    Pensado para validar el .exe de PyInstaller sin abrir la interfaz.
    """
    import sys
    import tempfile

    tmp = Path(tempfile.gettempdir()) / "lector-voz-verificacion"
    try:
        texto = "Verificación del ejecutable: la lectura en voz alta funciona."
        mp3 = tts.synthesize_to_mp3(texto, "es-ES-ElviraNeural", tmp / "verificacion.mp3")
        mp4 = audio.export_mp4(mp3, tmp / "verificacion.mp4")
        assert mp3.stat().st_size > 5000, "el MP3 quedó demasiado pequeño"
        assert b"ftyp" in mp4.read_bytes()[:64], "el MP4 no es un contenedor válido"
        return 0
    except Exception as exc:
        print(f"FALLO: {exc}", file=sys.stderr)
        return 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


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
