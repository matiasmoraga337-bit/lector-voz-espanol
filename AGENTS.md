# Instrucciones del proyecto — Lector de Voz Español

## Stack y arquitectura
- Lenguaje: Python 3.12 (venv en `.venv/`)
- GUI: CustomTkinter (ventana nativa, tema oscuro, UI en español)
- TTS: edge-tts (servicio online gratuito de Microsoft Edge; requiere internet)
- Entrada de texto: PyMuPDF (PDF), python-docx (DOCX), TXT directo
- Audio: ffmpeg del sistema (exportar MP4), pygame (reproducción en la app)
- Módulos: `src/extractors.py` (extraer texto), `src/tts.py` (síntesis),
  `src/audio.py` (exportar/reproducir), `src/app.py` (GUI, punto de entrada)

## Comandos verificados
- Instalar: `python -m venv .venv` y `.venv\Scripts\pip install -r requirements.txt -r requirements-dev.txt`
- Ejecutar la app: `.venv\Scripts\python.exe -m src.app`
- Lint: `.venv\Scripts\python.exe -m ruff check .`
- Tests unitarios: `.venv\Scripts\python.exe -m pytest -m "not integration"`
- Tests con internet: `.venv\Scripts\python.exe -m pytest -m integration`
- Build .exe: `.venv\Scripts\python.exe -m PyInstaller --noconfirm --onefile --windowed --name LectorVozEspanol --collect-all customtkinter --exclude-module pymupdf4llm --exclude-module onnxruntime --paths . src/app.py`

## Convenciones
- UI y mensajes al usuario: siempre en español.
- Lógica en módulos de `src/`; `app.py` solo orquesta la GUI.
- Los módulos deben poder usarse sin GUI (así se testean).

## Seguridad y verificación
- No hay secretos ni claves: edge-tts funciona sin API key.
- El texto sintetizado se envía al servicio online de Microsoft (avisar al usuario en la README).
- Después de cambiar código: `ruff check .` y `pytest -m "not integration"`.
- No hagas commit/push sin autorización explícita.
