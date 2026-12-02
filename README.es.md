# WhisperDnD & Study

[Read in English](README.md)

**WhisperDnD & Study** es una aplicación web y de escritorio de ejecución local (*local-first*) diseñada para grabar o importar audio de larga duración, transcribirlo de forma local o en la nube, y generar documentos estructurados y verificables en dos espacios de trabajo estrictamente aislados: **Work & Study** (reuniones, clases y productividad) y **D&D** (sesiones de rol de mesa y gestión acumulativa de campañas).

> **Estado actual:** Beta de escritorio previa al primer instalador `.exe`, ejecutada desde código fuente en Windows (`127.0.0.1` por defecto). El aislamiento de datos por perfil, las protecciones de origen/host y las suites de pruebas offline están implementados; todavía no se publica un instalador autónomo certificado en equipos de terceros.

---

## Problema que busca resolver

Revisar manualmente grabaciones extensas de clases universitarias, reuniones de seguimiento o sesiones de rol de varias horas consume mucho tiempo, mientras que resumir transcripciones crudas directamente con un modelo de lenguaje suele introducir errores fonéticos en nombres propios, mezclar contextos o inventar acuerdos no mencionados.

WhisperDnD & Study estructura todo el flujo desde la captura hasta la revisión documental:
1. Graba audio multicanal (micrófono + audio del sistema/aplicación) o importa archivos multimedia, permitiendo elegir entre transcripción local (`faster-whisper`) o en la nube (`Groq`).
2. Aísla por completo los documentos académicos y laborales (**Work & Study**) del seguimiento narrativo multi-sesión (**D&D**), combinando la generación en Gemini con validaciones de evidencia mínima, revisión humana previa antes de alterar datos persistentes, exportación a Markdown/Word y respaldo opcional en Google Drive.

---

## Espacios de trabajo y funcionalidades verificadas

### 1. Modalidad Work & Study (Reuniones, Clases y Productividad)
- **Dos formatos validados de documento (`document_format`):**
  - **Apuntes de estudio (`academic`):** Guías estructuradas con explicaciones conceptuales, terminología técnica, renderizado de fórmulas matemáticas con KaTeX y material de repaso sustentado en la transcripción.
  - **Resumen de reunión (`executive`):** Minutas ejecutivas con resumen, decisiones y acuerdos, tareas, responsables y bloqueos, con instrucciones explícitas que prohíben inventar responsables, fechas o compromisos ausentes en el audio.
- **Biblioteca e historial independiente:** Registro dedicado (`apuntes_historial.json`) separado estrictamente de cualquier archivo de rol, con búsqueda, filtros por tipo de documento y exportación directa a `.docx` y `.md`.

### 2. Modalidad D&D (Crónicas de Sesión y Wiki de Campaña)
- **Grupo, personajes y normalización fonética:** Gestión de Dungeon Master y personajes jugadores (especie, clase/subclase, indicador de personaje propio) con normalización de variantes fonéticas en la transcripción (`roster_normalizer.py`).
- **Wiki acumulativa de campaña:** Seguimiento persistente de sesiones, misiones, PNJs, personajes, lugares y objetos (`CampaignManager`), compatible tanto con almacenamiento JSON único como con estructura modular por carpetas.
- **Revisión humana de canon (`canon-review.html`):** Permite revisar, corregir o descartar las entidades propuestas por la IA antes de incorporarlas al estado oficial de la campaña.

### 3. Captura de audio, transcripción híbrida y evaluación
- **Tres vías de entrada de audio:**
  1. Grabación multicanal en vivo en Windows (`soundcard` + `soundfile`) con compuerta de ruido para micrófono (`mic_volume_gate.py`) y guardado seguro por segmentos (`recording_files.py`).
  2. Importación de archivos locales de audio o video con conversión y segmentación mediante FFmpeg / `pydub`.
  3. Extracción de audio desde enlaces multimedia con `yt-dlp`.
- **Transcripción local y en la nube:** Selección entre inferencia local sin conexión (`faster-whisper` en CPU/GPU) y transcripción remota de alta velocidad (`Groq Whisper API`). *Nota: elegir transcripción local mantiene el audio en el equipo, pero la generación posterior de apuntes o crónicas envía el texto transcrito y el contexto necesario a Gemini.*
- **Métricas de evaluación de transcripción:** Módulo [`src/transcription/test_reporter.py`](src/transcription/test_reporter.py) con normalización de texto, cálculo de **WER (Word Error Rate)** y **CER (Character Error Rate)** y ocultamiento automático de claves en reportes de prueba.

### 4. Integraciones externas, persistencia y seguridad local
- **Sincronización opcional con Google Drive:** Respaldo y restauración incremental mediante OAuth 2.0 (`drive.file`), validación de `state` de un solo uso con expiración de 10 minutos y manejo de credenciales únicamente en el backend (`drive_client.py`).
- **Control de cuota y diagnóstico seguro:** Registro local de uso, estimación de tiempo seguro de audio cuando la cuota disponible es baja (`quota_tracker.py`) y descarga manual de un **Reporte de errores** (`WhisperDnD-reporte-errores.txt`) acotado que no adjunta audios, campañas, claves ni tokens.
- **Protección de loopback y origen:** Enlace predeterminado en `127.0.0.1` y validación de cabeceras `Host`, `Origin` y `Sec-Fetch-Site` (`src/api/request_security.py`) para rechazar solicitudes de navegador desde sitios externos.

