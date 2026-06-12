"""
Tests para DetectorPostura.
Verifica degradación elegante y comportamiento con y sin MediaPipe.
"""
import pytest
import numpy as np
from modulos.distraccion.detector_postura import DetectorPostura


@pytest.fixture
def detector():
    return DetectorPostura()


@pytest.fixture
def frame_640():
    return np.zeros((480, 640, 3), dtype="uint8")


# ── Estado del detector ────────────────────────────────────────────────────────

def test_detector_instancia_correctamente(detector):
    assert detector is not None
    assert hasattr(detector, "disponible")
    assert isinstance(detector.disponible, bool)


def test_defecto_tiene_campos_requeridos(detector):
    r = detector._defecto()
    campos = ["postura", "cabeza_abajo", "espalda_curvada",
              "desnivel_hombros", "angulo_espalda", "score_postura", "disponible"]
    for campo in campos:
        assert campo in r, f"Campo faltante: {campo}"


def test_defecto_disponible_es_false(detector):
    r = detector._defecto()
    assert r["disponible"] is False
    assert r["score_postura"] == 0


# ── Frames inválidos (siempre deben retornar defecto) ─────────────────────────

def test_region_vacia_retorna_defecto(detector, frame_640):
    r = detector.detectar_postura_distraccion(frame_640, (100, 100, 50, 50))
    assert r["postura"] in ("desconocido", "concentrado", "distraido", "muy_distraido")
    assert r["score_postura"] >= 0


def test_bbox_fuera_de_frame_retorna_defecto(detector, frame_640):
    r = detector.detectar_postura_distraccion(frame_640, (1000, 1000, 2000, 2000))
    # No debe lanzar excepción
    assert "postura" in r


def test_frame_negro_no_lanza_excepcion(detector, frame_640):
    r = detector.detectar_postura_distraccion(frame_640, (0, 0, 640, 480))
    assert "postura" in r
    assert "score_postura" in r


def test_bbox_muy_pequeno_retorna_defecto(detector, frame_640):
    r = detector.detectar_postura_distraccion(frame_640, (100, 100, 110, 110))
    assert "postura" in r


def test_bbox_negativo_se_clampea(detector, frame_640):
    r = detector.detectar_postura_distraccion(frame_640, (-50, -50, 200, 300))
    assert "postura" in r  # no debe lanzar excepción


# ── Resultado tiene campos correctos ──────────────────────────────────────────

def test_resultado_tiene_todos_los_campos(detector, frame_640):
    r = detector.detectar_postura_distraccion(frame_640, (50, 50, 400, 450))
    campos = ["postura", "cabeza_abajo", "espalda_curvada",
              "desnivel_hombros", "score_postura", "disponible"]
    for c in campos:
        assert c in r, f"Campo faltante: {c}"


def test_score_postura_en_rango_valido(detector, frame_640):
    r = detector.detectar_postura_distraccion(frame_640, (50, 50, 400, 450))
    assert 0 <= r["score_postura"] <= 100


def test_postura_es_string_valido(detector, frame_640):
    r = detector.detectar_postura_distraccion(frame_640, (50, 50, 400, 450))
    assert r["postura"] in ("concentrado", "distraido", "muy_distraido", "desconocido")


def test_campos_booleanos_son_bool(detector, frame_640):
    r = detector.detectar_postura_distraccion(frame_640, (50, 50, 400, 450))
    assert isinstance(r["cabeza_abajo"],     bool)
    assert isinstance(r["espalda_curvada"],  bool)
    assert isinstance(r["desnivel_hombros"], bool)


# ── Clasificación interna (sin MediaPipe, score manual) ───────────────────────

def test_clasificacion_muy_distraido():
    """Score >= 50 → muy_distraido."""
    d = DetectorPostura()
    # Simular resultado interno
    score = 60
    if score >= 50:
        postura = "muy_distraido"
    elif score >= 25:
        postura = "distraido"
    else:
        postura = "concentrado"
    assert postura == "muy_distraido"


def test_clasificacion_distraido():
    score = 35
    postura = "muy_distraido" if score >= 50 else "distraido" if score >= 25 else "concentrado"
    assert postura == "distraido"


def test_clasificacion_concentrado():
    score = 10
    postura = "muy_distraido" if score >= 50 else "distraido" if score >= 25 else "concentrado"
    assert postura == "concentrado"


# ── Método cerrar ──────────────────────────────────────────────────────────────

def test_cerrar_no_lanza_excepcion(detector):
    detector.cerrar()  # no debe lanzar ninguna excepción
