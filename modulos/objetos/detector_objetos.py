"""
DetectorObjetos - Wrapper de YOLOv8 para detección en tiempo real.
Detecta personas y objetos relevantes al aula (COCO classes).
yolov8n.pt se descarga automáticamente la primera vez.
"""
import cv2
import numpy as np
import logging
from pathlib import Path

log = logging.getLogger(__name__)

# Clases COCO relevantes al aula
CLASES_INTERES = {
    0:  "persona",
    24: "mochila",
    26: "paraguas",
    39: "botella",
    41: "taza",
    63: "laptop",
    64: "mouse",
    67: "celular",
    73: "libro",
    76: "tijeras",
    84: "libro2",
}

COLORES = {
    "persona":  (50,  205, 50),
    "celular":  (0,   0,   220),
    "mochila":  (0,   140, 255),
    "laptop":   (148, 0,   211),
    "libro":    (0,   200, 200),
    "botella":  (200, 200, 0),
    "default":  (200, 200, 200),
}

CONFIANZA_MIN = 0.45


class DetectorObjetos:

    def __init__(self, confianza_min: float = CONFIANZA_MIN,
                 modelo_path: str = "yolov8n.pt"):
        self.confianza_min = confianza_min
        self.modelo_path   = modelo_path
        self.modelo        = None
        self._cargar()

    def _cargar(self):
        try:
            from ultralytics import YOLO
            self.modelo = YOLO(self.modelo_path)
            log.info(f"YOLOv8 cargado: {self.modelo_path}")
        except Exception as e:
            log.error(f"Error cargando YOLO: {e}")
            raise

    # ------------------------------------------------------------------
    def detectar_frame(self, frame) -> dict:
        """
        Retorna dict con 'personas' y 'objetos', cada uno lista de dicts:
          {clase, id_clase, confianza, bbox:(x1,y1,x2,y2), centroide:(cx,cy), area}
        """
        if frame is None or self.modelo is None:
            return {"personas": [], "objetos": []}

        resultados = self.modelo(frame, verbose=False, conf=self.confianza_min)[0]

        personas = []
        objetos  = []

        for box in resultados.boxes:
            cls_id = int(box.cls[0])
            if cls_id not in CLASES_INTERES:
                continue

            conf  = float(box.conf[0])
            x1, y1, x2, y2 = map(int, box.xyxy[0])
            cx = (x1 + x2) // 2
            cy = (y1 + y2) // 2
            area = (x2 - x1) * (y2 - y1)

            clase = CLASES_INTERES[cls_id]
            det = {
                "clase":     clase,
                "id_clase":  cls_id,
                "confianza": round(conf, 3),
                "bbox":      (x1, y1, x2, y2),
                "centroide": (cx, cy),
                "area":      area,
            }

            if cls_id == 0:
                personas.append(det)
            else:
                objetos.append(det)

        return {"personas": personas, "objetos": objetos}

    # ------------------------------------------------------------------
    def obtener_objetos_persona(self, persona_bbox: tuple, objetos: list,
                                 margen: float = 0.5) -> list:
        """
        Filtra objetos que están dentro o cerca del bbox de la persona.
        margen: fracción extra del bbox para considerar "cercano".
        """
        px1, py1, px2, py2 = persona_bbox
        pw = px2 - px1
        ph = py2 - py1

        # Expandir bbox de la persona
        ex1 = px1 - int(pw * margen)
        ey1 = py1 - int(ph * margen * 0.5)
        ex2 = px2 + int(pw * margen)
        ey2 = py2 + int(ph * margen * 0.5)

        cercanos = []
        for obj in objetos:
            cx, cy = obj["centroide"]
            if ex1 <= cx <= ex2 and ey1 <= cy <= ey2:
                cercanos.append(obj)

        return cercanos

    # ------------------------------------------------------------------
    def dibujar_detecciones(self, frame, personas: list, objetos: list,
                             identidades: dict = None) -> None:
        """Dibuja bboxes y etiquetas en el frame (in-place)."""
        for persona in personas:
            x1, y1, x2, y2 = persona["bbox"]
            nombre = (identidades or {}).get(id(persona), {}).get("nombre", "?")
            conf   = persona["confianza"]
            color  = COLORES["persona"]
            label  = f"{nombre} ({conf:.0%})" if nombre != "?" else f"Persona {conf:.0%}"
            _draw_box(frame, x1, y1, x2, y2, label, color)

        for obj in objetos:
            x1, y1, x2, y2 = obj["bbox"]
            clase  = obj["clase"]
            conf   = obj["confianza"]
            color  = COLORES.get(clase, COLORES["default"])
            label  = f"{clase} {conf:.0%}"
            _draw_box(frame, x1, y1, x2, y2, label, color, grosor=1)


def _draw_box(frame, x1, y1, x2, y2, label, color, grosor=2):
    cv2.rectangle(frame, (x1, y1), (x2, y2), color, grosor)
    (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 1)
    bg_y1 = max(0, y1 - th - 8)
    cv2.rectangle(frame, (x1, bg_y1), (x1 + tw + 6, y1), color, -1)
    cv2.putText(frame, label, (x1 + 3, y1 - 4),
                cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 0), 1, cv2.LINE_AA)
