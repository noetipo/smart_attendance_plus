"""
ProcesadorAsistencia - Pipeline principal:
  1. YOLOv8 detecta personas + objetos
  2. face_recognition identifica estudiantes
  3. AnalizadorComportamiento evalúa distracciones
  4. GestorAlertas genera alertas
  5. BD almacena todo
"""
import cv2
import numpy as np
import pickle
import logging
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

from modulos.objetos.detector_objetos import DetectorObjetos, _draw_box
from modulos.objetos.analizador_comportamiento import AnalizadorComportamiento
from modulos.objetos.gestor_alertas import GestorAlertas
from modulos.distraccion.detector_celular import DetectorCelular
from modulos.distraccion.detector_postura import DetectorPostura
from modulos.distraccion.analizador_distraccion import AnalizadorDistraccion
from modulos.distraccion.rastreador_tiempo import RastreadorTiempoDistraccion
from modulos.distraccion.alertas_distraccion import AlertasDistraccion

log = logging.getLogger(__name__)

MODELOS_DIR        = "modelos_entrenados"
THRESHOLD_FR       = 0.55
PROCESAR_CADA      = 2    # Reconocimiento facial cada N frames
DISTRACCION_CADA   = 5    # Análisis postura cada N frames (MediaPipe es costoso)
GUARDAR_DIST_CADA  = 30   # Guardar snapshot en BD cada N frames (~1s a 30fps)


