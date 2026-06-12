"""
AnalizadorComportamiento - Analiza objetos detectados cerca de un estudiante
y determina su nivel de atención/distracción.
"""
import numpy as np
import logging
from typing import Optional

log = logging.getLogger(__name__)

# Distancia euclidiana (pixeles) para considerar que el celular está "en uso"
# (celular cercano a la cabeza / área superior de la persona)
DIST_CELULAR_EN_USO = 120   # px

# Puntuación de distracción por objeto
PUNTOS_DISTRACCION = {
    "celular_en_uso":   60,
    "celular_visible":  30,
    "laptop_visible":   20,
    "sin_materiales":   15,
}

CLASIFICACIONES = ["ATENTO", "NORMAL", "DISTRAIDO", "MUY_DISTRAIDO"]


class AnalizadorComportamiento:

    def __init__(self, dist_celular_uso: int = DIST_CELULAR_EN_USO):
        self.dist_celular_uso = dist_celular_uso

    # ------------------------------------------------------------------
    def _cabeza_region(self, persona_bbox: tuple) -> tuple:
        """Retorna la región esperada de la cabeza (25% superior del bbox)."""
        x1, y1, x2, y2 = persona_bbox
        alto = y2 - y1
        return (x1, y1, x2, y1 + int(alto * 0.28))

    def _distancia(self, p1: tuple, p2: tuple) -> float:
        return float(np.sqrt((p1[0] - p2[0]) ** 2 + (p1[1] - p2[1]) ** 2))

    # ------------------------------------------------------------------
    def detectar_celular_en_uso(self, persona_bbox: tuple, objetos_cercanos: list) -> bool:
        """Devuelve True si hay un celular cerca de la zona de la cabeza."""
        cabeza = self._cabeza_region(persona_bbox)
        centro_cabeza = ((cabeza[0] + cabeza[2]) // 2, (cabeza[1] + cabeza[3]) // 2)

        for obj in objetos_cercanos:
            if obj["clase"] == "celular":
                dist = self._distancia(obj["centroide"], centro_cabeza)
                if dist < self.dist_celular_uso:
                    return True
        return False

    def tiene_celular(self, objetos_cercanos: list) -> bool:
        return any(o["clase"] == "celular" for o in objetos_cercanos)

    def tiene_mochila(self, objetos_cercanos: list) -> bool:
        return any(o["clase"] == "mochila" for o in objetos_cercanos)

    def tiene_libro(self, objetos_cercanos: list) -> bool:
        return any(o["clase"] in ("libro", "libro2") for o in objetos_cercanos)

    def tiene_laptop(self, objetos_cercanos: list) -> bool:
        return any(o["clase"] == "laptop" for o in objetos_cercanos)

    def tiene_botella(self, objetos_cercanos: list) -> bool:
        return any(o["clase"] == "botella" for o in objetos_cercanos)

    # ------------------------------------------------------------------
    def analizar_persona_completa(self, persona_bbox: tuple,
                                   objetos_cercanos: list) -> dict:
        """
        Retorna análisis completo:
        {
          celular_en_uso, tiene_celular, tiene_mochila, tiene_libro,
          tiene_laptop, tiene_botella, sin_materiales,
          nivel_distraccion (0-100), clasificacion, objetos_lista
        }
        """
        celular_uso  = self.detectar_celular_en_uso(persona_bbox, objetos_cercanos)
        cel          = self.tiene_celular(objetos_cercanos)
        mochila      = self.tiene_mochila(objetos_cercanos)
        libro        = self.tiene_libro(objetos_cercanos)
        laptop       = self.tiene_laptop(objetos_cercanos)
        botella      = self.tiene_botella(objetos_cercanos)
        sin_mat      = not (libro or mochila or laptop)

        nivel = 0
        if celular_uso:
            nivel += PUNTOS_DISTRACCION["celular_en_uso"]
        elif cel:
            nivel += PUNTOS_DISTRACCION["celular_visible"]
        if laptop:
            nivel += PUNTOS_DISTRACCION["laptop_visible"]
        if sin_mat:
            nivel += PUNTOS_DISTRACCION["sin_materiales"]
        nivel = min(nivel, 100)

        objetos_lista = [o["clase"] for o in objetos_cercanos]

        return {
            "celular_en_uso":    celular_uso,
            "tiene_celular":     cel,
            "tiene_mochila":     mochila,
            "tiene_libro":       libro,
            "tiene_laptop":      laptop,
            "tiene_botella":     botella,
            "sin_materiales":    sin_mat,
            "nivel_distraccion": nivel,
            "clasificacion":     self.clasificar_nivel(nivel),
            "objetos_lista":     objetos_lista,
        }

    # ------------------------------------------------------------------
    def clasificar_nivel(self, nivel: int) -> str:
        if nivel >= 70:
            return "MUY_DISTRAIDO"
        if nivel >= 40:
            return "DISTRAIDO"
        if nivel >= 15:
            return "NORMAL"
        return "ATENTO"

    # ------------------------------------------------------------------
    def generar_alertas_necesarias(self, nombre: str, analisis: dict) -> list:
        """
        Retorna lista de alertas a generar según el análisis.
        Cada alerta: {tipo, severidad, descripcion}
        """
        alertas = []

        if analisis["celular_en_uso"]:
            alertas.append({
                "tipo":       "CELULAR_EN_USO",
                "severidad":  "CRITICA",
                "descripcion": f"{nombre} tiene el celular en uso frente a la cara.",
            })
        elif analisis["tiene_celular"]:
            alertas.append({
                "tipo":       "CELULAR_DETECTADO",
                "severidad":  "MEDIA",
                "descripcion": f"{nombre} tiene un celular visible.",
            })

        if analisis["sin_materiales"] and analisis["nivel_distraccion"] >= 15:
            alertas.append({
                "tipo":       "SIN_MATERIALES",
                "severidad":  "BAJA",
                "descripcion": f"{nombre} no tiene materiales de clase visibles.",
            })

        if analisis["clasificacion"] in ("MUY_DISTRAIDO", "DISTRAIDO"):
            if not any(a["tipo"] == "COMPORTAMIENTO_ANOMALO" for a in alertas):
                alertas.append({
                    "tipo":       "COMPORTAMIENTO_ANOMALO",
                    "severidad":  "MEDIA",
                    "descripcion": f"{nombre} muestra comportamiento distraído ({analisis['nivel_distraccion']}pts).",
                })

        return alertas
