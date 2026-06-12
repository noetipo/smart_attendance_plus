"""
Tests de integración para los endpoints FastAPI.
Usa TestClient de Starlette sin necesidad de levantar el servidor real.
"""
import sys
import os
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from fastapi.testclient import TestClient

# Patch la cámara y el procesador antes de importar el servidor
# para que los tests corran sin hardware
import unittest.mock as mock

# Mock cv2.VideoCapture para evitar acceso a cámara real
_dummy_cam = mock.MagicMock()
_dummy_cam.isOpened.return_value = True
_dummy_cam.read.return_value = (False, None)   # sin frames

with mock.patch("cv2.VideoCapture", return_value=_dummy_cam):
    from web.servidor_fastapi import app, gestor_bd


@pytest.fixture(scope="module")
def client():
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c


# ══════════════════════════════════════════════════════════════
# GET estáticos y HTML
# ══════════════════════════════════════════════════════════════

def test_raiz_retorna_html(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]
    assert "Smart Attendance" in r.text


def test_css_disponible(client):
    r = client.get("/static/css/styles.css")
    assert r.status_code == 200


def test_js_disponible(client):
    r = client.get("/static/js/app.js")
    assert r.status_code == 200


# ══════════════════════════════════════════════════════════════
# /api/estado
# ══════════════════════════════════════════════════════════════

def test_estado_retorna_json(client):
    r = client.get("/api/estado")
    assert r.status_code == 200
    d = r.json()
    assert "fps" in d
    assert "yolo_activo" in d
    assert "fr_activo" in d


def test_estado_sin_sesion(client):
    r = client.get("/api/estado")
    assert r.status_code == 200
    # Sin sesión activa al inicio del test


# ══════════════════════════════════════════════════════════════
# /api/sesion
# ══════════════════════════════════════════════════════════════

def test_iniciar_sesion_ok(client):
    r = client.post("/api/sesion/iniciar", json={"materia": "Matematicas"})
    assert r.status_code == 200
    d = r.json()
    assert d["ok"] is True
    assert "sesion_id" in d
    assert d["materia"] == "Matematicas"


def test_iniciar_sesion_sin_materia(client):
    r = client.post("/api/sesion/iniciar", json={})
    assert r.status_code == 200
    d = r.json()
    assert d["ok"] is True
    assert d["materia"] == "Clase General"


def test_cerrar_sesion_activa(client):
    client.post("/api/sesion/iniciar", json={"materia": "Quimica"})
    r = client.post("/api/sesion/cerrar")
    assert r.status_code == 200
    d = r.json()
    assert d["ok"] is True


def test_cerrar_sesion_sin_sesion(client):
    # Cerrar dos veces; la segunda no tiene sesión activa
    client.post("/api/sesion/cerrar")
    r = client.post("/api/sesion/cerrar")
    assert r.status_code == 200
    d = r.json()
    assert d["ok"] is False


# ══════════════════════════════════════════════════════════════
# /api/asistencia
# ══════════════════════════════════════════════════════════════

def test_asistencia_sin_sesion_retorna_lista_vacia(client):
    client.post("/api/sesion/cerrar")
    r = client.get("/api/asistencia")
    assert r.status_code == 200
    assert r.json() == []


def test_asistencia_con_sesion(client):
    client.post("/api/sesion/iniciar", json={"materia": "Test"})
    r = client.get("/api/asistencia")
    assert r.status_code == 200
    assert isinstance(r.json(), list)


# ══════════════════════════════════════════════════════════════
# /api/alertas-activas
# ══════════════════════════════════════════════════════════════

def test_alertas_activas_retorna_lista(client):
    r = client.get("/api/alertas-activas")
    assert r.status_code == 200
    assert isinstance(r.json(), list)


def test_resolver_alerta_id_invalido(client):
    r = client.post("/api/resolver-alerta", json={"alerta_id": 99999})
    assert r.status_code == 200
    assert r.json()["ok"] is True


# ══════════════════════════════════════════════════════════════
# /api/estudiantes
# ══════════════════════════════════════════════════════════════

def test_listar_estudiantes_retorna_lista(client):
    r = client.get("/api/estudiantes")
    assert r.status_code == 200
    assert isinstance(r.json(), list)


