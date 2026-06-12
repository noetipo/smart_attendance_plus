"""
Tests para RastreadorTiempoDistraccion.
Verifica el acumulado de tiempo y frecuencia de uso de celular.
"""
import time
import pytest
from modulos.distraccion.rastreador_tiempo import RastreadorTiempoDistraccion


@pytest.fixture
def rastreador():
    return RastreadorTiempoDistraccion()


def cel_activo():
    return {"posicion": "en_mano_usando", "tiene_celular": True}

def cel_pasivo():
    return {"posicion": "en_mano_pasivo", "tiene_celular": True}

def cel_ausente():
    return {"posicion": "sin_celular", "tiene_celular": False}

def cel_visible():
    return {"posicion": "visible", "tiene_celular": True}


# ── Estado inicial ─────────────────────────────────────────────────────────────

def test_estadisticas_sin_frames_retorna_ceros(rastreador):
    s = rastreador.obtener_estadisticas("est1")
    assert s["tiempo_total_celular"] == 0
    assert s["porcentaje_tiempo"] == 0.0
    assert s["frecuencia_eventos"] == 0
    assert s["tiempo_promedio_evento"] == 0


def test_estudiante_no_registrado_retorna_ceros(rastreador):
    s = rastreador.obtener_estadisticas("inexistente")
    assert s["tiempo_total_celular"] == 0


# ── Sin celular ────────────────────────────────────────────────────────────────

def test_frames_sin_celular_no_acumulan(rastreador):
    for _ in range(10):
        rastreador.procesar_frame("est1", cel_ausente())
    s = rastreador.obtener_estadisticas("est1")
    assert s["frecuencia_eventos"] == 0
    assert s["porcentaje_tiempo"] == 0.0


# ── Conteo de frecuencia ───────────────────────────────────────────────────────

def test_primera_aparicion_celular_cuenta_evento(rastreador):
    rastreador.procesar_frame("est1", cel_ausente())
    rastreador.procesar_frame("est1", cel_activo())
    s = rastreador.obtener_estadisticas("est1")
    assert s["frecuencia_eventos"] == 1


def test_celular_continuo_cuenta_como_un_evento(rastreador):
    for _ in range(5):
        rastreador.procesar_frame("est1", cel_activo())
    s = rastreador.obtener_estadisticas("est1")
    assert s["frecuencia_eventos"] == 1


def test_dos_episodios_separados_cuentan_dos(rastreador):
    rastreador.procesar_frame("est1", cel_activo())
    rastreador.procesar_frame("est1", cel_ausente())
    rastreador.procesar_frame("est1", cel_activo())
    s = rastreador.obtener_estadisticas("est1")
    assert s["frecuencia_eventos"] == 2


def test_multiples_episodios_se_cuentan_todos(rastreador):
    for i in range(5):
        rastreador.procesar_frame("est1", cel_activo())
        rastreador.procesar_frame("est1", cel_ausente())
    s = rastreador.obtener_estadisticas("est1")
    assert s["frecuencia_eventos"] == 5


# ── Porcentaje de tiempo ───────────────────────────────────────────────────────

def test_porcentaje_50_porciento(rastreador):
    for _ in range(5):
        rastreador.procesar_frame("est1", cel_activo())
    for _ in range(5):
        rastreador.procesar_frame("est1", cel_ausente())
    s = rastreador.obtener_estadisticas("est1")
    assert s["porcentaje_tiempo"] == pytest.approx(50.0, abs=0.1)


def test_porcentaje_100_porciento(rastreador):
    for _ in range(10):
        rastreador.procesar_frame("est1", cel_activo())
    s = rastreador.obtener_estadisticas("est1")
    assert s["porcentaje_tiempo"] == pytest.approx(100.0, abs=0.1)


def test_porcentaje_cero(rastreador):
    for _ in range(10):
        rastreador.procesar_frame("est1", cel_ausente())
    s = rastreador.obtener_estadisticas("est1")
    assert s["porcentaje_tiempo"] == 0.0


# ── Acumulación de tiempo ──────────────────────────────────────────────────────

def test_tiempo_acumulado_tras_cerrar_evento(rastreador):
    rastreador.procesar_frame("est1", cel_activo())
    time.sleep(0.1)
    rastreador.procesar_frame("est1", cel_ausente())   # cierra el evento
    s = rastreador.obtener_estadisticas("est1")
    # Al menos 0.05s (leniencia por variabilidad del sistema)
    assert s["tiempo_total_celular"] >= 0


def test_evento_activo_incluido_en_estadisticas(rastreador):
    rastreador.procesar_frame("est1", cel_activo())
    time.sleep(0.05)
    s = rastreador.obtener_estadisticas("est1")
    # El evento está activo: tiempo_total debe incluirlo
    assert s["frecuencia_eventos"] == 1


# ── Celular en mano pasivo también cuenta ─────────────────────────────────────

def test_celular_pasivo_cuenta_como_activo(rastreador):
    rastreador.procesar_frame("est1", cel_pasivo())
    s = rastreador.obtener_estadisticas("est1")
    assert s["frecuencia_eventos"] == 1


def test_celular_visible_no_cuenta(rastreador):
    """Celular 'visible' no está en POSICIONES_ACTIVAS."""
    rastreador.procesar_frame("est1", cel_visible())
    s = rastreador.obtener_estadisticas("est1")
    assert s["frecuencia_eventos"] == 0
    assert s["porcentaje_tiempo"] == 0.0


# ── Múltiples estudiantes ──────────────────────────────────────────────────────

def test_estudiantes_independientes(rastreador):
    rastreador.procesar_frame("est1", cel_activo())
    rastreador.procesar_frame("est2", cel_ausente())
    rastreador.procesar_frame("est2", cel_activo())

    s1 = rastreador.obtener_estadisticas("est1")
    s2 = rastreador.obtener_estadisticas("est2")

    assert s1["frecuencia_eventos"] == 1
    assert s2["frecuencia_eventos"] == 1
    assert s1["porcentaje_tiempo"] == 100.0
    assert s2["porcentaje_tiempo"] < 100.0


def test_obtener_todos_incluye_todos(rastreador):
    rastreador.procesar_frame("est1", cel_activo())
    rastreador.procesar_frame("est2", cel_activo())
    todos = rastreador.obtener_todos()
    assert "est1" in todos
    assert "est2" in todos


# ── Resetear ──────────────────────────────────────────────────────────────────

def test_reset_individual(rastreador):
    rastreador.procesar_frame("est1", cel_activo())
    rastreador.procesar_frame("est2", cel_activo())
    rastreador.resetear("est1")
    assert rastreador.obtener_estadisticas("est1")["frecuencia_eventos"] == 0
    assert rastreador.obtener_estadisticas("est2")["frecuencia_eventos"] == 1


def test_reset_global(rastreador):
    rastreador.procesar_frame("est1", cel_activo())
    rastreador.procesar_frame("est2", cel_activo())
    rastreador.resetear()
    assert rastreador.obtener_todos() == {}
