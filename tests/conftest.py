"""
Fixtures compartidos para todos los tests.
"""
import os
import sys
import tempfile
import pytest

# Asegurar que el root del proyecto está en el path
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


@pytest.fixture
def bd_temporal():
    """Base de datos SQLite en archivo temporal, se elimina al terminar el test."""
    from modulos.utils.base_datos import GestorBD
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        path = f.name
    bd = GestorBD(path)
    yield bd
    try:
        os.unlink(path)
    except FileNotFoundError:
        pass


@pytest.fixture
def sesion_activa(bd_temporal):
    """BD con una sesión abierta lista para usar."""
    sid = bd_temporal.abrir_sesion("Matematicas")
    return bd_temporal, sid


@pytest.fixture
def estudiante_registrado(sesion_activa):
    """BD con sesión + un estudiante registrado."""
    bd, sid = sesion_activa
    bd.registrar_estudiante("Maria", "/fotos/maria")
    bd.registrar_estudiante("Carlos", "/fotos/carlos")
    return bd, sid


@pytest.fixture
def frame_vacio():
    """Frame negro 640×480 para tests de visión."""
    import numpy as np
    return np.zeros((480, 640, 3), dtype="uint8")


@pytest.fixture
def frame_con_color():
    """Frame gris 640×480."""
    import numpy as np
    return (np.ones((480, 640, 3), dtype="uint8") * 128)


@pytest.fixture
def bbox_persona():
    """BBox de persona representativo (x1, y1, x2, y2)."""
    return (100, 50, 300, 450)


@pytest.fixture
def objetos_sin_celular():
    return [
        {"clase": "mochila", "confianza": 0.85, "centroide": (150, 300), "bbox": (130, 260, 170, 340)},
        {"clase": "libro",   "confianza": 0.70, "centroide": (200, 350), "bbox": (180, 320, 220, 380)},
    ]


@pytest.fixture
def objetos_con_celular_en_uso(bbox_persona):
    """Celular muy cerca de la cabeza → debe clasificarse como en uso."""
    px1, py1, px2, py2 = bbox_persona
    cab_cx = (px1 + px2) // 2   # 200
    cab_cy = py1 + int((py2 - py1) * 0.12)  # 50 + 48 = 98
    # Celular a 50px de la cabeza → < DIST_EN_USO (130)
    cel_cx = cab_cx + 40
    cel_cy = cab_cy + 30
    return [
        {"clase": "celular", "confianza": 0.91,
         "centroide": (cel_cx, cel_cy),
         "bbox": (cel_cx-15, cel_cy-25, cel_cx+15, cel_cy+25)},
    ]


@pytest.fixture
def objetos_con_celular_visible(bbox_persona):
    """Celular lejos de la cabeza → visible pero no en uso."""
    return [
        {"clase": "celular", "confianza": 0.75,
         "centroide": (400, 400),
         "bbox": (380, 380, 420, 420)},
    ]
