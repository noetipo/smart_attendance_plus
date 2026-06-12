"""
Tests para AlertasDistraccion.
Verifica la generación de alertas y el sistema de cooldown.
"""
import time
import pytest
from unittest.mock import MagicMock, call
from modulos.distraccion.alertas_distraccion import AlertasDistraccion


@pytest.fixture
def alertas():
    return AlertasDistraccion(gestor_alertas=None)


@pytest.fixture
def alertas_con_gestor():
    gestor = MagicMock()
    return AlertasDistraccion(gestor_alertas=gestor), gestor


def dist_alta(score=80):
    return {"score_distraccion": score, "nivel": "muy_distraido",
            "principal_factor": "CELULAR_EN_USO"}


def dist_media(score=60):
    return {"score_distraccion": score, "nivel": "distraido",
            "principal_factor": "CELULAR_EN_MANO"}


def dist_baja(score=20):
    return {"score_distraccion": score, "nivel": "concentrado",
            "principal_factor": "ninguno"}


def stats(tiempo=0, freq=0):
    return {"tiempo_total_celular": tiempo, "frecuencia_eventos": freq,
            "porcentaje_tiempo": 0.0}


# ── Sin alertas ────────────────────────────────────────────────────────────────

def test_score_bajo_no_genera_alertas(alertas):
    r = alertas.evaluar_y_alertar("Ana", dist_baja(15), stats(0, 0))
    assert len(r) == 0


def test_score_medio_no_genera_alerta_alta(alertas):
    r = alertas.evaluar_y_alertar("Ana", dist_media(60), stats(0, 0))
    tipos = [a["tipo"] for a in r]
    assert "DISTRACCION_ALTA" not in tipos


# ── Alerta distracción alta ────────────────────────────────────────────────────

def test_score_alto_genera_alerta_alta(alertas):
    r = alertas.evaluar_y_alertar("Ana", dist_alta(80), stats(0, 0))
    assert any(a["tipo"] == "DISTRACCION_ALTA" for a in r)


def test_alerta_alta_tiene_severidad_critica(alertas):
    r = alertas.evaluar_y_alertar("Ana", dist_alta(80), stats(0, 0))
    alerta = next(a for a in r if a["tipo"] == "DISTRACCION_ALTA")
    assert alerta["severidad"] == "CRITICA"


def test_alerta_alta_tiene_descripcion_con_nombre(alertas):
    r = alertas.evaluar_y_alertar("Ana", dist_alta(80), stats(0, 0))
    alerta = next(a for a in r if a["tipo"] == "DISTRACCION_ALTA")
    assert "Ana" in alerta["descripcion"]


# ── Alerta distracción media ───────────────────────────────────────────────────

def test_score_medio_genera_alerta_media(alertas):
    r = alertas.evaluar_y_alertar("Ana", dist_media(58), stats(0, 0))
    assert any(a["tipo"] == "DISTRACCION_MEDIA" for a in r)


def test_alerta_media_severidad_correcta(alertas):
    r = alertas.evaluar_y_alertar("Ana", dist_media(58), stats(0, 0))
    alerta = next((a for a in r if a["tipo"] == "DISTRACCION_MEDIA"), None)
    assert alerta is not None
    assert alerta["severidad"] == "MEDIA"


# ── Alerta tiempo excesivo ─────────────────────────────────────────────────────

def test_tiempo_excesivo_genera_alerta(alertas):
    r = alertas.evaluar_y_alertar("Ana", dist_baja(0), stats(tiempo=400))
    assert any(a["tipo"] == "TIEMPO_CELULAR_EXCESIVO" for a in r)


def test_tiempo_bajo_no_genera_alerta(alertas):
    r = alertas.evaluar_y_alertar("Ana", dist_baja(0), stats(tiempo=200))
    tipos = [a["tipo"] for a in r]
    assert "TIEMPO_CELULAR_EXCESIVO" not in tipos


def test_alerta_tiempo_incluye_minutos(alertas):
    r = alertas.evaluar_y_alertar("Ana", dist_baja(0), stats(tiempo=600))
    alerta = next(a for a in r if a["tipo"] == "TIEMPO_CELULAR_EXCESIVO")
    assert "10m" in alerta["descripcion"]