# ══════════════════════════════════════════════════════════════
# /api/objetos-detectados
# ══════════════════════════════════════════════════════════════

def test_objetos_sin_sesion(client):
    client.post("/api/sesion/cerrar")
    r = client.get("/api/objetos-detectados")
    assert r.status_code == 200
    assert r.json() == []


def test_objetos_con_sesion(client):
    client.post("/api/sesion/iniciar", json={"materia": "Test"})
    r = client.get("/api/objetos-detectados")
    assert r.status_code == 200
    assert isinstance(r.json(), list)


# ══════════════════════════════════════════════════════════════
# /api/estadisticas-comportamiento
# ══════════════════════════════════════════════════════════════

def test_estadisticas_comportamiento(client):
    client.post("/api/sesion/iniciar", json={"materia": "Test"})
    r = client.get("/api/estadisticas-comportamiento")
    assert r.status_code == 200


# ══════════════════════════════════════════════════════════════
# /api/detecciones
# ══════════════════════════════════════════════════════════════

def test_detecciones_retorna_dict(client):
    r = client.get("/api/detecciones")
    assert r.status_code == 200
    assert isinstance(r.json(), dict)


# ══════════════════════════════════════════════════════════════
# /api/distraccion/
# ══════════════════════════════════════════════════════════════

def test_distraccion_en_vivo_retorna_lista(client):
    r = client.get("/api/distraccion/en-vivo")
    assert r.status_code == 200
    assert isinstance(r.json(), list)


def test_distraccion_estadisticas(client):
    client.post("/api/sesion/iniciar", json={"materia": "Test"})
    r = client.get("/api/distraccion/estadisticas")
    assert r.status_code == 200
    d = r.json()
    assert "estudiantes" in d
    assert "score_promedio_clase" in d


def test_distraccion_historial_sin_sesion(client):
    client.post("/api/sesion/cerrar")
    r = client.get("/api/distraccion/historial/Ana")
    assert r.status_code == 404


def test_distraccion_historial_con_sesion(client):
    client.post("/api/sesion/iniciar", json={"materia": "Test"})
    r = client.get("/api/distraccion/historial/Ana")
    assert r.status_code == 200
    d = r.json()
    assert "nombre" in d
    assert "registros" in d
    assert d["nombre"] == "Ana"


def test_distraccion_historial_estudiante_inexistente(client):
    client.post("/api/sesion/iniciar", json={"materia": "Test"})
    r = client.get("/api/distraccion/historial/Inexistente_XYZ")
    assert r.status_code == 200
    d = r.json()
    assert d["registros"] == []
    assert d["score_promedio"] == 0


# ══════════════════════════════════════════════════════════════
# /api/recargar-encodings
# ══════════════════════════════════════════════════════════════

def test_recargar_encodings(client):
    r = client.post("/api/recargar-encodings")
    assert r.status_code == 200
    d = r.json()
    assert d["ok"] is True
    assert "personas" in d


# ══════════════════════════════════════════════════════════════
# /api/reporte
# ══════════════════════════════════════════════════════════════

def test_reporte_txt_se_genera(client):
    client.post("/api/sesion/iniciar", json={"materia": "Test"})
    r = client.post("/api/reporte", json={"tipo": "txt"})
    assert r.status_code == 200


def test_reporte_csv_asistencia(client):
    client.post("/api/sesion/iniciar", json={"materia": "Test"})
    r = client.post("/api/reporte", json={"tipo": "csv_asistencia"})
    assert r.status_code == 200


# ══════════════════════════════════════════════════════════════
# /api/estudiante/{nombre}/analisis
# ══════════════════════════════════════════════════════════════

def test_analisis_estudiante_sin_sesion(client):
    client.post("/api/sesion/cerrar")
    r = client.get("/api/estudiante/Ana/analisis")
    assert r.status_code == 404


def test_analisis_estudiante_no_en_sesion(client):
    client.post("/api/sesion/iniciar", json={"materia": "Test"})
    r = client.get("/api/estudiante/NoExiste_XYZ/analisis")
    assert r.status_code == 404
