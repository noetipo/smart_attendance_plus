"""
RegistradorEstudiantes - Captura fotos y genera encodings de estudiantes.
Usa face_recognition (ResNet-34, 128-D embeddings).
"""
import cv2
import os
import pickle
import logging
import time
from pathlib import Path
from typing import Optional

log = logging.getLogger(__name__)

DATOS_DIR = "datos_rostros"
MODELOS_DIR = "modelos_entrenados"
FOTOS_POR_PERSONA = 20
THRESHOLD_CALIDAD = 80   # Laplacian para nitidez


class RegistradorEstudiantes:

    def __init__(self, datos_dir: str = DATOS_DIR,
                 modelos_dir: str = MODELOS_DIR,
                 gestor_bd=None):
        self.datos_dir   = Path(datos_dir)
        self.modelos_dir = Path(modelos_dir)
        self.gestor_bd   = gestor_bd
        self.fr          = None
        self._cargar_fr()

    def _cargar_fr(self):
        try:
            import face_recognition
            self.fr = face_recognition
        except ImportError:
            log.warning("face_recognition no disponible.")

    # ------------------------------------------------------------------
    def registrar_por_camara(self, nombre: str,
                              n_fotos: int = FOTOS_POR_PERSONA,
                              camara: int = 0) -> bool:
        """Captura n_fotos del estudiante y guarda en datos_rostros/<Nombre>/."""
        nombre = nombre.strip().title()
        if not nombre:
            print("  Nombre vacío.")
            return False

        carpeta = self.datos_dir / nombre
        carpeta.mkdir(parents=True, exist_ok=True)

        cam = cv2.VideoCapture(camara)
        if not cam.isOpened():
            print("  No se pudo abrir la cámara.")
            return False

        cam.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cam.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

        face_cascade = cv2.CascadeClassifier(
            cv2.data.haarcascades + "haarcascade_frontalface_default.xml")

        capturadas = 0
        total_existentes = len(list(carpeta.glob("*.jpg")))

        print(f"\n  Registrando a '{nombre}'. Necesito {n_fotos} fotos.")
        print("  Mira a la cámara. Presiona ESPACIO para capturar, Q para salir.\n")

        while capturadas < n_fotos:
            ok, frame = cam.read()
            if not ok:
                break

            gris    = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            rostros = face_cascade.detectMultiScale(
                cv2.equalizeHist(gris), 1.2, 5, minSize=(80, 80))

            for (x, y, w, h) in rostros:
                cv2.rectangle(frame, (x, y), (x+w, y+h), (0, 220, 0), 2)

            # HUD
            cv2.rectangle(frame, (0, 0), (640, 30), (20, 20, 60), -1)
            cv2.putText(frame,
                f"{nombre} | {capturadas}/{n_fotos} capturadas | ESPACIO=capturar Q=salir",
                (6, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (100, 220, 255), 1)

            cv2.imshow(f"Registrar: {nombre}", frame)
            key = cv2.waitKey(1) & 0xFF

            if key == ord("q") or key == 27:
                break

            if key == ord(" ") and len(rostros) > 0:
                # Verificar calidad
                roi = gris[rostros[0][1]:rostros[0][1]+rostros[0][3],
                           rostros[0][0]:rostros[0][0]+rostros[0][2]]
                nitidez = cv2.Laplacian(roi, cv2.CV_64F).var()
                if nitidez < THRESHOLD_CALIDAD:
                    print(f"  Imagen borrosa (nitidez={nitidez:.0f}). Intenta de nuevo.")
                    continue

                idx  = total_existentes + capturadas + 1
                ruta = str(carpeta / f"{nombre}_{idx:04d}.jpg")
                cv2.imwrite(ruta, frame)
                capturadas += 1
                print(f"  [{capturadas}/{n_fotos}] Guardada: {ruta}")
                time.sleep(0.1)

        cam.release()
        cv2.destroyAllWindows()

        if capturadas == 0:
            print("  No se capturó ninguna foto.")
            return False

        print(f"\n  {capturadas} fotos guardadas en {carpeta}")

        # Registrar en BD
        if self.gestor_bd:
            self.gestor_bd.registrar_estudiante(nombre, str(carpeta))

        # Reentrenar automáticamente
        print("  Generando encodings...")
        ok_enc = self.generar_encodings()
        if ok_enc:
            print("  Encodings actualizados.")
        return True

    # ------------------------------------------------------------------
    def registrar_desde_directorio(self, directorio: str) -> bool:
        """Registra un estudiante desde fotos ya existentes en un directorio."""
        carpeta = Path(directorio)
        nombre  = carpeta.name.strip().title()
        if not carpeta.exists():
            print(f"  Directorio no encontrado: {directorio}")
            return False

        if self.gestor_bd:
            self.gestor_bd.registrar_estudiante(nombre, str(carpeta))
        print(f"  Registrado: {nombre} ({len(list(carpeta.glob('*.jpg')))} fotos)")
        return True

    # ------------------------------------------------------------------
    def generar_encodings(self) -> bool:
        """
        Recorre datos_rostros/<Nombre>/*.jpg, genera encodings con face_recognition
        y guarda en modelos_entrenados/encodings.pkl.
        """
        if not self.fr:
            print("  face_recognition no disponible.")
            return False

        encodings = []
        etiquetas = []
        label_map = {}
        label_id  = 0

        if not self.datos_dir.exists():
            print(f"  Directorio de datos no encontrado: {self.datos_dir}")
            return False

        personas = [d for d in sorted(self.datos_dir.iterdir()) if d.is_dir()]
        if not personas:
            print("  No hay personas registradas.")
            return False

        print(f"  Procesando {len(personas)} persona(s)...")

        for carpeta in personas:
            nombre = carpeta.name
            label_map[label_id] = nombre
            fotos = list(carpeta.glob("*.jpg")) + list(carpeta.glob("*.png"))
            enc_persona = 0

            for foto in fotos:
                img = cv2.imread(str(foto))
                if img is None:
                    continue
                img_rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
                locs    = self.fr.face_locations(img_rgb)
                encs    = self.fr.face_encodings(img_rgb, locs)
                for enc in encs:
                    encodings.append(enc)
                    etiquetas.append(label_id)
                    enc_persona += 1

            print(f"    {nombre}: {enc_persona} encodings de {len(fotos)} fotos")
            label_id += 1

        if not encodings:
            print("  No se encontraron caras en las imágenes.")
            return False

        self.modelos_dir.mkdir(parents=True, exist_ok=True)
        ruta = self.modelos_dir / "encodings.pkl"
        with open(str(ruta), "wb") as f:
            pickle.dump({"encodings": encodings,
                         "etiquetas": etiquetas,
                         "label_map": label_map}, f)

        print(f"  Encodings guardados: {ruta}")
        print(f"  Total: {len(encodings)} encodings, {len(personas)} personas")
        return True

    # ------------------------------------------------------------------
    def listar_registrados(self) -> list:
        if not self.datos_dir.exists():
            return []
        return [d.name for d in sorted(self.datos_dir.iterdir()) if d.is_dir()]
