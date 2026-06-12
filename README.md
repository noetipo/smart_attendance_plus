# Smart Attendance Plus

Sistema de asistencia y monitoreo educativo en tiempo real usando visión artificial. Detecta personas con YOLOv8, identifica estudiantes por reconocimiento facial y analiza el nivel de distracción (uso de celular, postura corporal, tiempo acumulado).

## Características

- **Reconocimiento facial** — identifica estudiantes registrados con `face_recognition` (embeddings ResNet-34, 128-D)
- **Detección de objetos** — YOLOv8n detecta personas, celulares y otros objetos en el salón
- **Score de distracción 0–100** — combina celular en uso (45 pts), postura MediaPipe (30 pts), tiempo acumulado (15 pts) y frecuencia de eventos (10 pts)
- **Alertas en tiempo real** — WebSocket push al dashboard cuando un estudiante supera umbrales
- **Reportes** — PDF (ReportLab), CSV de asistencia, CSV de comportamiento y resumen ejecutivo TXT
- **Dashboard web** — 3 tabs: En Vivo (video MJPEG + detecciones), Distracción, Reportes

## Estructura del proyecto

```
smart_attendance_plus/
├── modulos/
│   ├── asistencia/
│   │   ├── procesador_asistencia.py   # Pipeline central
│   │   └── registrador_estudiantes.py # Captura fotos y genera encodings
│   ├── distraccion/
│   │   ├── detector_celular.py        # Posición del celular (YOLO)
│   │   ├── detector_postura.py        # Postura corporal (MediaPipe)
│   │   ├── analizador_distraccion.py  # Score combinado 0-100
│   │   ├── rastreador_tiempo.py       # Tiempo acumulado con celular
│   │   └── alertas_distraccion.py     # Alertas con cooldown
│   ├── objetos/
│   │   ├── detector_objetos.py        # Wrapper YOLOv8
│   │   ├── analizador_comportamiento.py
│   │   ├── estadisticas_objetos.py
│   │   └── gestor_alertas.py
│   ├── reportes/
│   │   └── generador_reportes.py      # PDF, CSV, TXT
│   └── utils/
│       └── base_datos.py              # SQLite con SQLAlchemy
├── web/
│   ├── servidor_fastapi.py            # FastAPI, puerto 8001
│   ├── templates/index.html
│   └── static/css/ + static/js/
├── datos_rostros/                     # Fotos por estudiante (creado en uso)
├── modelos_entrenados/                # encodings.pkl (creado al registrar)
├── reportes/                          # Reportes generados
├── yolov8n.pt                         # Modelo YOLO pre-descargado
├── attendance.db                      # SQLite
└── tests/
```

## Requisitos

- Python 3.9
- Cámara web
- macOS / Linux (Windows requiere ajuste en `face_recognition`)

### Dependencias principales

| Paquete | Uso |
|---|---|
| `ultralytics` | YOLOv8 detección de objetos |
| `face-recognition` | Embeddings faciales (requiere `dlib`) |
| `opencv-python` | Captura de cámara y anotaciones |
| `fastapi` + `uvicorn` | Servidor web |
| `sqlalchemy` | Base de datos SQLite |
| `reportlab` | Generación de PDFs |
| `pandas` | Exportación CSV |
| `mediapipe` | Detección de postura (opcional) |

## Instalación

### 1. Entorno virtual

`python3.9` no está en el PATH por defecto en macOS. Hay dos opciones:

**Opción A — Usar el venv existente** (recomendado, ya tiene Python 3.9.6):

```bash
source /Users/noe/Documents/ProyectosVisionArtificial/proyecto_asistencia/.venv/bin/activate
```

**Opción B — Crear un venv nuevo con pyenv**:

```bash
pyenv install 3.9.6
pyenv local 3.9.6          # crea .python-version en el directorio actual
python -m venv .venv
source .venv/bin/activate
```

### 2. Instalar dependencias

```bash
pip install -r requirements.txt
```

> `dlib` (dependencia de `face-recognition`) puede tardar en compilar. En macOS con Homebrew:
> ```bash
> brew install cmake
> pip install dlib
> ```

