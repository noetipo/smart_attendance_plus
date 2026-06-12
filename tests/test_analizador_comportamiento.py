"""
Tests para AnalizadorComportamiento (módulo objetos existente).
"""
import pytest
from modulos.objetos.analizador_comportamiento import AnalizadorComportamiento


@pytest.fixture
def analizador():
    return AnalizadorComportamiento()


def obj(clase, cx=150, cy=100, dist=50.0):
    return {
        "clase": clase,
        "confianza": 0.85,
        "centroide": (cx, cy),
        "bbox": (cx - 20, cy - 20, cx + 20, cy + 20),
    }


# ── Sin objetos ────────────────────────────────────────────────────────────────

def test_sin_objetos_no_celular(analizador):
    r = analizador.analizar_persona_completa((0, 0, 100, 200), [])
    assert r["tiene_celular"] is False
    assert r["celular_en_uso"] is False


def test_sin_objetos_sin_materiales(analizador):
    r = analizador.analizar_persona_completa((0, 0, 100, 200), [])
    assert r["sin_materiales"] is True


def test_sin_objetos_nivel_bajo(analizador):
    r = analizador.analizar_persona_completa((0, 0, 100, 200), [])
    # Sin materiales suma 15 pts
    assert r["nivel_distraccion"] >= 15


# ── Con mochila/libro ──────────────────────────────────────────────────────────

def test_con_libro_no_sin_materiales(analizador):
    r = analizador.analizar_persona_completa((0, 0, 100, 200), [obj("libro", 50, 150)])
    assert r["sin_materiales"] is False
    assert r["tiene_libro"] is True


def test_con_mochila_no_sin_materiales(analizador):
    r = analizador.analizar_persona_completa((0, 0, 100, 200), [obj("mochila", 50, 150)])
    assert r["sin_materiales"] is False
    assert r["tiene_mochila"] is True


# ── Celular ────────────────────────────────────────────────────────────────────

def test_celular_visible_detectado(analizador):
    r = analizador.analizar_persona_completa((0, 0, 100, 300), [obj("celular", 300, 300)])
    assert r["tiene_celular"] is True


def test_celular_en_uso_detectado(analizador):
    """Celular muy cerca del centro de la cabeza → celular_en_uso=True."""
    persona_bbox = (50, 50, 150, 350)
    cab_centro_x = (50 + 150) // 2   # 100
    cab_centro_y = 50 + int(300 * 0.14)   # 92
    objeto_celular = {
        "clase": "celular",
        "confianza": 0.9,
        "centroide": (cab_centro_x + 30, cab_centro_y + 20),
        "bbox": (110, 80, 145, 120),
    }
    r = analizador.analizar_persona_completa(persona_bbox, [objeto_celular])
    assert r["tiene_celular"] is True
    assert r["celular_en_uso"] is True


def test_celular_lejos_no_en_uso(analizador):
    r = analizador.analizar_persona_completa((0, 0, 200, 400), [obj("celular", 500, 500)])
    assert r["tiene_celular"] is True
    assert r["celular_en_uso"] is False


# ── Laptop ─────────────────────────────────────────────────────────────────────

def test_laptop_detectado(analizador):
    r = analizador.analizar_persona_completa((0, 0, 100, 200), [obj("laptop", 50, 150)])
    assert r["tiene_laptop"] is True


def test_laptop_suma_puntos_distraccion(analizador):
    r_sin_laptop = analizador.analizar_persona_completa((0, 0, 100, 200), [])
    r_con_laptop = analizador.analizar_persona_completa(
        (0, 0, 100, 200), [obj("laptop", 50, 150)])
    assert r_con_laptop["nivel_distraccion"] >= r_sin_laptop["nivel_distraccion"]


# ── Botella ────────────────────────────────────────────────────────────────────

def test_botella_detectada(analizador):
    r = analizador.analizar_persona_completa((0, 0, 100, 200), [obj("botella", 50, 150)])
    assert r["tiene_botella"] is True


# ── Clasificación ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize("nivel,clasificacion", [
    (0,  "ATENTO"),
    (14, "ATENTO"),
    (15, "NORMAL"),
    (39, "NORMAL"),
    (40, "DISTRAIDO"),
    (69, "DISTRAIDO"),
    (70, "MUY_DISTRAIDO"),
    (100,"MUY_DISTRAIDO"),
])
def test_clasificar_nivel(analizador, nivel, clasificacion):
    assert analizador.clasificar_nivel(nivel) == clasificacion


# ── Objetos lista ──────────────────────────────────────────────────────────────

def test_objetos_lista_correcta(analizador):
    objetos = [obj("celular"), obj("mochila")]
    r = analizador.analizar_persona_completa((0, 0, 200, 400), objetos)
    assert "celular" in r["objetos_lista"]
    assert "mochila" in r["objetos_lista"]


# ── Alertas necesarias ─────────────────────────────────────────────────────────

def test_celular_en_uso_genera_alerta_critica(analizador):
    analisis = {"celular_en_uso": True, "tiene_celular": True,
                "sin_materiales": False, "nivel_distraccion": 60,
                "clasificacion": "DISTRAIDO"}
    alertas = analizador.generar_alertas_necesarias("Ana", analisis)
    tipos = [a["tipo"] for a in alertas]
    assert "CELULAR_EN_USO" in tipos
    sev = next(a["severidad"] for a in alertas if a["tipo"] == "CELULAR_EN_USO")
    assert sev == "CRITICA"


def test_celular_detectado_genera_alerta_media(analizador):
    analisis = {"celular_en_uso": False, "tiene_celular": True,
                "sin_materiales": False, "nivel_distraccion": 30,
                "clasificacion": "NORMAL"}
    alertas = analizador.generar_alertas_necesarias("Ana", analisis)
    tipos = [a["tipo"] for a in alertas]
    assert "CELULAR_DETECTADO" in tipos


def test_sin_materiales_genera_alerta_baja(analizador):
    analisis = {"celular_en_uso": False, "tiene_celular": False,
                "sin_materiales": True, "nivel_distraccion": 15,
                "clasificacion": "NORMAL"}
    alertas = analizador.generar_alertas_necesarias("Ana", analisis)
    tipos = [a["tipo"] for a in alertas]
    assert "SIN_MATERIALES" in tipos


def test_atento_no_genera_alertas(analizador):
    analisis = {"celular_en_uso": False, "tiene_celular": False,
                "sin_materiales": False, "nivel_distraccion": 0,
                "clasificacion": "ATENTO"}
    alertas = analizador.generar_alertas_necesarias("Ana", analisis)
    assert len(alertas) == 0
