"""
AnalizadorDistraccion - Calcula el score final de distracción (0-100)
combinando celular (YOLO), postura (MediaPipe) y estadísticas de tiempo.
"""
import logging

log = logging.getLogger(__name__)

# Peso máximo por factor
PESOS = {
    "celular_en_uso":   45,
    "celular_en_mano":  28,
    "celular_visible":  12,
    "postura":          30,   # porcentaje del score_postura (0-100) → 0-30
    "tiempo":           15,   # hasta 15 pts si tiempo > 2 min
    "frecuencia":       10,   # hasta 10 pts si frecuencia > 3 eventos
}

# Umbrales de tiempo (segundos) y frecuencia
TIEMPO_BASE      = 120   # 2 minutos antes de penalizar
TIEMPO_POR_PUNTO = 30    # 1 punto extra cada 30 seg adicionales
FRECUENCIA_BASE  = 3     # eventos antes de penalizar


class AnalizadorDistraccion:
    """
    Combina señales de distracción y produce un score y clasificación.
    """

    def calcular_distraccion_total(self, celular_data: dict, postura_data: dict,
                                    tiempo_celular: int = 0,
                                    frecuencia: int = 0) -> dict:
        """
        Args:
            celular_data:    resultado de DetectorCelular
            postura_data:    resultado de DetectorPostura
            tiempo_celular:  segundos acumulados con celular en esta sesión
            frecuencia:      número de eventos distintos de uso de celular

        Returns dict con:
            score_distraccion (0-100), nivel, factores, principal_factor, recomendacion
        """
        score   = 0
        factores = []

        # ---- Factor 1: Celular (hasta 45 pts) ----
        posicion = celular_data.get("posicion", "sin_celular")
        if posicion == "en_mano_usando":
            pts = PESOS["celular_en_uso"]
            score += pts; factores.append(("CELULAR_EN_USO", pts))
        elif posicion == "en_mano_pasivo":
            pts = PESOS["celular_en_mano"]
            score += pts; factores.append(("CELULAR_EN_MANO", pts))
        elif posicion == "visible":
            pts = PESOS["celular_visible"]
            score += pts; factores.append(("CELULAR_VISIBLE", pts))

        # ---- Factor 2: Postura (hasta 30 pts) ----
        if postura_data.get("disponible", False):
            ps    = postura_data.get("score_postura", 0)
            p_pts = int(ps * PESOS["postura"] / 100)
            if p_pts > 0:
                score += p_pts; factores.append(("POSTURA", p_pts))

        # ---- Factor 3: Tiempo acumulado (hasta 15 pts) ----
        if tiempo_celular > TIEMPO_BASE:
            t_pts = min(PESOS["tiempo"],
                        int((tiempo_celular - TIEMPO_BASE) / TIEMPO_POR_PUNTO))
            if t_pts > 0:
                score += t_pts; factores.append(("TIEMPO_CELULAR", t_pts))

        # ---- Factor 4: Frecuencia de eventos (hasta 10 pts) ----
        if frecuencia > FRECUENCIA_BASE:
            f_pts = min(PESOS["frecuencia"], frecuencia - FRECUENCIA_BASE)
            if f_pts > 0:
                score += f_pts; factores.append(("FRECUENCIA", f_pts))

        score = min(100, score)

        # Clasificar
        if score < 20:
            nivel = "muy_concentrado";       rec = "ok"
        elif score < 40:
            nivel = "concentrado";           rec = "ok"
        elif score < 60:
            nivel = "ligeramente_distraido"; rec = "monitorear"
        elif score < 80:
            nivel = "distraido";             rec = "llamar_atencion"
        else:
            nivel = "muy_distraido";         rec = "intervenir_inmediato"

        principal = max(factores, key=lambda x: x[1])[0] if factores else "ninguno"

        return {
            "score_distraccion": int(score),
            "nivel":             nivel,
            "factores":          factores,
            "principal_factor":  principal,
            "recomendacion":     rec,
        }

    # ------------------------------------------------------------------
    @staticmethod
    def nivel_a_color(nivel: str) -> str:
        """Retorna color hex para el nivel."""
        colores = {
            "muy_concentrado":       "#4CAF50",
            "concentrado":           "#8BC34A",
            "ligeramente_distraido": "#FFC107",
            "distraido":             "#FF5722",
            "muy_distraido":         "#F44336",
        }
        return colores.get(nivel, "#9E9E9E")

    @staticmethod
    def nivel_a_etiqueta(nivel: str) -> str:
        etiquetas = {
            "muy_concentrado":       "Muy concentrado",
            "concentrado":           "Concentrado",
            "ligeramente_distraido": "Ligeramente distraído",
            "distraido":             "Distraído",
            "muy_distraido":         "Muy distraído",
        }
        return etiquetas.get(nivel, "Desconocido")