## Registrar estudiantes

Antes de iniciar el sistema, registra los estudiantes con su cámara:

```bash
cd smart_attendance_plus
python - <<'EOF'
from modulos.asistencia.registrador_estudiantes import RegistradorEstudiantes
r = RegistradorEstudiantes()
r.registrar_por_camara("Nombre Apellido")   # captura 20 fotos con webcam
EOF
```

Se abrirá una ventana: mira la cámara y presiona **ESPACIO** para capturar cada foto (necesitas 20). Los encodings se generan automáticamente al terminar.

Para regenerar encodings manualmente (si ya tienes fotos en `datos_rostros/`):

```bash
python - <<'EOF'
from modulos.asistencia.registrador_estudiantes import RegistradorEstudiantes
r = RegistradorEstudiantes()
r.generar_encodings()
EOF
```

## Ejecutar el servidor

```bash
cd smart_attendance_plus
python web/servidor_fastapi.py
```

Abre `http://localhost:8001` en el navegador.

## Usar el dashboard

1. Escribe el nombre de la materia en el campo de texto
2. Pulsa **▶ Iniciar Sesión** — el sistema empieza a detectar y registrar asistencia
3. Tab **En Vivo**: video con bounding boxes, nombres y score de distracción
4. Tab **Distracción**: datos en tiempo real por estudiante vía WebSocket
5. Tab **Reportes**: genera PDF, CSV de asistencia, CSV de comportamiento o resumen TXT
6. Pulsa **■ Cerrar Sesión** al terminar

## API REST

| Método | Ruta | Descripción |
|---|---|---|
| `POST` | `/api/sesion/iniciar` | Inicia sesión `{"materia": "..."}` |
| `POST` | `/api/sesion/cerrar` | Cierra sesión activa |
| `GET` | `/api/video` | Stream MJPEG de la cámara con anotaciones |
| `GET` | `/api/estado` | Estado global: FPS, alertas, estadísticas |
| `GET` | `/api/asistencia` | Lista de asistencia de la sesión activa |
| `GET` | `/api/detecciones` | Detecciones actuales por estudiante |
| `GET` | `/api/alertas-activas` | Alertas sin resolver |
| `GET` | `/api/distraccion/en-vivo` | Score de distracción por estudiante |
| `GET` | `/api/distraccion/historial/{nombre}` | Historial de snapshots de un estudiante |
| `GET` | `/api/distraccion/estadisticas` | Estadísticas agregadas de la sesión |
| `POST` | `/api/reporte` | Genera reporte `{"tipo": "pdf"/"csv_asistencia"/"csv_comportamiento"/"txt"}` |
| `POST` | `/api/recargar-encodings` | Recarga encodings faciales sin reiniciar |

## WebSockets

| Ruta | Datos |
|---|---|
| `ws://localhost:8001/ws/alertas` | Alertas en tiempo real (push cuando se generan) |
| `ws://localhost:8001/ws/distraccion` | Score de distracción cada 0.8 s por estudiante |

## Score de distracción

```
Score (0-100) = celular_en_uso(45) + postura(30) + tiempo_acumulado(15) + frecuencia(10)
```

| Score | Nivel | Acción recomendada |
|---|---|---|
| 0–19 | Muy concentrado | — |
| 20–39 | Concentrado | — |
| 40–59 | Ligeramente distraído | Monitorear |
| 60–79 | Distraído | Llamar la atención |
| 80–100 | Muy distraído | Intervenir inmediatamente |

## Ejecutar tests

```bash
cd smart_attendance_plus
pytest
```

## Notas

- Si `mediapipe` no está instalado, el sistema funciona igual pero sin análisis de postura (los 30 puntos de postura no se calculan).
- El modelo `yolov8n.pt` ya está incluido en el repositorio. Si no existe, `ultralytics` lo descarga automáticamente al primer uso.
- La base de datos `attendance.db` se crea automáticamente en el primer arranque.
- Los reportes se guardan en la carpeta `reportes/`.
