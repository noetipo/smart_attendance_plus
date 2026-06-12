"""
Tests para GestorBD.
Verifica operaciones CRUD de estudiantes, sesiones, asistencia,
comportamiento, alertas y distracción.
"""
import pytest
from datetime import datetime


# ── Estudiantes ────────────────────────────────────────────────────────────────

def test_registrar_estudiante_nuevo(bd_temporal):
    eid = bd_temporal.registrar_estudiante("Ana", "/fotos/ana")
    assert isinstance(eid, int)
    assert eid > 0


def test_registrar_estudiante_idempotente(bd_temporal):
    eid1 = bd_temporal.registrar_estudiante("Ana", "/fotos/ana")
    eid2 = bd_temporal.registrar_estudiante("Ana", "/fotos/ana")
    assert eid1 == eid2


def test_listar_estudiantes_vacio(bd_temporal):
    assert bd_temporal.listar_estudiantes() == []


def test_listar_estudiantes_registrados(bd_temporal):
    bd_temporal.registrar_estudiante("Ana",    "/fotos/ana")
    bd_temporal.registrar_estudiante("Carlos", "/fotos/carlos")
    lista = bd_temporal.listar_estudiantes()
    nombres = [e["nombre"] for e in lista]
    assert "Ana" in nombres
    assert "Carlos" in nombres


def test_buscar_estudiante_existente(bd_temporal):
    bd_temporal.registrar_estudiante("Ana", "/fotos/ana")
    r = bd_temporal.buscar_estudiante("Ana")
    assert r is not None
    assert r["nombre"] == "Ana"


def test_buscar_estudiante_inexistente(bd_temporal):
    r = bd_temporal.buscar_estudiante("NoExiste")
    assert r is None


# ── Sesiones ───────────────────────────────────────────────────────────────────

def test_abrir_sesion_retorna_id(bd_temporal):
    sid = bd_temporal.abrir_sesion("Matematicas")
    assert isinstance(sid, int)
    assert sid > 0


def test_sesion_activa_despues_de_abrir(bd_temporal):
    sid = bd_temporal.abrir_sesion("Fisica")
    sesion = bd_temporal.sesion_activa()
    assert sesion is not None
    assert sesion["id"] == sid
    assert sesion["materia"] == "Fisica"


def test_abrir_sesion_cierra_la_anterior(bd_temporal):
    sid1 = bd_temporal.abrir_sesion("Mate")
    sid2 = bd_temporal.abrir_sesion("Fisica")
    sesion = bd_temporal.sesion_activa()
    assert sesion["id"] == sid2


def test_cerrar_sesion(bd_temporal):
    sid = bd_temporal.abrir_sesion("Quimica")
    bd_temporal.cerrar_sesion(sid)
    assert bd_temporal.sesion_activa() is None


def test_sesion_activa_sin_sesion(bd_temporal):
    assert bd_temporal.sesion_activa() is None


# ── Asistencia ─────────────────────────────────────────────────────────────────

def test_registrar_asistencia(bd_temporal):
    sid = bd_temporal.abrir_sesion("Ingles")
    bd_temporal.registrar_estudiante("Maria", "/fotos/maria")
    bd_temporal.registrar_asistencia(sid, "Maria", 92.5)
    lista = bd_temporal.asistencia_sesion(sid)
    assert len(lista) == 1
    assert lista[0]["nombre"] == "Maria"
    assert lista[0]["confianza"] == 92.5


def test_asistencia_no_duplica(bd_temporal):
    sid = bd_temporal.abrir_sesion("Ingles")
    bd_temporal.registrar_estudiante("Maria", "/fotos/maria")
    bd_temporal.registrar_asistencia(sid, "Maria", 90.0)
    bd_temporal.registrar_asistencia(sid, "Maria", 95.0)
    lista = bd_temporal.asistencia_sesion(sid)
    assert len(lista) == 1


def test_asistencia_estudiante_no_registrado(bd_temporal):
    sid = bd_temporal.abrir_sesion("Test")
    bd_temporal.registrar_asistencia(sid, "Fantasma", 80.0)
    lista = bd_temporal.asistencia_sesion(sid)
    # No falla, simplemente no registra
    assert len(lista) == 0