---

## Capturas de pantalla reales

| Work & Study — Captura de Audio y Tipo de Documento | Work & Study — Biblioteca de Apuntes y Fórmulas KaTeX |
| :---: | :---: |
| ![Captura Work & Study](docs/screenshots/01-work-study-capture.png) | ![Biblioteca Work & Study](docs/screenshots/02-work-study-library.png) |

| Modo D&D — Sesión y Grupo de Personajes | Modo D&D — Wiki de Campaña y Crónicas |
| :---: | :---: |
| ![Sesión y Grupo D&D](docs/screenshots/03-dnd-session-roster.png) | ![Wiki de Campaña D&D](docs/screenshots/04-dnd-campaign-wiki.png) |

---

## Tecnologías utilizadas

- **Backend:** Python 3.11, FastAPI, Uvicorn, Pydantic
- **Transcripción y audio:** `faster-whisper`, `groq`, `soundcard`, `soundfile`, `pydub`, `numpy`, `yt-dlp`, FFmpeg / `ffprobe`
- **Modelos de lenguaje y exportación:** `google-genai` (Google Gemini API), `python-docx`, `json-repair`
- **Sincronización en la nube:** `google-api-python-client`, `google-auth-oauthlib` (Google Drive API v3)
- **Frontend:** JavaScript modular (`static/js/`), HTML5, Tailwind CSS CLI (`3.4`) y bibliotecas locales incluidas en `static/vendor/` (KaTeX, Marked, DOMPurify y tipografía Inter) para funcionar sin depender de CDNs
- **Pruebas automatizadas:** `pytest` + `unittest` (arnés offline con bloqueo de red) y `node:test` para interfaz

---

## Arquitectura general

```text
WhisperDnD/
├── main.py                      # Arranque local habitual (127.0.0.1:8080 y logs rotativos)
├── desktop.py                   # Entrada aislada de escritorio (separación en %LOCALAPPDATA%)
├── src/
│   ├── runtime_paths.py         # Resolución determinista de rutas (desarrollo vs. perfil escritorio)
│   ├── api/
│   │   ├── server.py            # Aplicación FastAPI, middlewares, salud y flujos principales
│   │   ├── request_security.py  # Validación de Host/Origin/Sec-Fetch-Site y cabeceras no-store
│   │   ├── support_report.py    # Exportador sanitizado de historial de errores de soporte
│   │   └── routers/             # Endpoints modulares: audio, transcription, academic, campaigns, drive
│   ├── transcription/           # faster-whisper local, Groq, grabadora dual, gate y métricas WER/CER
│   ├── summarizer/              # Cliente Gemini, prompts, formatos de documento y diagnósticos
│   ├── storage/                 # CampaignManager, revisión de canon, Drive sync y control de cuotas
│   └── exporters/               # Generadores estructurados de Markdown (.md) y Word (.docx)
├── static/                      # SPA frontend (index.html, canon-review.html, JS modular y vendor local)
├── scripts/                     # Ejecutor offline de tests, smoke test de escritorio y build CSS
└── tests/                       # Suite backend en pytest y suite frontend en tests/frontend/
```

---

## Instalación y ejecución desde código

### Requisitos previos
- **Python 3.11** (comprobado actualmente con Python 3.11.9 en Windows).
- **FFmpeg y `ffprobe`** disponibles en `PATH` (necesarios para conversión de formatos, importaciones y segmentación).
- **Node.js 18+** (opcional para usar la aplicación; necesario únicamente para ejecutar las pruebas frontend o recompilar estilos CSS).

### 1. Clonar el repositorio y crear el entorno virtual

```powershell
git clone https://github.com/roymc2010-debug/WhisperDnD.git
cd WhisperDnD

py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 2. Configurar variables de entorno o claves de API

Copia `.env.example` a `.env` o ingresa tus claves directamente desde la sección **Ajustes** de la interfaz (donde se guardan en el almacenamiento local del navegador para el origen activo):

```env
# Opcionales en .env si se configuran desde Ajustes en la interfaz
GEMINI_API_KEY=tu_api_key_gemini
GROQ_API_KEY=tu_api_key_groq

# Acceso local por defecto; exponer en red/túnel exige configuración explícita
WHISPER_HOST=127.0.0.1
WHISPER_TRUSTED_HOSTS=
WHISPER_ALLOWED_ORIGINS=

# Configuración de faster-whisper local
WHISPER_MODEL_SIZE=base
WHISPER_DEVICE=auto
WHISPER_COMPUTE_TYPE=int8

