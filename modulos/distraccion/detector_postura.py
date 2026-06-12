"""
DetectorPostura - Detecta postura de distracción usando MediaPipe Pose.
Si mediapipe no está instalado, retorna valores neutros (degradación elegante).
"""
import cv2
import numpy as np
import logging

log = logging.getLogger(__name__)


class DetectorPostura:
    """
    Analiza la postura del estudiante para detectar signos de distracción:
      - Cabeza inclinada hacia abajo (mirando el celular)
      - Espalda curvada
      - Hombros desnivelados
    """

    def __init__(self):
        self._pose      = None
        self._mp_pose   = None
        self._disponible = False
        self._inicializar()

    def _inicializar(self):
        try:
            import mediapipe as mp
            self._mp_pose = mp.solutions.pose
            self._pose = self._mp_pose.Pose(
                static_image_mode=False,
                model_complexity=0,
                smooth_landmarks=True,
                min_detection_confidence=0.55,
                min_tracking_confidence=0.45,
            )
            self._disponible = True
            log.info("MediaPipe Pose inicializado correctamente.")
        except ImportError:
            log.warning("mediapipe no instalado — análisis de postura deshabilitado. "
                        "Instalar con: pip install mediapipe")
        except Exception as e:
            log.warning(f"Error al inicializar MediaPipe: {e}")

    @property
    def disponible(self) -> bool:
        return self._disponible

    # ------------------------------------------------------------------
    def detectar_postura_distraccion(self, frame, persona_bbox: tuple) -> dict:
        """
        Analiza la postura del estudiante en la región del frame.

        Args:
            frame: frame BGR completo
            persona_bbox: (x1, y1, x2, y2) del estudiante

        Returns dict con:
            postura, cabeza_abajo, espalda_curvada, desnivel_hombros,
            angulo_espalda, score_postura (0-100), disponible
        """
        if not self._disponible:
            return self._defecto()

        px1, py1, px2, py2 = map(int, persona_bbox)
        h, w = frame.shape[:2]
        px1 = max(0, px1);  py1 = max(0, py1)
        px2 = min(w, px2);  py2 = min(h, py2)

        region = frame[py1:py2, px1:px2]
        if region.size == 0 or (px2 - px1) < 30 or (py2 - py1) < 60:
            return self._defecto()

        try:
            rgb = cv2.cvtColor(region, cv2.COLOR_BGR2RGB)
            resultado = self._pose.process(rgb)
        except Exception as e:
            log.debug(f"Error en MediaPipe: {e}")
            return self._defecto()

        if not resultado.pose_landmarks:
            return self._defecto()

        lm  = resultado.pose_landmarks.landmark
        MP  = self._mp_pose.PoseLandmark

        try:
            nariz    = lm[MP.NOSE.value]
            ojo_izq  = lm[MP.LEFT_EYE.value]
            hom_izq  = lm[MP.LEFT_SHOULDER.value]
            hom_der  = lm[MP.RIGHT_SHOULDER.value]
            cad_izq  = lm[MP.LEFT_HIP.value]
        except IndexError:
            return self._defecto()

        # Indicador 1: Cabeza abajo (nariz claramente más baja que ojos en coord. normalizada)
        cabeza_abajo = (nariz.y - ojo_izq.y) > 0.06

        # Indicador 2: Espalda curvada — ángulo del vector hombro→cadera
        dx = cad_izq.x - hom_izq.x
        dy = cad_izq.y - hom_izq.y
        angulo = float(abs(np.degrees(np.arctan2(dy, dx))))
        # ~90° = recto; desviación grande = curvado
        espalda_curvada = not (65 < angulo < 115)

        # Indicador 3: Hombros desnivelados (inclinación lateral)
        desnivel_hombros = abs(hom_izq.y - hom_der.y) > 0.07

        # Score de postura
        score = 0
        if cabeza_abajo:        score += 35
        if espalda_curvada:     score += 25
        if desnivel_hombros:    score += 15
        score = min(100, score)

        if score >= 50:
            postura = "muy_distraido"
        elif score >= 25:
            postura = "distraido"
        else:
            postura = "concentrado"

        return {
            "postura":           postura,
            "cabeza_abajo":      cabeza_abajo,
            "espalda_curvada":   espalda_curvada,
            "desnivel_hombros":  desnivel_hombros,
            "angulo_espalda":    round(angulo, 1),
            "score_postura":     score,
            "disponible":        True,
        }

    def _defecto(self) -> dict:
        return {
            "postura":           "desconocido",
            "cabeza_abajo":      False,
            "espalda_curvada":   False,
            "desnivel_hombros":  False,
            "angulo_espalda":    90.0,
            "score_postura":     0,
            "disponible":        False,
        }

    def cerrar(self):
        if self._pose:
            try:
                self._pose.close()
            except Exception:
                pass
