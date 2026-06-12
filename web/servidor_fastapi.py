"""
Servidor FastAPI — Smart Attendance Plus
Endpoints REST + WebSocket para notificaciones en tiempo real.
"""
import asyncio
import cv2
import json
import logging
import os
import sys
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

import numpy as np
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, Body
from fastapi.responses import HTMLResponse, StreamingResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

# ---- Asegurar importación de módulos del proyecto ----
BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from modulos.utils.base_datos import GestorBD
from modulos.asistencia.procesador_asistencia import ProcesadorAsistencia
from modulos.asistencia.registrador_estudiantes import RegistradorEstudiantes
from modulos.objetos.estadisticas_objetos import EstadisticasObjetos
from modulos.reportes.generador_reportes import GeneradorReportes

log = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

# ---------------------------------------------------------------------------
app = FastAPI(title="Smart Attendance Plus", version="2.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"],
                   allow_headers=["*"])

# Servir archivos estáticos
_static_dir = str(BASE_DIR / "web" / "static")
if Path(_static_dir).exists():
    app.mount("/static", StaticFiles(directory=_static_dir), name="static")

# ---- Estado global ----
BD_PATH = str(BASE_DIR / "attendance.db")

gestor_bd   = GestorBD(BD_PATH)
procesador  = ProcesadorAsistencia(
    gestor_bd=gestor_bd,
    modelos_dir=str(BASE_DIR / "modelos_entrenados"))
registrador = RegistradorEstudiantes(
    datos_dir=str(BASE_DIR / "datos_rostros"),
    modelos_dir=str(BASE_DIR / "modelos_entrenados"),
    gestor_bd=gestor_bd)
estadisticas = EstadisticasObjetos(gestor_bd)
reportes     = GeneradorReportes(gestor_bd, estadisticas,
                                  reportes_dir=str(BASE_DIR / "reportes"))

# WebSocket clients
ws_clientes: list[WebSocket] = []

# Registrar callback de alertas → WebSocket
def _push_alerta(alerta: dict):
    msg = json.dumps({"tipo": "alerta", "datos": alerta})
    for ws in list(ws_clientes):
        asyncio.run_coroutine_threadsafe(_send_ws(ws, msg),
                                         asyncio.get_event_loop())

async def _send_ws(ws: WebSocket, msg: str):
    try:
        await ws.send_text(msg)
    except Exception:
        pass

procesador.alertas.on_alerta(_push_alerta)

# Cámara
_cam      = None
_cam_lock = threading.Lock()


def _get_cam():
    global _cam
    with _cam_lock:
        if _cam is None or not _cam.isOpened():
            _cam = cv2.VideoCapture(0)
            _cam.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            _cam.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
    return _cam


def _generar_stream():
    """Generador MJPEG con anotaciones en tiempo real."""
    while True:
        cam   = _get_cam()
        ok, f = cam.read()
        if not ok:
            time.sleep(0.05)
            continue

        frame_out, _ = procesador.procesar_frame(f)
        _, buf = cv2.imencode(".jpg", frame_out, [cv2.IMWRITE_JPEG_QUALITY, 80])
        yield (b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" +
               buf.tobytes() + b"\r\n")


# ---------------------------------------------------------------------------
# ---- Rutas ----
@app.get("/", response_class=HTMLResponse)
async def raiz():
    tpl = BASE_DIR / "web" / "templates" / "index.html"
    return HTMLResponse(tpl.read_text(encoding="utf-8"))


@app.get("/api/video")
async def video():
    return StreamingResponse(_generar_stream(),
                              media_type="multipart/x-mixed-replace; boundary=frame")


@app.get("/api/estado")
async def estado():
    sesion = gestor_bd.sesion_activa()
    det    = procesador.obtener_estado()
    stats  = gestor_bd.estadisticas_globales()
    return {
        "sesion":        sesion,
        "fps":           procesador.fps_actual,
        "personas_vistas": len(det),
        "alertas_activas": len(procesador.obtener_alertas_activas()),
        "estadisticas":  stats,
        "personas_conocidas": procesador.personas_conocidas(),
        "yolo_activo":   procesador.detector is not None,
        "fr_activo":     procesador.fr is not None and len(procesador.encodings) > 0,
    }


@app.get("/api/detecciones")
async def detecciones():
    return procesador.obtener_estado()


@app.get("/api/alertas-activas")
async def alertas_activas():
    sesion = gestor_bd.sesion_activa()
    sid    = sesion["id"] if sesion else None
    return gestor_bd.alertas_activas(sid)


@app.get("/api/objetos-detectados")
async def objetos_detectados():
    sesion = gestor_bd.sesion_activa()
    if not sesion:
        return []
    return estadisticas.objetos_mas_comunes(sesion["id"], top=20)


@app.get("/api/estadisticas-comportamiento")
async def estadisticas_comportamiento():
    sesion = gestor_bd.sesion_activa()
    if not sesion:
        return {}
    return estadisticas.resumen_sesion(sesion["id"])


@app.get("/api/estudiante/{nombre}/analisis")
async def analisis_estudiante(nombre: str):
    sesion = gestor_bd.sesion_activa()
    if not sesion:
        raise HTTPException(404, "Sin sesión activa")
    comps = gestor_bd.comportamiento_sesion(sesion["id"])
    for c in comps:
        if c["estudiante"].lower() == nombre.lower():
            return c
    raise HTTPException(404, f"Estudiante '{nombre}' sin datos en sesión actual")


