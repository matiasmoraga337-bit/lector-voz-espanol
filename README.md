# 🔊 Lector de Voz Español

[![CI](https://github.com/matiasmoraga337-bit/lector-voz-espanol/actions/workflows/ci.yml/badge.svg)](https://github.com/matiasmoraga337-bit/lector-voz-espanol/actions/workflows/ci.yml)

Aplicación de escritorio para **Windows** que lee en voz alta tus documentos **PDF, Word (.docx) y texto**, con **voces naturales en español** (masculinas y femeninas de más de 20 países), y te deja **guardar el audio en MP3 o MP4**.
<img width="2008" height="1032" alt="image" src="https://github.com/user-attachments/assets/21fd5c5a-71f5-4a71-aa18-5dc849982ffd" />


## ✨ Características

- 📄 **Lee PDF, DOCX y TXT** — extrae el texto y lo muestra en un panel editable antes de leerlo.
- 🌊 **Lectura fluida de PDFs** — los párrafos que el PDF corta en varias líneas se reúnen automáticamente (incluidas las palabras partidas por guion), así la voz no suena entrecortada; las pausas solo van donde el autor puso párrafos.
- 🗣️ **Voces neuronales en español** — decenas de voces de España, México, Argentina, Colombia, Chile, Perú y más, masculinas y femeninas. Eliges la que prefieras.
- 🎙️ **Modo locutor** — activa un interruptor y la voz gana cuerpo: tono más profundo y ritmo pausado, sobre cualquier voz que elijas. Ideal para audiolibros y narración.
- ⏩ **Control de velocidad** — de −50 % a +50 %.
- ▶️ **Reproducción integrada** — Lee, Pausa/Reanuda y Detén sin salir de la app.
- 🎚️ **Barra de posición** — adelanta, retrocede o empieza a escuchar desde el punto que quieras: arrastra el slider, usa los saltos de ⏪ 10 s / 10 s ⏩, o busca mientras está en pausa. Con tiempo visible (`1:23 / 6:15`).
- 💾 **Exporta el audio** — guarda el audio generado como **MP3** o **MP4** donde quieras.
- 📊 **Barra de progreso y cancelación** — los textos largos no congelan la ventana y puedes cancelar en cualquier momento.
- 🌑 Interfaz moderna en **modo oscuro**, completamente **en español**.

## ⬇️ Instalación

### Opción A: descargar el ejecutable (recomendada)

1. Ve a la sección **[Releases](../../releases)** de este repositorio.
2. Descarga `LectorVozEspanol.exe` (la versión marcada como *Latest*).
3. Ábrelo. No necesita Python ni ninguna instalación previa.

> Para exportar en **MP4** necesitas [FFmpeg](https://ffmpeg.org) instalado en el equipo
> (por ejemplo con `winget install --id Gyan.FFmpeg`). Para MP3 y la lectura en voz alta
> **no hace falta nada más**.

### Opción B: desde el código

Requisitos: [Python 3.12+](https://www.python.org/downloads/) y conexión a internet.

```powershell
git clone https://github.com/matiasmoraga337-bit/lector-voz-espanol.git
cd lector-voz-espanol

python -m venv .venv
.venv\Scripts\pip install -r requirements.txt

.venv\Scripts\python.exe -m src.app
```

## 📖 Uso

1. Pulsa **📂 Abrir archivo…** y elige un PDF, un DOCX o un TXT (o escribe/pega texto directamente).
2. Revisa el texto extraído — puedes editarlo antes de generarlo.
3. Elige la **voz** y la **velocidad**. Si quieres un tono de narración, activa **🎙️ Modo locutor** (combínalo con cualquier voz: funciona igual con Álvaro, Elvira, Jorge…).
4. Pulsa **▶ Leer en voz alta**. Usa **⏸ Pausar** y **⏹ Detener** cuando quieras.
5. Con la **barra de posición** puedes adelantar o retroceder el audio: arrastra el slider hasta el punto exacto, o usa los botones **⏪ 10 s / 10 s ⏩**. También funciona en pausa: busca el punto y al reanudar sigue desde ahí.
6. Para guardar el audio, elige **MP3** o **MP4**, pulsa **💾 Guardar audio…** y selecciona la carpeta.

En la carpeta [`muestras/`](muestras) hay documentos de ejemplo para probar la app.

## 🗣️ Voces incluidas

El selector agrupa las voces por país y género, y pone primero las **recomendadas para locución** (descritas por Microsoft como orientadas a narración y noticias):

| País | Mujer | Hombre |
|---|---|---|
| España | Elvira | Álvaro |
| México | Dalia | Jorge |
| Argentina | Elena | Tomás |
| Colombia | Salomé | Gonzalo |
| Chile | Catalina | Lorenzo |
| Perú | Camila | Alex |
| EE. UU. (español) | Paloma | Alonso |

La lista completa se descarga automáticamente al abrir la app (hay más de 20 voces). Sin conexión, se usa un catálogo básico.

## 🔒 Privacidad y requisitos

- **La síntesis de voz usa internet:** el texto se envía al servicio público y gratuito de Microsoft Edge TTS para generar el audio con voces neuronales. No se envía nada más ni se guardan datos.
- La **lista de voces** también se descarga online; sin conexión funciona con las voces del catálogo básico.

## ⚠️ Limitaciones conocidas

- PDFs **escaneados** (solo imágenes, sin capa de texto) no se pueden leer; la app lo avisa. No incluye OCR.
- Archivos **.doc** antiguos (previos a Word 2007): conviértelos a `.docx` primero.
- La exportación **MP4** requiere FFmpeg instalado en el equipo.
- Por protección ante archivos gigantes o maliciosos, hay límites: **100 MB** por archivo, **500 páginas** por PDF y **500.000 caracteres** de texto. La app avisa si un documento los supera.
- El **.exe no se actualiza solo**: cuando salga una versión nueva (o un parche de seguridad), vuelve a la sección [Releases](../../releases) y descarga el nuevo `LectorVozEspanol.exe`.

## 🛠️ Desarrollo

Estructura del proyecto:

```
src/
├── app.py          # Interfaz gráfica (CustomTkinter)
├── extractors.py   # Extracción de texto: PDF, DOCX y TXT
├── tts.py          # Síntesis de voz (edge-tts): voces, fragmentación, MP3
└── audio.py        # Exportación MP3/MP4 (ffmpeg) y reproducción con búsqueda (pygame)
tests/              # Tests unitarios y de integración
tools/              # Utilidades: muestras, capturas, E2E de la GUI, test de layout
```

Comandos verificados:

```powershell
.venv\Scripts\pip install -r requirements.txt -r requirements-dev.txt

.venv\Scripts\python.exe -m ruff check .                 # lint
.venv\Scripts\python.exe -m pytest -m "not integration"  # tests unitarios
.venv\Scripts\python.exe -m pytest -m integration       # tests reales (internet)
.venv\Scripts\python.exe tools\verificar_gui.py          # E2E de la interfaz
.venv\Scripts\python.exe tools\verificar_layout.py       # solapes y tamaño de la ventana

# Empaquetar .exe
.venv\Scripts\python.exe -m PyInstaller --noconfirm --onefile --windowed `
  --name LectorVozEspanol --collect-all customtkinter --paths . src/app.py
```

Además, **cada push a `main` y cada Pull Request ejecutan automáticamente el lint y los tests unitarios en GitHub Actions** (badge de estado arriba).

## 📚 Tecnologías

- [CustomTkinter](https://github.com/TomSchimansky/CustomTkinter) — interfaz gráfica moderna
- [edge-tts](https://github.com/rany2/edge-tts) — voces neuronales de Microsoft Edge (gratuitas)
- [PyMuPDF](https://github.com/pymupdf/PyMuPDF) — lectura de PDF
- [python-docx](https://github.com/python-openxml/python-docx) — lectura de Word
- [pygame](https://www.pygame.org) — reproducción de audio
- [FFmpeg](https://ffmpeg.org) — exportación MP4
