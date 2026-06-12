"""
DetectorCelular - Analiza posición del celular relativa al estudiante.
Reutiliza objetos ya detectados por YOLO (sin inferencia adicional).
"""
import numpy as np
import logging

log = logging.getLogger(__name__)

# Distancias en píxeles desde el centro de la cabeza al centro del celular
DIST_EN_USO  = 130   # celular muy cerca de la cabeza → en uso
DIST_EN_MANO = 280   # celular en mano pero no mirando


class DetectorCelular:
    """
    Determina si un estudiante usa el celular y con qué intensidad.
    Recibe los objetos cercanos ya filtrados por YOLO.
    """

    def __init__(self, dist_en_uso: int = DIST_EN_USO,
                 dist_en_mano: int = DIST_EN_MANO):
        self.dist_en_uso  = dist_en_uso
        self.dist_en_mano = dist_en_mano

    def detectar_celular_y_posicion(self, persona_bbox: tuple,
                                     objetos_cercanos: list) -> dict:
        """
        Args:
            persona_bbox: (x1, y1, x2, y2) del estudiante
            objetos_cercanos: lista de objetos YOLO filtrados para esta persona

        Returns dict con:
            tiene_celular, posicion, distancia_cabeza, confianza, bbox_celular
        """
        celulares = [o for o in objetos_cercanos if o["clase"] == "celular"]
        if not celulares:
            return {
                "tiene_celular":    False,
                "posicion":         "sin_celular",
                "distancia_cabeza": float("inf"),
                "confianza":        0.0,
                "bbox_celular":     None,
            }

        # El más confiable
        cel = max(celulares, key=lambda x: x["confianza"])

        px1, py1, px2, py2 = persona_bbox
        alto = py2 - py1
        # Centro aprox. de la cabeza: parte superior 12% del bbox persona
        cab_cx = (px1 + px2) // 2
        cab_cy = py1 + int(alto * 0.12)

        cx, cy = cel["centroide"]
        dist = float(np.sqrt((cab_cx - cx) ** 2 + (cab_cy - cy) ** 2))

        if dist < self.dist_en_uso:
            posicion = "en_mano_usando"
        elif dist < self.dist_en_mano:
            posicion = "en_mano_pasivo"
        else:
            posicion = "visible"

        return {
            "tiene_celular":    True,
            "posicion":         posicion,
            "distancia_cabeza": round(dist, 1),
            "confianza":        cel["confianza"],
            "bbox_celular":     cel["bbox"],
        }
