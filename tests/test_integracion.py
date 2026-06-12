"""
Tests de integración del pipeline completo.
Verifica que los módulos de distracción funcionen correctamente juntos
y con el procesador de asistencia (sin hardware real).
"""
import numpy as np
import pytest
from unittest.mock import MagicMock, patch

from modulos.distraccion.detector_celular import DetectorCelular
from modulos.distraccion.detector_postura import DetectorPostura
from modulos.distraccion.analizador_distraccion import AnalizadorDistraccion
from modulos.distraccion.rastreador_tiempo import RastreadorTiempoDistraccion
from modulos.distraccion.alertas_distraccion import AlertasDistraccion


# ── Fixtures ───────────────────────────────────────────────────────────────────

@pytest.fixture
def pipeline():
    """Pipeline completo de detección de distracción."""
    return {
        "celular":    DetectorCelular(),
        "postura":    DetectorPostura(),
        "analizador": AnalizadorDistraccion(),
        "rastreador": RastreadorTiempoDistraccion(),
        "alertas":    AlertasDistraccion(),
    }


@pytest.fixture
def frame_negro():
    return np.zeros((480, 640, 3), dtype="uint8")


@pytest.fixture
def persona_bbox():
    return (100, 50, 300, 450)


def make_celular_cerca(bbox):
    """Genera objeto celular cerca de la cabeza del estudiante."""
    px1, py1, px2, py2 = bbox
    cx = (px1 + px2) // 2 + 30
    cy = py1 + int((py2 - py1) * 0.12) + 20
    return [{"clase": "celular", "confianza": 0.92,
             "centroide": (cx, cy),
             "bbox": (cx-15, cy-25, cx+15, cy+25)}]


def make_celular_lejos():
    return [{"clase": "celular", "confianza": 0.75,
             "centroide": (580, 400),
             "bbox": (560, 380, 600, 420)}]


# ══════════════════════════════════════════════════════════════
# Pipeline completo: frame a frame
# ══════════════════════════════════════════════════════════════

def test_pipeline_sin_celular(pipeline, frame_negro, persona_bbox):
    cel = pipeline["celular"].detectar_celular_y_posicion(persona_bbox, [])
    pos = pipeline["postura"].detectar_postura_distraccion(frame_negro, persona_bbox)
    pipeline["rastreador"].procesar_frame("est1", cel)
    stats = pipeline["rastreador"].obtener_estadisticas("est1")
    dist = pipeline["analizador"].calcular_distraccion_total(cel, pos,
        stats["tiempo_total_celular"], stats["frecuencia_eventos"])

    assert cel["tiene_celular"] is False
    assert dist["score_distraccion"] == 0
    assert dist["nivel"] == "muy_concentrado"


def test_pipeline_con_celular_en_uso(pipeline, frame_negro, persona_bbox):
    objetos = make_celular_cerca(persona_bbox)
    cel  = pipeline["celular"].detectar_celular_y_posicion(persona_bbox, objetos)
    pos  = pipeline["postura"].detectar_postura_distraccion(frame_negro, persona_bbox)
    pipeline["rastreador"].procesar_frame("est1", cel)
    stats = pipeline["rastreador"].obtener_estadisticas("est1")
    dist  = pipeline["analizador"].calcular_distraccion_total(cel, pos,
        stats["tiempo_total_celular"], stats["frecuencia_eventos"])

    assert cel["tiene_celular"] is True
    assert cel["posicion"] == "en_mano_usando"
    assert dist["score_distraccion"] >= 45
    assert dist["recomendacion"] in ("monitorear", "llamar_atencion", "intervenir_inmediato")