def test_asistencia_sesion_vacia(bd_temporal):
    sid = bd_temporal.abrir_sesion("Prueba")
    assert bd_temporal.asistencia_sesion(sid) == []


# ── Detecciones de objetos ─────────────────────────────────────────────────────

def test_registrar_deteccion(bd_temporal):
    sid = bd_temporal.abrir_sesion("Test")
    bd_temporal.registrar_estudiante("Ana", "/fotos/ana")
    bd_temporal.registrar_deteccion(sid, "Ana", "celular", 0.88, (10, 20, 50, 60), True)
    # No debe lanzar excepción


def test_registrar_deteccion_sin_estudiante(bd_temporal):
    sid = bd_temporal.abrir_sesion("Test")
    bd_temporal.registrar_deteccion(sid, "Desconocido", "mochila", 0.72, (0, 0, 50, 50), False)


# ── Alertas ────────────────────────────────────────────────────────────────────

def test_crear_alerta(bd_temporal):
    sid = bd_temporal.abrir_sesion("Test")
    aid = bd_temporal.crear_alerta(sid, "Ana", "CELULAR_EN_USO", "CRITICA",
                                    "Ana usa el celular", 0.95)
    assert isinstance(aid, int)
    assert aid > 0


def test_alertas_activas(bd_temporal):
    sid = bd_temporal.abrir_sesion("Test")
    bd_temporal.crear_alerta(sid, "Ana", "CELULAR_EN_USO", "CRITICA", "desc", 0.9)
    alertas = bd_temporal.alertas_activas(sid)
    assert len(alertas) >= 1
    assert alertas[0]["tipo"] == "CELULAR_EN_USO"


def test_resolver_alerta(bd_temporal):
    sid = bd_temporal.abrir_sesion("Test")
    aid = bd_temporal.crear_alerta(sid, "Ana", "CELULAR_EN_USO", "CRITICA", "desc", 0.9)
    bd_temporal.resolver_alerta(aid)
    alertas = bd_temporal.alertas_activas(sid)
    assert all(a["id"] != aid for a in alertas)


def test_alertas_activas_sesion_sin_alertas(bd_temporal):
    sid = bd_temporal.abrir_sesion("Test")
    assert bd_temporal.alertas_activas(sid) == []


# ── Comportamiento ─────────────────────────────────────────────────────────────

def test_actualizar_comportamiento_crea(bd_temporal):
    sid = bd_temporal.abrir_sesion("Test")
    bd_temporal.registrar_estudiante("Ana", "/fotos/ana")
    bd_temporal.actualizar_comportamiento(sid, "Ana", "ATENTO", ["libro"], 0, 10)
    comps = bd_temporal.comportamiento_sesion(sid)
    assert len(comps) == 1
    assert comps[0]["estudiante"] == "Ana"


def test_actualizar_comportamiento_actualiza(bd_temporal):
    sid = bd_temporal.abrir_sesion("Test")
    bd_temporal.registrar_estudiante("Ana", "/fotos/ana")
    bd_temporal.actualizar_comportamiento(sid, "Ana", "ATENTO", [], 0, 10)
    bd_temporal.actualizar_comportamiento(sid, "Ana", "DISTRAIDO", ["celular"], 1, 60)
    comps = bd_temporal.comportamiento_sesion(sid)
    assert len(comps) == 1
    assert comps[0]["clasificacion"] == "DISTRAIDO"
    assert comps[0]["nivel_distraccion"] == 60


# ── Distracción ────────────────────────────────────────────────────────────────

def test_guardar_snapshot_distraccion(bd_temporal):
    sid = bd_temporal.abrir_sesion("Test")
    bd_temporal.guardar_snapshot_distraccion(
        sesion_id=sid, nombre_est="Ana",
        score=72, nivel="distraido", factor="CELULAR_EN_USO",
        recomendacion="llamar_atencion", celular_presente=True,
        posicion_celular="en_mano_usando", postura="distraido",
        score_postura=40, tiempo_celular=180, frecuencia=3
    )
    rows = bd_temporal.obtener_distraccion_sesion(sid)
    assert len(rows) == 1


