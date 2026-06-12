"""
Tests para DetectorCelular.
Verifica la clasificación de posición del celular relativa al estudiante.
"""
import pytest
import numpy as np
from modulos.distraccion.detector_celular import DetectorCelular, DIST_EN_USO, DIST_EN_MANO


@pytest.fixture
def detector():
    return DetectorCelular()


# ── Sin celular ────────────────────────────────────────────────────────────────

def test_sin_celular_retorna_false(detector, bbox_persona, objetos_sin_celular):
    r = detector.detectar_celular_y_posicion(bbox_persona, objetos_sin_celular)
    assert r["tiene_celular"] is False
    assert r["posicion"] == "sin_celular"
    assert r["confianza"] == 0.0
    assert r["bbox_celular"] is None


def test_lista_vacia_retorna_sin_celular(detector, bbox_persona):
    r = detector.detectar_celular_y_posicion(bbox_persona, [])
    assert r["tiene_celular"] is False
    assert r["posicion"] == "sin_celular"


def test_distancia_cabeza_es_infinito_sin_celular(detector, bbox_persona):
    r = detector.detectar_celular_y_posicion(bbox_persona, [])
    assert r["distancia_cabeza"] == float("inf")


# ── Celular en uso ─────────────────────────────────────────────────────────────

def test_celular_en_uso_detectado(detector, bbox_persona, objetos_con_celular_en_uso):
    r = detector.detectar_celular_y_posicion(bbox_persona, objetos_con_celular_en_uso)
    assert r["tiene_celular"] is True
    assert r["posicion"] == "en_mano_usando"


def test_celular_en_uso_tiene_confianza(detector, bbox_persona, objetos_con_celular_en_uso):
    r = detector.detectar_celular_y_posicion(bbox_persona, objetos_con_celular_en_uso)
    assert r["confianza"] > 0
    assert r["bbox_celular"] is not None


def test_distancia_menor_a_umbral_en_uso(detector, bbox_persona, objetos_con_celular_en_uso):
    r = detector.detectar_celular_y_posicion(bbox_persona, objetos_con_celular_en_uso)
    assert r["distancia_cabeza"] < DIST_EN_USO


# ── Celular visible ────────────────────────────────────────────────────────────

def test_celular_visible_detectado(detector, bbox_persona, objetos_con_celular_visible):
    r = detector.detectar_celular_y_posicion(bbox_persona, objetos_con_celular_visible)
    assert r["tiene_celular"] is True
    assert r["posicion"] == "visible"


def test_distancia_mayor_a_umbral_mano_visible(detector, bbox_persona, objetos_con_celular_visible):
    r = detector.detectar_celular_y_posicion(bbox_persona, objetos_con_celular_visible)
    assert r["distancia_cabeza"] > DIST_EN_MANO


# ── Celular en mano (pasivo) ───────────────────────────────────────────────────

def test_celular_en_mano_pasivo(detector, bbox_persona):
    """Celular entre DIST_EN_USO y DIST_EN_MANO → en_mano_pasivo."""
    px1, py1, px2, py2 = bbox_persona
    cab_cx = (px1 + px2) // 2
    cab_cy = py1 + int((py2 - py1) * 0.12)
    # A 180px de distancia (entre 130 y 280)
    cel_cx = cab_cx + 170
    cel_cy = cab_cy + 60
    objetos = [{"clase": "celular", "confianza": 0.80,
                "centroide": (cel_cx, cel_cy),
                "bbox": (cel_cx-10, cel_cy-20, cel_cx+10, cel_cy+20)}]
    r = detector.detectar_celular_y_posicion(bbox_persona, objetos)
    assert r["posicion"] == "en_mano_pasivo"


# ── Múltiples celulares ────────────────────────────────────────────────────────

def test_usa_celular_mas_confiable(detector, bbox_persona):
    """Con dos celulares, usa el de mayor confianza."""
    px1, py1, px2, py2 = bbox_persona
    cab_cx = (px1 + px2) // 2
    cab_cy = py1 + int((py2 - py1) * 0.12)

    objetos = [
        # Celular lejos, alta confianza
        {"clase": "celular", "confianza": 0.95,
         "centroide": (cab_cx + 300, cab_cy + 200),
         "bbox": (580, 370, 620, 400)},
        # Celular cerca, baja confianza
        {"clase": "celular", "confianza": 0.51,
         "centroide": (cab_cx + 50, cab_cy + 30),
         "bbox": (cab_cx + 35, cab_cy + 15, cab_cx + 65, cab_cy + 45)},
    ]
    r = detector.detectar_celular_y_posicion(bbox_persona, objetos)
    # Debe usar el de mayor confianza (el lejano)
    assert r["confianza"] == 0.95
    assert r["posicion"] == "visible"


# ── Configuración personalizada ────────────────────────────────────────────────

def test_umbrales_personalizados(bbox_persona):
    detector = DetectorCelular(dist_en_uso=50, dist_en_mano=150)
    px1, py1, px2, py2 = bbox_persona
    cab_cx = (px1 + px2) // 2
    cab_cy = py1 + int((py2 - py1) * 0.12)
    # A 100px, debería ser en_mano_pasivo con umbral 50
    objetos = [{"clase": "celular", "confianza": 0.8,
                "centroide": (cab_cx + 90, cab_cy + 44),
                "bbox": (cab_cx + 75, cab_cy + 30, cab_cx + 105, cab_cy + 58)}]
    r = detector.detectar_celular_y_posicion(bbox_persona, objetos)
    assert r["posicion"] == "en_mano_pasivo"


def test_ignora_objetos_no_celular(detector, bbox_persona):
    """Objetos que no son celulares no deben activar la detección."""
    objetos = [
        {"clase": "laptop", "confianza": 0.9, "centroide": (200, 120), "bbox": (170, 100, 230, 140)},
        {"clase": "mochila","confianza": 0.8, "centroide": (150, 300), "bbox": (130, 270, 170, 330)},
    ]
    r = detector.detectar_celular_y_posicion(bbox_persona, objetos)
    assert r["tiene_celular"] is False