def test_pipeline_celular_lejos(pipeline, frame_negro, persona_bbox):
    objetos = make_celular_lejos()
    cel  = pipeline["celular"].detectar_celular_y_posicion(persona_bbox, objetos)
    pos  = pipeline["postura"].detectar_postura_distraccion(frame_negro, persona_bbox)
    pipeline["rastreador"].procesar_frame("est1", cel)
    stats = pipeline["rastreador"].obtener_estadisticas("est1")
    dist  = pipeline["analizador"].calcular_distraccion_total(cel, pos,
        stats["tiempo_total_celular"], stats["frecuencia_eventos"])

    # Celular visible suma solo 12 pts
    assert cel["posicion"] == "visible"
    assert dist["score_distraccion"] == 12


# ══════════════════════════════════════════════════════════════
# Acumulación temporal en múltiples frames
# ══════════════════════════════════════════════════════════════

def test_frecuencia_aumenta_con_episodios(pipeline, persona_bbox, frame_negro):
    objetos_cel = make_celular_cerca(persona_bbox)
    for i in range(3):
        # Aparece y desaparece el celular
        cel = pipeline["celular"].detectar_celular_y_posicion(persona_bbox, objetos_cel)
        pipeline["rastreador"].procesar_frame("est1", cel)
        cel = pipeline["celular"].detectar_celular_y_posicion(persona_bbox, [])
        pipeline["rastreador"].procesar_frame("est1", cel)

    stats = pipeline["rastreador"].obtener_estadisticas("est1")
    assert stats["frecuencia_eventos"] == 3


def test_score_sube_con_tiempo_acumulado(pipeline, persona_bbox, frame_negro):
    import time
    objetos_cel = make_celular_cerca(persona_bbox)

    # Simular evento largo: manipular el rastreador directamente
    pipeline["rastreador"].procesar_frame("est1", {"posicion": "en_mano_usando"})
    # Forzar 200 segundos en el historial
    pipeline["rastreador"]._datos["est1"]["tiempo_total"] = 200.0
    pipeline["rastreador"]._datos["est1"]["evento_activo"] = False

    stats = pipeline["rastreador"].obtener_estadisticas("est1")
    cel  = pipeline["celular"].detectar_celular_y_posicion(persona_bbox, objetos_cel)
    pos  = pipeline["postura"].detectar_postura_distraccion(frame_negro, persona_bbox)
    dist = pipeline["analizador"].calcular_distraccion_total(cel, pos,
        stats["tiempo_total_celular"], stats["frecuencia_eventos"])

    # 45 (celular) + 2 (tiempo extra sobre 120s) = 47+
    assert dist["score_distraccion"] >= 47


# ══════════════════════════════════════════════════════════════
# Alertas generadas por el pipeline
# ══════════════════════════════════════════════════════════════

def test_pipeline_genera_alerta_para_score_alto(pipeline, persona_bbox, frame_negro):
    objetos_cel = make_celular_cerca(persona_bbox)
    cel   = pipeline["celular"].detectar_celular_y_posicion(persona_bbox, objetos_cel)
    pos   = pipeline["postura"].detectar_postura_distraccion(frame_negro, persona_bbox)
    pipeline["rastreador"].procesar_frame("est1", cel)
    stats = pipeline["rastreador"].obtener_estadisticas("est1")

    # Forzar score alto vía tiempo y frecuencia
    pipeline["rastreador"]._datos["est1"]["tiempo_total"] = 350.0
    pipeline["rastreador"]._datos["est1"]["frecuencia"] = 10
    pipeline["rastreador"]._datos["est1"]["evento_activo"] = False

    stats  = pipeline["rastreador"].obtener_estadisticas("est1")
    dist   = pipeline["analizador"].calcular_distraccion_total(cel, pos,
        stats["tiempo_total_celular"], stats["frecuencia_eventos"])
    alertas = pipeline["alertas"].evaluar_y_alertar("Ana", dist, stats)

    assert len(alertas) >= 1


