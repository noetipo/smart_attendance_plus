"""
RastreadorTiempoDistraccion - Acumula tiempo y frecuencia de uso de celular
por estudiante durante la sesión.
"""
import time
import logging

log = logging.getLogger(__name__)


class RastreadorTiempoDistraccion:
    """
    Mantiene contadores por estudiante:
      - tiempo total con celular (segundos)
      - número de eventos distintos (saca/guarda el celular)
      - porcentaje de frames con celular
    """

    # Posiciones que se cuentan como "en uso activo"
    POSICIONES_ACTIVAS = {"en_mano_usando", "en_mano_pasivo"}

    def __init__(self):
        self._datos: dict = {}

    def _inicializar_estudiante(self, eid: str):
        self._datos[eid] = {
            "frames_con_celular": 0,
            "frames_total":       0,
            "tiempo_total":       0.0,
            "frecuencia":         0,
            "evento_activo":      False,
            "ts_inicio":          None,
            "duraciones":         [],   # duración de cada evento
        }

    # ------------------------------------------------------------------
    def procesar_frame(self, estudiante_id: str, celular_data: dict):
        """
        Llamar una vez por frame para cada estudiante visible.
        Actualiza contadores en función de si el celular está activo.
        """
        eid = str(estudiante_id)
        if eid not in self._datos:
            self._inicializar_estudiante(eid)

        d = self._datos[eid]
        d["frames_total"] += 1

        activo = celular_data.get("posicion", "sin_celular") in self.POSICIONES_ACTIVAS

        if activo:
            d["frames_con_celular"] += 1
            if not d["evento_activo"]:
                d["evento_activo"] = True
                d["ts_inicio"]     = time.time()
                d["frecuencia"]    += 1

        else:
            if d["evento_activo"]:
                duracion = time.time() - d["ts_inicio"]
                d["tiempo_total"]  += duracion
                d["duraciones"].append(duracion)
                d["evento_activo"]  = False
                d["ts_inicio"]      = None

    # ------------------------------------------------------------------
    def obtener_estadisticas(self, estudiante_id: str) -> dict:
        """Retorna estadísticas acumuladas del estudiante."""
        eid = str(estudiante_id)
        d   = self._datos.get(eid)

        if not d or d["frames_total"] == 0:
            return {
                "tiempo_total_celular":   0,
                "porcentaje_tiempo":      0.0,
                "frecuencia_eventos":     0,
                "tiempo_promedio_evento": 0,
            }

        # Incluir evento en curso si hay uno abierto
        tiempo = d["tiempo_total"]
        if d["evento_activo"] and d["ts_inicio"]:
            tiempo += time.time() - d["ts_inicio"]

        pct  = (d["frames_con_celular"] / d["frames_total"]) * 100
        freq = d["frecuencia"]

        return {
            "tiempo_total_celular":   int(tiempo),
            "porcentaje_tiempo":      round(pct, 1),
            "frecuencia_eventos":     freq,
            "tiempo_promedio_evento": int(tiempo / max(freq, 1)),
        }

    def obtener_todos(self) -> dict:
        """Devuelve estadísticas de todos los estudiantes registrados."""
        return {eid: self.obtener_estadisticas(eid) for eid in self._datos}

    def resetear(self, estudiante_id: str = None):
        if estudiante_id:
            self._datos.pop(str(estudiante_id), None)
        else:
            self._datos.clear()
