"""
EstadisticasObjetos - Consultas y métricas sobre objetos detectados en sesiones.
"""
import json
import logging
from collections import Counter
from typing import Optional

log = logging.getLogger(__name__)


class EstadisticasObjetos:

    def __init__(self, gestor_bd):
        self.gestor_bd = gestor_bd

    # ------------------------------------------------------------------
    def _db(self):
        return self.gestor_bd.Session()

    # ------------------------------------------------------------------
    def objetos_mas_comunes(self, sesion_id: int = None, top: int = 10) -> list:
        """Retorna lista [{clase, conteo}] de los objetos más detectados."""
        from modulos.utils.base_datos import DeteccionObjeto
        db = self._db()
        try:
            q = db.query(DeteccionObjeto)
            if sesion_id:
                q = q.filter(DeteccionObjeto.sesion_id == sesion_id)
            rows = q.all()
            conteo = Counter(r.objeto_clase for r in rows)
            return [{"clase": c, "conteo": n} for c, n in conteo.most_common(top)]
        finally:
            db.close()

    def estudiantes_con_celular(self, sesion_id: int = None) -> list:
        """Lista de estudiantes que tuvieron celular detectado."""
        from modulos.utils.base_datos import DeteccionObjeto
        db = self._db()
        try:
            q = db.query(DeteccionObjeto).filter(
                DeteccionObjeto.objeto_clase == "celular",
                DeteccionObjeto.cercano_a_estudiante == True
            )
            if sesion_id:
                q = q.filter(DeteccionObjeto.sesion_id == sesion_id)
            nombres = {r.nombre_estudiante for r in q.all() if r.nombre_estudiante}
            return sorted(nombres)
        finally:
            db.close()

    def tasa_distraccion_clase(self, sesion_id: int) -> float:
        """Porcentaje de estudiantes con nivel_distraccion >= 30 en la sesión."""
        from modulos.utils.base_datos import ComportamientoEstudiante
        db = self._db()
        try:
            todos = db.query(ComportamientoEstudiante).filter_by(sesion_id=sesion_id).all()
            if not todos:
                return 0.0
            distraidos = sum(1 for r in todos if r.nivel_distraccion >= 30)
            return round((distraidos / len(todos)) * 100, 1)
        finally:
            db.close()

    def patrones_por_estudiante(self, sesion_id: int) -> list:
        """Retorna análisis por estudiante [{nombre, objetos, alertas, nivel}]."""
        return self.gestor_bd.comportamiento_sesion(sesion_id)

    def resumen_sesion(self, sesion_id: int) -> dict:
        """Resumen completo de una sesión."""
        from modulos.utils.base_datos import DeteccionObjeto, Alerta, ComportamientoEstudiante
        db = self._db()
        try:
            asistentes  = len(self.gestor_bd.asistencia_sesion(sesion_id))
            detecciones = db.query(DeteccionObjeto).filter_by(sesion_id=sesion_id).count()
            alertas     = db.query(Alerta).filter_by(sesion_id=sesion_id).count()
            a_criticas  = db.query(Alerta).filter_by(sesion_id=sesion_id, severidad="CRITICA").count()
            tasa_distr  = self.tasa_distraccion_clase(sesion_id)

            comportamientos = db.query(ComportamientoEstudiante).filter_by(sesion_id=sesion_id).all()
            nivel_prom = 0
            if comportamientos:
                nivel_prom = round(
                    sum(c.nivel_distraccion for c in comportamientos) / len(comportamientos), 1)

            return {
                "sesion_id":          sesion_id,
                "asistentes":         asistentes,
                "detecciones_total":  detecciones,
                "alertas_total":      alertas,
                "alertas_criticas":   a_criticas,
                "tasa_distraccion":   tasa_distr,
                "nivel_distraccion_promedio": nivel_prom,
                "objetos_mas_comunes": self.objetos_mas_comunes(sesion_id, top=5),
                "con_celular":        self.estudiantes_con_celular(sesion_id),
            }
        finally:
            db.close()

    def comparar_sesiones(self) -> list:
        """Compara todas las sesiones por nivel de distracción."""
        from modulos.utils.base_datos import Sesion, ComportamientoEstudiante
        db = self._db()
        try:
            sesiones = db.query(Sesion).all()
            resultado = []
            for s in sesiones:
                comps = db.query(ComportamientoEstudiante).filter_by(sesion_id=s.id).all()
                nivel = 0
                if comps:
                    nivel = round(sum(c.nivel_distraccion for c in comps) / len(comps), 1)
                resultado.append({
                    "sesion_id": s.id,
                    "materia":   s.materia,
                    "fecha":     s.fecha,
                    "nivel_distraccion": nivel,
                    "total_estudiantes": len(comps),
                })
            return resultado
        finally:
            db.close()