def test_pipeline_no_duplica_alertas_inmediatas(pipeline, persona_bbox, frame_negro):
    """Dos evaluaciones seguidas no deben duplicar alertas por cooldown."""
    dist_data = {"score_distraccion": 85, "nivel": "muy_distraido",
                 "principal_factor": "CELULAR_EN_USO"}
    stats     = {"tiempo_total_celular": 0, "frecuencia_eventos": 0}

    a1 = pipeline["alertas"].evaluar_y_alertar("Ana", dist_data, stats)
    a2 = pipeline["alertas"].evaluar_y_alertar("Ana", dist_data, stats)

    tipos_1 = {a["tipo"] for a in a1}
    tipos_2 = {a["tipo"] for a in a2}
    for tipo in tipos_1:
        assert tipo not in tipos_2, f"Tipo {tipo} duplicado por cooldown fallido"


# ══════════════════════════════════════════════════════════════
# Integración con BD
# ══════════════════════════════════════════════════════════════

def test_snapshot_se_guarda_correctamente(bd_temporal, persona_bbox, frame_negro):
    pipeline = {
        "celular":    DetectorCelular(),
        "postura":    DetectorPostura(),
        "analizador": AnalizadorDistraccion(),
        "rastreador": RastreadorTiempoDistraccion(),
    }

    sid = bd_temporal.abrir_sesion("Test")
    bd_temporal.registrar_estudiante("Ana", "/fotos/ana")

    objetos_cel = make_celular_cerca(persona_bbox)
    cel  = pipeline["celular"].detectar_celular_y_posicion(persona_bbox, objetos_cel)
    pos  = pipeline["postura"].detectar_postura_distraccion(frame_negro, persona_bbox)
    pipeline["rastreador"].procesar_frame("Ana", cel)
    stats = pipeline["rastreador"].obtener_estadisticas("Ana")
    dist  = pipeline["analizador"].calcular_distraccion_total(cel, pos,
        stats["tiempo_total_celular"], stats["frecuencia_eventos"])

    bd_temporal.guardar_snapshot_distraccion(
        sesion_id=sid, nombre_est="Ana",
        score=dist["score_distraccion"],
        nivel=dist["nivel"],
        factor=dist["principal_factor"],
        recomendacion=dist["recomendacion"],
        celular_presente=cel["tiene_celular"],
        posicion_celular=cel["posicion"],
        postura=pos["postura"],
        score_postura=pos["score_postura"],
        tiempo_celular=stats["tiempo_total_celular"],
        frecuencia=stats["frecuencia_eventos"],
    )

    rows = bd_temporal.obtener_distraccion_sesion(sid)
    assert len(rows) == 1
    assert rows[0]["score"] >= 45
    assert rows[0]["celular"] is True


# ══════════════════════════════════════════════════════════════
# ProcesadorAsistencia (sin cámara)
# ══════════════════════════════════════════════════════════════

def test_procesador_inicializa_modulos_distraccion():
    from modulos.asistencia.procesador_asistencia import ProcesadorAsistencia
    p = ProcesadorAsistencia()
    assert isinstance(p.det_celular,    DetectorCelular)
    assert isinstance(p.det_postura,    DetectorPostura)
    assert isinstance(p.analizador_dist, AnalizadorDistraccion)
    assert isinstance(p.rastreador,     RastreadorTiempoDistraccion)
    assert isinstance(p.alertas_dist,   AlertasDistraccion)


def test_procesador_obtener_distraccion_en_vivo_vacio():
    from modulos.asistencia.procesador_asistencia import ProcesadorAsistencia
    p = ProcesadorAsistencia()
    datos = p.obtener_distraccion_en_vivo()
    assert isinstance(datos, list)
    assert len(datos) == 0


def test_procesador_set_sesion_resetea_rastreador():
    from modulos.asistencia.procesador_asistencia import ProcesadorAsistencia
    p = ProcesadorAsistencia()
    p.rastreador.procesar_frame("est1", {"posicion": "en_mano_usando"})
    assert p.rastreador.obtener_estadisticas("est1")["frecuencia_eventos"] == 1
    p.set_sesion(99)
    # Después de set_sesion, el rastreador debe estar limpio
    assert p.rastreador.obtener_estadisticas("est1")["frecuencia_eventos"] == 0