# ── Alerta frecuencia ──────────────────────────────────────────────────────────

def test_frecuencia_alta_genera_alerta(alertas):
    r = alertas.evaluar_y_alertar("Ana", dist_baja(0), stats(freq=9))
    assert any(a["tipo"] == "DISTRACCION_FRECUENTE" for a in r)


def test_frecuencia_baja_no_genera_alerta(alertas):
    r = alertas.evaluar_y_alertar("Ana", dist_baja(0), stats(freq=5))
    tipos = [a["tipo"] for a in r]
    assert "DISTRACCION_FRECUENTE" not in tipos


# ── Alerta postura ─────────────────────────────────────────────────────────────

def test_postura_mala_genera_alerta(alertas):
    postura = {"disponible": True, "score_postura": 60, "postura": "muy_distraido",
               "cabeza_abajo": True, "espalda_curvada": True}
    r = alertas.evaluar_y_alertar("Ana", dist_baja(0), stats(), postura_data=postura)
    assert any(a["tipo"] == "POSTURA_PROLONGADA" for a in r)


def test_postura_buena_no_genera_alerta(alertas):
    postura = {"disponible": True, "score_postura": 10, "postura": "concentrado",
               "cabeza_abajo": False, "espalda_curvada": False}
    r = alertas.evaluar_y_alertar("Ana", dist_baja(0), stats(), postura_data=postura)
    tipos = [a["tipo"] for a in r]
    assert "POSTURA_PROLONGADA" not in tipos


def test_postura_no_disponible_no_genera_alerta(alertas):
    postura = {"disponible": False, "score_postura": 80}
    r = alertas.evaluar_y_alertar("Ana", dist_baja(0), stats(), postura_data=postura)
    tipos = [a["tipo"] for a in r]
    assert "POSTURA_PROLONGADA" not in tipos


# ── Sistema de cooldown ────────────────────────────────────────────────────────

def test_segunda_alerta_inmediata_bloqueada_por_cooldown(alertas):
    r1 = alertas.evaluar_y_alertar("Ana", dist_alta(80), stats())
    r2 = alertas.evaluar_y_alertar("Ana", dist_alta(80), stats())
    tipos1 = {a["tipo"] for a in r1}
    tipos2 = {a["tipo"] for a in r2}
    # La segunda evaluación no debe generar las mismas alertas
    for tipo in tipos1:
        assert tipo not in tipos2


def test_diferentes_estudiantes_no_comparten_cooldown(alertas):
    r_ana    = alertas.evaluar_y_alertar("Ana",    dist_alta(80), stats())
    r_carlos = alertas.evaluar_y_alertar("Carlos", dist_alta(80), stats())
    # Carlos debe recibir su propia alerta
    assert any(a["tipo"] == "DISTRACCION_ALTA" for a in r_carlos)


def test_cooldown_es_independiente_por_tipo(alertas):
    """La alerta de FRECUENCIA no bloquea la de TIEMPO."""
    r = alertas.evaluar_y_alertar("Ana", dist_baja(0), stats(tiempo=400, freq=9))
    tipos = {a["tipo"] for a in r}
    assert "TIEMPO_CELULAR_EXCESIVO" in tipos
    assert "DISTRACCION_FRECUENTE" in tipos


# ── Integración con gestor de alertas ─────────────────────────────────────────

def test_despacha_al_gestor_cuando_hay_alerta(alertas_con_gestor):
    alertas_obj, gestor = alertas_con_gestor
    alertas_obj.evaluar_y_alertar("Ana", dist_alta(80), stats())
    assert gestor.procesar_alertas.called


def test_sin_gestor_no_lanza_excepcion():
    a = AlertasDistraccion(gestor_alertas=None)
    r = a.evaluar_y_alertar("Ana", dist_alta(80), stats())
    assert isinstance(r, list)


def test_set_gestor_actualiza_referencia(alertas):
    gestor = MagicMock()
    alertas.set_gestor(gestor)
    alertas.evaluar_y_alertar("Ana", dist_alta(80), stats())
    assert gestor.procesar_alertas.called
