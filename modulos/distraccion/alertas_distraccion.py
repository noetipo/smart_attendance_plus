"""
AlertasDistraccion - Genera alertas inteligentes basadas en el análisis de distracción.
Usa cooldowns para evitar spam de notificaciones.
"""
import time
import logging
from collections import defaultdict
from typing import Optional, Callable

log = logging.getLogger(__name__)

TIPOS_ALERTA_DIST = {
    "DISTRACCION_ALTA": {
        "severidad": "CRITICA",
        "cooldown":  60,
        "umbral_score": 75,
        "emoji": "🚨",
    },
    "DISTRACCION_MEDIA": {
        "severidad": "MEDIA",
        "cooldown":  120,
        "umbral_score": 55,
        "emoji": "⚠️",
    },
    "TIEMPO_CELULAR_EXCESIVO": {
        "severidad": "ALTA",
        "cooldown":  180,
        "umbral_tiempo": 300,   # segundos (5 min)
        "emoji": "⏱️",
    },
    "DISTRACCION_FRECUENTE": {
        "severidad": "MEDIA",
        "cooldown":  240,
        "umbral_frecuencia": 8,
        "emoji": "🔄",
    },
    "POSTURA_PROLONGADA": {
        "severidad": "BAJA",
        "cooldown":  180,
        "emoji": "🪑",
    },
}


class AlertasDistraccion:
    """
    Evalúa si se deben generar alertas según el análisis de distracción.
    Se integra con el GestorAlertas existente para persistencia y notificaciones.
    """

    def __init__(self, gestor_alertas=None):
        self._gestor = gestor_alertas   # GestorAlertas del sistema principal
        self._ultimo: dict = defaultdict(float)

    def set_gestor(self, gestor_alertas):
        self._gestor = gestor_alertas

    def _en_cooldown(self, nombre: str, tipo: str) -> bool:
        cfg = TIPOS_ALERTA_DIST.get(tipo, {})
        cd  = cfg.get("cooldown", 90)
        return (time.time() - self._ultimo[(nombre, tipo)]) < cd

    # ------------------------------------------------------------------
    def evaluar_y_alertar(self, nombre: str, datos_distraccion: dict,
                           estadisticas_tiempo: dict,
                           postura_data: dict = None) -> list:
        """
        Evalúa si hay que generar alertas y las despacha si corresponde.

        Args:
            nombre:               nombre del estudiante
            datos_distraccion:    resultado de AnalizadorDistraccion
            estadisticas_tiempo:  resultado de RastreadorTiempoDistraccion
            postura_data:         resultado de DetectorPostura (opcional)

        Returns:
            Lista de alertas generadas en este frame.
        """
        generadas = []
        score  = datos_distraccion.get("score_distraccion", 0)
        tiempo = estadisticas_tiempo.get("tiempo_total_celular", 0)
        freq   = estadisticas_tiempo.get("frecuencia_eventos", 0)

        # ---- Distracción alta ----
        if (score >= TIPOS_ALERTA_DIST["DISTRACCION_ALTA"]["umbral_score"]
                and not self._en_cooldown(nombre, "DISTRACCION_ALTA")):
            a = {
                "tipo":      "DISTRACCION_ALTA",
                "severidad": "CRITICA",
                "descripcion": (f"{nombre}: score de distracción {score}/100 — "
                                f"intervención recomendada."),
            }
            generadas.append(a)

        # ---- Distracción media ----
        elif (score >= TIPOS_ALERTA_DIST["DISTRACCION_MEDIA"]["umbral_score"]
              and not self._en_cooldown(nombre, "DISTRACCION_MEDIA")):
            a = {
                "tipo":      "DISTRACCION_MEDIA",
                "severidad": "MEDIA",
                "descripcion": f"{nombre}: nivel de distracción moderado ({score}/100).",
            }
            generadas.append(a)

        # ---- Tiempo excesivo ----
        if (tiempo >= TIPOS_ALERTA_DIST["TIEMPO_CELULAR_EXCESIVO"]["umbral_tiempo"]
                and not self._en_cooldown(nombre, "TIEMPO_CELULAR_EXCESIVO")):
            mins = tiempo // 60
            secs = tiempo % 60
            a = {
                "tipo":      "TIEMPO_CELULAR_EXCESIVO",
                "severidad": "ALTA",
                "descripcion": f"{nombre}: {mins}m {secs}s acumulados con celular.",
            }
            generadas.append(a)

        # ---- Frecuencia alta ----
        if (freq >= TIPOS_ALERTA_DIST["DISTRACCION_FRECUENTE"]["umbral_frecuencia"]
                and not self._en_cooldown(nombre, "DISTRACCION_FRECUENTE")):
            a = {
                "tipo":      "DISTRACCION_FRECUENTE",
                "severidad": "MEDIA",
                "descripcion": f"{nombre}: {freq} episodios de distracción en la sesión.",
            }
            generadas.append(a)

        # ---- Postura prolongada ----
        if (postura_data and postura_data.get("disponible")
                and postura_data.get("score_postura", 0) >= 50
                and not self._en_cooldown(nombre, "POSTURA_PROLONGADA")):
            a = {
                "tipo":      "POSTURA_PROLONGADA",
                "severidad": "BAJA",
                "descripcion": f"{nombre}: postura de distracción prolongada detectada.",
            }
            generadas.append(a)

        # Registrar timestamps y despachar
        for a in generadas:
            self._ultimo[(nombre, a["tipo"])] = time.time()
            if self._gestor:
                try:
                    self._gestor.procesar_alertas(nombre, [a])
                except Exception as e:
                    log.warning(f"Error despachando alerta: {e}")
            log.info(f"ALERTA DISTRACCIÓN [{a['severidad']}] {a['tipo']} → {nombre}")

        return generadas