# Modelo Gemini predeterminado
GEMINI_MODEL=gemini-2.5-flash
PORT=8080
```

| Servicio | Función | ¿Requerido? |
| :--- | :--- | :--- |
| **Google Gemini** | Generación de apuntes, resúmenes de reunión y crónicas | Sí, para generación documental con IA ([Google AI Studio](https://aistudio.google.com/apikey)) |
| **Groq** | Transcripción remota con Whisper | Opcional si se elige `faster-whisper` local ([Groq Console](https://console.groq.com/keys)) |
| **Google Drive** | Sincronización y respaldo opcional (`drive.file`) | Opcional; requiere autorización OAuth 2.0, no una clave pegada |

### 3. Iniciar la aplicación

- **Ejecución habitual de desarrollo:**
  ```powershell
  .\.venv\Scripts\python.exe main.py
  ```
  Se abrirá en `http://localhost:8080` (o mediante `iniciar_whisper_dnd.bat` en Windows).
- **Prueba aislada previa al instalador `.exe`:**
  Ejecuta `comprobar_antes_del_exe.bat` (verificación sin servidor) o `probar_antes_del_exe.bat` para iniciar `desktop.py` en `http://localhost:8082` usando un perfil separado en `%LOCALAPPDATA%\WhisperDnD-Pruebas`, sin mezclar campañas de desarrollo ni leer `.env`.

---

## Ejecución de pruebas automatizadas

Las pruebas automatizadas utilizan directorios temporales aislados y bloquean las conexiones de red salientes para evitar consumo accidental de APIs o cambios sobre datos del usuario:

1. **Suite Backend (con red bloqueada):**
   ```powershell
   .\.venv\Scripts\python.exe -X utf8 scripts/run_offline_tests.py -q
   ```
2. **Suite Frontend (módulos y DOM):**
   ```powershell
   node --test tests/frontend/*.test.cjs
   ```
3. **Verificación de arranque real (*Smoke Test* de escritorio):**
   ```powershell
   .\.venv\Scripts\python.exe -X utf8 scripts/verify_desktop_smoke.py
   ```
   *(Inicia un proceso real con perfil temporal vacío, comprueba HTML, reporte de errores, rechazo de `Host`/`Origin` externos, reutilización de instancia y cierre limpio).*

---

## Índice de documentación adicional

- **Diseño y flujos:** [Especificación Work & Study](docs/design/WORK_STUDY.md) · [Notas de Diseño](docs/design/DESIGN.md) · [Guía D&D](docs/design/GUIA_DND.md)
- **Registros de decisiones de arquitectura (ADR):** [0001 Segmentos de grabación](docs/adr/0001-recording-parts.md) · [0002 Sincronización incremental en Drive](docs/adr/0002-incremental-drive-sync.md) · [0003 Revisión del canon generado](docs/adr/0003-review-generated-canon.md) · [0004 Distribución instalable en Windows](docs/adr/0004-windows-installable-distribution.md)
- **Guías técnicas y de prueba:** [Guía de prueba manual antes del EXE](docs/prueba-manual-antes-del-exe.md) · [Preparación OAuth Drive para escritorio](docs/drive-desktop-distribution.md) · [Hoja de ruta Windows](docs/windows-release-roadmap.md) · [Protecciones inmediatas de seguridad](docs/reviews/security-immediate-hardening-20261112.md)
- **Avisos legales y privacidad:** [PRIVACY.md](PRIVACY.md) · [TERMS.md](TERMS.md) · [CONTRIBUTING.md](CONTRIBUTING.md) · [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)

---

## Estado actual y limitaciones conocidas

El proyecto ha sido desarrollado de forma iterativa con apoyo de herramientas de inteligencia artificial y se encuentra en **evaluación privada de escritorio**:

- **Diseño local monousuario:** `RequestSecurityMiddleware` protege al navegador local frente a orígenes y cabeceras `Host` externas, pero **no equivale a un sistema de autenticación multiusuario**; no debe exponerse como servicio web público sin añadir autenticación y aislamiento por cuenta.
- **Revisión de salidas de IA:** Tanto las transcripciones automáticas como los apuntes, minutas y crónicas generados por modelos de lenguaje pueden contener omisiones o atribuciones imprecisas y deben revisarse antes de utilizarse como registro definitivo.
- **Protección de credenciales e instalador:** El cifrado nativo en Windows para archivos locales de autorización OAuth y claves del navegador, así como el empaquetado reproducible en un instalador `.exe` con dependencias nativas incluidas (`FFmpeg`), continúan pendientes en la hoja de ruta.
- **Compatibilidad de captura:** La captura de audio por proceso/sistema depende de Windows WASAPI y dispositivos compatibles; macOS y Linux no son plataformas certificadas para el futuro instalador de escritorio.

---

## Licencia

WhisperDnD utiliza una **Licencia de Evaluación Privada** ([LICENSE](LICENSE)), complementada por [TERMS.md](TERMS.md), [PRIVACY.md](PRIVACY.md) y [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). El código fuente es visible públicamente en GitHub para consulta técnica y revisión de portafolio; no se concede permiso de venta, redistribución ni explotación comercial sin autorización expresa. Los componentes de terceros conservan sus propias licencias.