@app.get("/api/asistencia")
async def asistencia():
    sesion = gestor_bd.sesion_activa()
    if not sesion:
        return []
    return gestor_bd.asistencia_sesion(sesion["id"])


# ---- Modelos Pydantic ----
class SesionBody(BaseModel):
    materia: str = "Clase General"

class AlertaResolverBody(BaseModel):
    alerta_id: int

class EstudianteBody(BaseModel):
    nombre: str

class ReporteBody(BaseModel):
    tipo: str = "pdf"   # pdf | csv_asistencia | csv_comportamiento | txt


@app.post("/api/sesion/iniciar")
async def iniciar_sesion(body: SesionBody = SesionBody()):
    sid = gestor_bd.abrir_sesion(body.materia)
    procesador.set_sesion(sid)
    log.info(f"Sesión {sid} iniciada: {body.materia}")
    return {"ok": True, "sesion_id": sid, "materia": body.materia}


@app.post("/api/sesion/cerrar")
async def cerrar_sesion():
    sesion = gestor_bd.sesion_activa()
    if not sesion:
        return {"ok": False, "msg": "Sin sesión activa"}
    gestor_bd.cerrar_sesion(sesion["id"])
    return {"ok": True, "sesion_id": sesion["id"]}


@app.post("/api/resolver-alerta")
async def resolver_alerta(body: AlertaResolverBody):
    procesador.resolver_alerta(body.alerta_id)
    return {"ok": True}


@app.post("/api/recargar-encodings")
async def recargar_encodings():
    procesador.recargar_encodings()
    return {"ok": True, "personas": procesador.personas_conocidas()}


@app.get("/api/estudiantes")
async def listar_estudiantes():
    return gestor_bd.listar_estudiantes()


@app.get("/api/distraccion/en-vivo")
async def distraccion_en_vivo():
    """Datos de distracción actuales de todos los estudiantes visibles."""
    return procesador.obtener_distraccion_en_vivo()


@app.get("/api/distraccion/historial/{nombre}")
async def historial_distraccion(nombre: str):
    """Historial de snapshots de distracción de un estudiante en la sesión activa."""
    sesion = gestor_bd.sesion_activa()
    if not sesion:
        raise HTTPException(404, "Sin sesión activa")
    sid     = sesion["id"]
    todos   = gestor_bd.obtener_distraccion_sesion(sid)
    propios = [r for r in todos if r["nombre"].lower() == nombre.lower()]
    if not propios:
        return {"nombre": nombre, "registros": [], "score_promedio": 0}
    scores = [r["score"] for r in propios]
    return {
        "nombre":          nombre,
        "score_promedio":  round(sum(scores) / len(scores), 1),
        "score_maximo":    max(scores),
        "tiempo_celular":  propios[-1]["tiempo_cel"] if propios else 0,
        "frecuencia":      propios[-1]["frecuencia"] if propios else 0,
        "registros":       propios[-50:],   # últimos 50
    }


@app.get("/api/distraccion/estadisticas")
async def estadisticas_distraccion():
    """Estadísticas de distracción agregadas por estudiante en la sesión activa."""
    sesion = gestor_bd.sesion_activa()
    if not sesion:
        return {"estudiantes": [], "score_promedio_clase": 0}
    return gestor_bd.estadisticas_distraccion_sesion(sesion["id"])


@app.post("/api/reporte")
async def generar_reporte(body: ReporteBody = ReporteBody()):
    sesion = gestor_bd.sesion_activa()
    sid    = sesion["id"] if sesion else 1
    ruta   = ""
    if body.tipo == "pdf":
        ruta = reportes.reporte_pdf_sesion(sid)
    elif body.tipo == "csv_asistencia":
        ruta = reportes.reporte_asistencia_csv(sid)
    elif body.tipo == "csv_comportamiento":
        ruta = reportes.reporte_comportamiento_csv(sid)
    elif body.tipo == "txt":
        ruta = reportes.reporte_ejecutivo_txt(sid)

    if ruta:
        return {"ok": True, "ruta": ruta}
    return {"ok": False, "msg": "Error generando reporte"}


# ---- WebSocket ----
@app.websocket("/ws/alertas")
async def ws_alertas(websocket: WebSocket):
    await websocket.accept()
    ws_clientes.append(websocket)
    log.info(f"WebSocket conectado. Total: {len(ws_clientes)}")
    try:
        while True:
            await asyncio.sleep(30)   # keepalive
            await websocket.send_text(json.dumps({"tipo": "ping"}))
    except WebSocketDisconnect:
        pass
    finally:
        if websocket in ws_clientes:
            ws_clientes.remove(websocket)
        log.info(f"WebSocket desconectado. Total: {len(ws_clientes)}")


# ---- WebSocket distracción ----
@app.websocket("/ws/distraccion")
async def ws_distraccion(websocket: WebSocket):
    """Envía datos de distracción cada 0.8 s a clientes conectados."""
    await websocket.accept()
    try:
        while True:
            datos = procesador.obtener_distraccion_en_vivo()
            await websocket.send_text(json.dumps(datos))
            await asyncio.sleep(0.8)
    except WebSocketDisconnect:
        pass
    except Exception:
        pass


# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import uvicorn
    uvicorn.run("web.servidor_fastapi:app", host="0.0.0.0", port=8001,
                reload=False, log_level="info")