class ProcesadorAsistencia:
    """
    Clase central del sistema. Puede funcionar en modo:
      - stream: frame a frame, para el servidor web
      - cli:    loop propio con ventana OpenCV
    """

    def __init__(self, gestor_bd=None, sesion_id: int = None,
                 modelos_dir: str = MODELOS_DIR):
        self.gestor_bd   = gestor_bd
        self.sesion_id   = sesion_id
        self.modelos_dir = Path(modelos_dir)

        # Sub-módulos principales
        self.detector   = None
        self.analizador = AnalizadorComportamiento()
        self.alertas    = GestorAlertas(gestor_bd=gestor_bd, sesion_id=sesion_id)

        # Sub-módulos de distracción
        self.det_celular    = DetectorCelular()
        self.det_postura    = DetectorPostura()
        self.analizador_dist = AnalizadorDistraccion()
        self.rastreador     = RastreadorTiempoDistraccion()
        self.alertas_dist   = AlertasDistraccion(gestor_alertas=self.alertas)

        # Estado face_recognition
        self.fr          = None
        self.encodings   = []
        self.etiquetas   = []
        self.label_map   = {}

        # Estado del stream
        self.corriendo   = False
        self.frame_count = 0
        self.fps_actual  = 0
        self._ultimo_fps = time.time()
        self._fps_counter = 0

        # Cache de resultados por frame (para no procesar cada frame)
        self._cache_personas    = []
        self._cache_objetos     = []
        self._cache_identidades = {}   # id(det) -> {nombre, confianza}
        self._cache_analisis    = {}   # nombre -> dict analisis
        self._cache_postura     = {}   # nombre -> dict postura (menos frecuente)
        self._cache_distraccion = {}   # nombre -> dict distraccion

        # Estado público para la API
        self.detecciones_actuales = {}
        self.lock = threading.Lock()

        self._inicializar()

    # ------------------------------------------------------------------
    def _inicializar(self):
        # YOLO
        try:
            self.detector = DetectorObjetos()
            log.info("YOLOv8 inicializado")
        except Exception as e:
            log.error(f"No se pudo inicializar YOLO: {e}")

        # face_recognition
        try:
            import face_recognition
            self.fr = face_recognition
        except ImportError:
            log.warning("face_recognition no disponible.")

        self._cargar_encodings()

    def _cargar_encodings(self):
        ruta = self.modelos_dir / "encodings.pkl"
        if not ruta.exists():
            log.info(f"Encodings no encontrados en {ruta}. Sin reconocimiento facial.")
            return
        try:
            with open(str(ruta), "rb") as f:
                datos = pickle.load(f)
            self.encodings  = datos["encodings"]
            self.etiquetas  = datos["etiquetas"]
            self.label_map  = datos["label_map"]
            log.info(f"Encodings cargados: {len(self.encodings)} | {list(self.label_map.values())}")
        except Exception as e:
            log.error(f"Error cargando encodings: {e}")

    def recargar_encodings(self):
        self._cargar_encodings()

    def set_sesion(self, sesion_id: int):
        self.sesion_id = sesion_id
        self.alertas.set_sesion(sesion_id)
        self.rastreador.resetear()         # resetear tiempo al iniciar nueva sesión
        self._cache_distraccion.clear()
        self._cache_postura.clear()

    # ------------------------------------------------------------------
    def _identificar_cara(self, img_rgb, loc) -> tuple:
        """Identifica una cara por su localización. Retorna (nombre, confianza)."""
        if not self.fr or not self.encodings:
            return "Desconocido", 0.0

        try:
            encs = self.fr.face_encodings(img_rgb, [loc])
            if not encs:
                return "Desconocido", 0.0

            dists  = self.fr.face_distance(self.encodings, encs[0])
            idx    = int(np.argmin(dists))
            dist   = float(dists[idx])
            if dist < THRESHOLD_FR:
                nombre    = self.label_map.get(self.etiquetas[idx], "Desconocido")
                confianza = round((1.0 - dist) * 100, 1)
                return nombre, confianza
        except Exception as e:
            log.debug(f"Error identificando cara: {e}")

        return "Desconocido", 0.0

    # ------------------------------------------------------------------
    def _match_persona_cara(self, personas: list, face_locs: list,
                             face_ids: list, h_frame: int) -> dict:
        """
        Asigna cada cara (top,right,bottom,left) a la persona YOLO más cercana.
        Retorna dict: id(persona_det) -> {nombre, confianza}
        """
        mapping = {}
        for (nombre, confianza), (top, right, bottom, left) in zip(face_ids, face_locs):
            face_cx = (left + right) // 2
            face_cy = (top + bottom) // 2

            best_p  = None
            best_d  = float("inf")
            for p in personas:
                px1, py1, px2, py2 = p["bbox"]
                head_cx = (px1 + px2) // 2
                head_cy = py1 + int((py2 - py1) * 0.15)   # 15% desde arriba
                dist = np.sqrt((face_cx - head_cx)**2 + (face_cy - head_cy)**2)
                persona_h = py2 - py1
                if dist < best_d and dist < persona_h * 0.6:
                    best_d = dist
                    best_p = p

            if best_p is not None:
                mapping[id(best_p)] = {"nombre": nombre, "confianza": confianza}

        return mapping

    # ------------------------------------------------------------------
    def procesar_frame(self, frame) -> tuple:
        """
        Procesa un frame y retorna (frame_anotado, estado_dict).
        estado_dict: {personas:[{nombre,confianza,bbox,objetos,analisis}],
                      alertas_activas: int, fps: int}
        """
        if frame is None or self.detector is None:
            return frame, {}

        self.frame_count += 1

        # ---- FPS ----
        self._fps_counter += 1
        ahora = time.time()
        if ahora - self._ultimo_fps >= 1.0:
            self.fps_actual  = self._fps_counter
            self._fps_counter = 0
            self._ultimo_fps  = ahora

        # ---- YOLO (cada frame) ----
        det = self.detector.detectar_frame(frame)
        personas = det["personas"]
        objetos  = det["objetos"]

        # ---- Face recognition (cada PROCESAR_CADA frames) ----
        identidades = {}
        if self.fr and self.encodings and (self.frame_count % PROCESAR_CADA == 0):
            pequeño = cv2.resize(frame, (0, 0), fx=0.5, fy=0.5)
            img_rgb = cv2.cvtColor(pequeño, cv2.COLOR_BGR2RGB)
            face_locs = self.fr.face_locations(img_rgb, model="hog")
            face_ids  = []
            for loc in face_locs:
                nombre, conf = self._identificar_cara(img_rgb, loc)
                face_ids.append((nombre, conf))
            # Escalar coordenadas ×2
            face_locs_full = [(t*2, r*2, b*2, l*2) for t, r, b, l in face_locs]
            identidades = self._match_persona_cara(
                personas, face_locs_full, face_ids, frame.shape[0])
            self._cache_identidades = identidades
        else:
            identidades = self._cache_identidades

        # ---- Análisis de comportamiento + distracción ----
        estado_personas = []
        analisis_frame  = {}
        correr_postura  = (self.frame_count % DISTRACCION_CADA == 0)

        for p in personas:
            info      = identidades.get(id(p), {"nombre": "Desconocido", "confianza": 0.0})
            nombre    = info["nombre"]
            confianza = info["confianza"]

            obj_cercanos = self.detector.obtener_objetos_persona(p["bbox"], objetos)
            analisis     = self.analizador.analizar_persona_completa(p["bbox"], obj_cercanos)
            analisis_frame[nombre] = analisis

            # ---- Módulo de distracción avanzado ----
            celular_data = self.det_celular.detectar_celular_y_posicion(
                p["bbox"], obj_cercanos)

            # Postura: solo cada DISTRACCION_CADA frames para ahorrar CPU
            if correr_postura or nombre not in self._cache_postura:
                postura_data = self.det_postura.detectar_postura_distraccion(
                    frame, p["bbox"])
                self._cache_postura[nombre] = postura_data
            else:
                postura_data = self._cache_postura.get(nombre,
                                                        self.det_postura._defecto())

            # Actualizar rastreador de tiempo
            self.rastreador.procesar_frame(nombre, celular_data)
            stats_tiempo = self.rastreador.obtener_estadisticas(nombre)

            # Score combinado de distracción
            dist_avanzada = self.analizador_dist.calcular_distraccion_total(
                celular_data, postura_data,
                stats_tiempo["tiempo_total_celular"],
                stats_tiempo["frecuencia_eventos"])
            self._cache_distraccion[nombre] = {
                **dist_avanzada,
                **stats_tiempo,
                "celular_data": celular_data,
                "postura_data": postura_data,
            }

            # Generar alertas combinadas
            if nombre != "Desconocido":
                # Alertas de objetos (sistema existente)
                pedidas = self.analizador.generar_alertas_necesarias(nombre, analisis)
                self.alertas.procesar_alertas(nombre, pedidas)

                # Alertas de distracción avanzada
                self.alertas_dist.evaluar_y_alertar(
                    nombre, dist_avanzada, stats_tiempo, postura_data)

                # Registrar asistencia + comportamiento en BD
                if self.gestor_bd and self.sesion_id:
                    self.gestor_bd.registrar_asistencia(
                        self.sesion_id, nombre, confianza)

                    # Usar score avanzado para el nivel de distracción
                    self.gestor_bd.actualizar_comportamiento(
                        self.sesion_id, nombre,
                        analisis["clasificacion"],
                        analisis["objetos_lista"],
                        analisis["celular_en_uso"] + analisis["tiene_celular"],
                        dist_avanzada["score_distraccion"])

                    for obj in obj_cercanos:
                        self.gestor_bd.registrar_deteccion(
                            self.sesion_id, nombre,
                            obj["clase"], obj["confianza"],
                            obj["bbox"], True)

                    # Guardar snapshot de distracción cada GUARDAR_DIST_CADA frames
                    if self.frame_count % GUARDAR_DIST_CADA == 0:
                        try:
                            self.gestor_bd.guardar_snapshot_distraccion(
                                sesion_id=self.sesion_id,
                                nombre_est=nombre,
                                score=dist_avanzada["score_distraccion"],
                                nivel=dist_avanzada["nivel"],
                                factor=dist_avanzada["principal_factor"],
                                recomendacion=dist_avanzada["recomendacion"],
                                celular_presente=celular_data["tiene_celular"],
                                posicion_celular=celular_data["posicion"],
                                postura=postura_data["postura"],
                                score_postura=postura_data["score_postura"],
                                tiempo_celular=stats_tiempo["tiempo_total_celular"],
                                frecuencia=stats_tiempo["frecuencia_eventos"],
                            )
                        except Exception as e:
                            log.debug(f"Error guardando snapshot distracción: {e}")

            estado_personas.append({
                "nombre":      nombre,
                "confianza":   confianza,
                "bbox":        p["bbox"],
                "objetos":     [o["clase"] for o in obj_cercanos],
                "analisis":    analisis,
                "distraccion": self._cache_distraccion.get(nombre, {}),
            })

        # ---- Dibujar anotaciones ----
        self._dibujar(frame, personas, objetos, identidades, analisis_frame)

        # ---- Estado público ----
        with self.lock:
            self.detecciones_actuales = {
                p["nombre"]: p for p in estado_personas
            }

        resumen_alertas = self.alertas.resumen()

        return frame, {
            "personas":       estado_personas,
            "objetos_totales": len(objetos),
            "alertas_activas": resumen_alertas["total"],
            "alertas_criticas": resumen_alertas["criticas"],
            "fps":            self.fps_actual,
        }

    # ------------------------------------------------------------------
    def _dibujar(self, frame, personas, objetos, identidades, analisis):
        # Personas
        for p in personas:
            x1, y1, x2, y2 = p["bbox"]
            info    = identidades.get(id(p), {"nombre": "?", "confianza": 0})
            nombre  = info["nombre"]
            conf    = info["confianza"]

            # Usar score avanzado de distracción si disponible
            dist    = self._cache_distraccion.get(nombre, {})
            nivel   = dist.get("score_distraccion",
                               analisis.get(nombre, {}).get("nivel_distraccion", 0))

            if nivel >= 70:
                color = (0, 0, 220)
            elif nivel >= 45:
                color = (0, 100, 255)
            elif nivel >= 20:
                color = (0, 180, 255)
            else:
                color = (50, 205, 50)

            label = f"{nombre} {conf:.0f}%" if conf else "Persona"
            _draw_box(frame, x1, y1, x2, y2, label, color, grosor=2)

            if nivel > 0:
                factor = dist.get("principal_factor", "")
                tag    = f"dist:{nivel}" + (f" [{factor}]" if factor and factor != "ninguno" else "")
                cv2.putText(frame, tag, (x1, y2 + 16),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.40, color, 1)

        # Objetos
        from modulos.objetos.detector_objetos import COLORES
        for obj in objetos:
            x1, y1, x2, y2 = obj["bbox"]
            clase = obj["clase"]
            color = COLORES.get(clase, COLORES["default"])
            _draw_box(frame, x1, y1, x2, y2, f"{clase} {obj['confianza']:.0%}",
                      color, grosor=1)

        # HUD
        cv2.rectangle(frame, (0, 0), (420, 28), (20, 20, 60), -1)
        ses_txt = f"Sesion:{self.sesion_id}" if self.sesion_id else "Sin sesion"
        ale_txt = f"Alertas:{self.alertas.resumen()['total']}"
        cv2.putText(frame,
            f"Smart Attendance+ | FPS:{self.fps_actual} | {ses_txt} | {ale_txt}",
            (6, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.44, (100, 220, 255), 1)

    # ------------------------------------------------------------------
    def obtener_estado(self) -> dict:
        with self.lock:
            return dict(self.detecciones_actuales)

    def obtener_distraccion_en_vivo(self) -> list:
        """Retorna lista con datos de distracción actuales por estudiante."""
        with self.lock:
            resultado = []
            for nombre, datos in self.detecciones_actuales.items():
                dist = datos.get("distraccion", {})
                stats = self.rastreador.obtener_estadisticas(nombre)
                resultado.append({
                    "nombre":              nombre,
                    "score_distraccion":   dist.get("score_distraccion", 0),
                    "nivel":               dist.get("nivel", "desconocido"),
                    "principal_factor":    dist.get("principal_factor", "ninguno"),
                    "recomendacion":       dist.get("recomendacion", "ok"),
                    "celular_presente":    dist.get("celular_data", {}).get("tiene_celular", False),
                    "posicion_celular":    dist.get("celular_data", {}).get("posicion", "sin_celular"),
                    "postura":             dist.get("postura_data", {}).get("postura", "desconocido"),
                    "score_postura":       dist.get("postura_data", {}).get("score_postura", 0),
                    "tiempo_celular":      stats.get("tiempo_total_celular", 0),
                    "porcentaje_tiempo":   stats.get("porcentaje_tiempo", 0.0),
                    "frecuencia_eventos":  stats.get("frecuencia_eventos", 0),
                })
            return resultado

    def obtener_alertas_activas(self) -> list:
        return self.alertas.obtener_alertas_activas()

    def resolver_alerta(self, alerta_id: int):
        self.alertas.resolver_alerta(alerta_id)

    def personas_conocidas(self) -> list:
        return list(self.label_map.values())

    # ------------------------------------------------------------------
    def ejecutar_cli(self, camara: int = 0):
        """Loop standalone con ventana OpenCV."""
        cam = cv2.VideoCapture(camara)
        if not cam.isOpened():
            print("  No se pudo abrir la cámara.")
            return

        cam.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cam.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        print("  Smart Attendance+ en vivo. Presiona Q para salir.")

        while True:
            ok, frame = cam.read()
            if not ok:
                break

            frame_out, _ = self.procesar_frame(frame)
            cv2.imshow("Smart Attendance+", frame_out)
            if cv2.waitKey(1) & 0xFF in (ord("q"), 27):
                break

        cam.release()
        cv2.destroyAllWindows()