def test_snapshot_tiene_campos_correctos(bd_temporal):
    sid = bd_temporal.abrir_sesion("Test")
    bd_temporal.guardar_snapshot_distraccion(
        sid, "Ana", 72, "distraido", "CELULAR_EN_USO", "llamar_atencion",
        True, "en_mano_usando", "distraido", 40, 180, 3
    )
    r = bd_temporal.obtener_distraccion_sesion(sid)[0]
    assert r["nombre"]  == "Ana"
    assert r["score"]   == 72
    assert r["nivel"]   == "distraido"
    assert r["celular"] is True
    assert r["tiempo_cel"] == 180
    assert r["frecuencia"] == 3


def test_obtener_ultimo_distraccion(bd_temporal):
    sid = bd_temporal.abrir_sesion("Test")
    bd_temporal.guardar_snapshot_distraccion(sid, "Ana", 30, "concentrado",
        "ninguno", "ok", False, "sin_celular", "desconocido", 0, 0, 0)
    bd_temporal.guardar_snapshot_distraccion(sid, "Ana", 75, "distraido",
        "CELULAR_EN_USO", "llamar_atencion", True, "en_mano_usando", "distraido", 40, 200, 4)
    ultimo = bd_temporal.obtener_ultimo_distraccion("Ana", sid)
    assert ultimo["score"] == 75


def test_obtener_ultimo_sin_datos(bd_temporal):
    sid = bd_temporal.abrir_sesion("Test")
    r = bd_temporal.obtener_ultimo_distraccion("Ana", sid)
    assert r == {}


def test_multiples_estudiantes_distraccion(bd_temporal):
    sid = bd_temporal.abrir_sesion("Test")
    bd_temporal.guardar_snapshot_distraccion(sid, "Ana",    60, "distraido",
        "C", "ok", True, "en_mano_usando", "distraido", 30, 100, 2)
    bd_temporal.guardar_snapshot_distraccion(sid, "Carlos", 20, "concentrado",
        "ninguno", "ok", False, "sin_celular", "concentrado", 0, 0, 0)
    rows = bd_temporal.obtener_distraccion_sesion(sid)
    assert len(rows) == 2


def test_estadisticas_distraccion_sesion(bd_temporal):
    sid = bd_temporal.abrir_sesion("Test")
    bd_temporal.guardar_snapshot_distraccion(sid, "Ana", 60, "distraido",
        "C", "ok", True, "en_mano_usando", "distraido", 30, 200, 4)
    bd_temporal.guardar_snapshot_distraccion(sid, "Ana", 80, "muy_distraido",
        "C", "intervenir", True, "en_mano_usando", "muy_distraido", 60, 300, 5)
    stats = bd_temporal.estadisticas_distraccion_sesion(sid)
    assert stats["score_promedio_clase"] == 70.0
    assert len(stats["estudiantes"]) == 1
    est = stats["estudiantes"][0]
    assert est["nombre"] == "Ana"
    assert est["score_maximo"] == 80
    assert est["tiempo_celular"] == 300
    assert est["frecuencia"] == 5


def test_estadisticas_sesion_vacia(bd_temporal):
    sid = bd_temporal.abrir_sesion("Test")
    stats = bd_temporal.estadisticas_distraccion_sesion(sid)
    assert stats["score_promedio_clase"] == 0
    assert stats["estudiantes"] == []


# ── Estadísticas globales ──────────────────────────────────────────────────────

def test_estadisticas_globales_iniciales(bd_temporal):
    g = bd_temporal.estadisticas_globales()
    assert g["estudiantes"] == 0
    assert g["sesiones"] == 0
    assert g["alertas_activas"] == 0


def test_estadisticas_globales_tras_datos(bd_temporal):
    bd_temporal.registrar_estudiante("Ana", "/fotos/ana")
    bd_temporal.abrir_sesion("Test")
    g = bd_temporal.estadisticas_globales()
    assert g["estudiantes"] == 1
    assert g["sesiones"] == 1
