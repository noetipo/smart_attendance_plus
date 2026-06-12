"""
GestorAlertas - Administra creación, cooldown y notificación de alertas.
Previene spam de alertas repetidas con un cooldown por estudiante+tipo.
"""
import logging
import time
from datetime import datetime
from collections import defaultdict
from typing import Callable, Optional

log = logging.getLogger(__name__)

# Tipos de alerta y sus propiedades
TIPOS_ALERTA = {
    "CELULAR_EN_USO": {
        "severidad": "CRITICA",
        "cooldown":  45,   # segundos mínimos entre alertas del mismo tipo/persona
        "emoji":     "🚨",
    },
    "CELULAR_DETECTADO": {
        "severidad": "MEDIA",
        "cooldown":  90,
        "emoji":     "📱",
    },
    "SIN_MATERIALES": {
        "severidad": "BAJA",
        "cooldown":  120,
        "emoji":     "📚",
    },
    "MOCHILA_ABIERTA": {
        "severidad": "BAJA",
        "cooldown":  120,
        "emoji":     "🎒",
    },
    "COMPORTAMIENTO_ANOMALO": {
        "severidad": "MEDIA",
        "cooldown":  60,
        "emoji":     "⚠️",
    },
}


class GestorAlertas:

    def __init__(self, gestor_bd=None, sesion_id: int = None):
        self.gestor_bd  = gestor_bd
        self.sesion_id  = sesion_id
        # Timestamp del último disparo por (nombre_est, tipo_alerta)
        self._ultimo    = defaultdict(float)
        # Callbacks a llamar cuando se genera una alerta
        self._callbacks = []
        # Buffer en memoria de alertas recientes (para la UI sin BD)
        self._buffer    = []

    def set_sesion(self, sesion_id: int):
        self.sesion_id = sesion_id

    def on_alerta(self, fn: Callable):
        """Registra un callback fn(alerta_dict) para notificaciones en tiempo real."""
        self._callbacks.append(fn)

    # ------------------------------------------------------------------
    def _en_cooldown(self, nombre: str, tipo: str) -> bool:
        key     = (nombre, tipo)
        cooldown = TIPOS_ALERTA.get(tipo, {}).get("cooldown", 60)
        return (time.time() - self._ultimo[key]) < cooldown

    # ------------------------------------------------------------------
    def procesar_alertas(self, nombre: str, alertas_pedidas: list):
        """
        Recibe lista de {tipo, severidad, descripcion} y dispara las que
        no estén en cooldown.
        """
        for a in alertas_pedidas:
            tipo = a["tipo"]
            if self._en_cooldown(nombre, tipo):
                continue

            self._ultimo[(nombre, tipo)] = time.time()
            self._disparar(nombre, tipo, a["severidad"], a["descripcion"])

    # ------------------------------------------------------------------
    def _disparar(self, nombre: str, tipo: str, severidad: str, descripcion: str):
        meta = TIPOS_ALERTA.get(tipo, {})
        alerta = {
            "id":         len(self._buffer) + 1,
            "estudiante": nombre,
            "tipo":       tipo,
            "severidad":  severidad,
            "descripcion": descripcion,
            "hora":       datetime.now().strftime("%H:%M:%S"),
            "resuelta":   False,
            "emoji":      meta.get("emoji", "⚠️"),
        }

        # Persistir en BD
        if self.gestor_bd and self.sesion_id:
            alerta["id"] = self.gestor_bd.crear_alerta(
                sesion_id=self.sesion_id, nombre_est=nombre,
                tipo=tipo, severidad=severidad,
                descripcion=descripcion)

        self._buffer.append(alerta)
        # Notificar callbacks (WebSocket etc.)
        for cb in self._callbacks:
            try:
                cb(alerta)
            except Exception as e:
                log.warning(f"Error en callback de alerta: {e}")

        log.info(f"ALERTA [{severidad}] {tipo} → {nombre}: {descripcion}")

    # ------------------------------------------------------------------
    def obtener_alertas_activas(self) -> list:
        if self.gestor_bd and self.sesion_id:
            return self.gestor_bd.alertas_activas(self.sesion_id)
        return [a for a in self._buffer if not a["resuelta"]]

    def todas_las_alertas(self) -> list:
        if self.gestor_bd and self.sesion_id:
            return self.gestor_bd.alertas_activas()
        return list(self._buffer)

    def resolver_alerta(self, alerta_id: int):
        if self.gestor_bd:
            self.gestor_bd.resolver_alerta(alerta_id)
        for a in self._buffer:
            if a["id"] == alerta_id:
                a["resuelta"] = True

    def limpiar_buffer(self):
        self._buffer.clear()

    def resumen(self) -> dict:
        activas = self.obtener_alertas_activas()
        criticas = sum(1 for a in activas if a.get("severidad") == "CRITICA")
        medias   = sum(1 for a in activas if a.get("severidad") == "MEDIA")
        bajas    = sum(1 for a in activas if a.get("severidad") == "BAJA")
        return {
            "total": len(activas),
            "criticas": criticas,
            "medias":   medias,
            "bajas":    bajas,
        }
