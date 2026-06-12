"""
Base de datos SQLite con SQLAlchemy.
Tablas: estudiantes, sesiones, asistencia, detecciones_objetos, alertas, comportamiento.
"""
import json
from datetime import datetime
from pathlib import Path

from sqlalchemy import (
    create_engine, Column, Integer, String, Float, Boolean,
    DateTime, Text, ForeignKey
)
from sqlalchemy.orm import declarative_base, sessionmaker, relationship

Base = declarative_base()


class Estudiante(Base):
    __tablename__ = "tb_estudiantes"
    id              = Column(Integer, primary_key=True, autoincrement=True)
    nombre          = Column(String(100), nullable=False, unique=True)
    carpeta_fotos   = Column(String(200))
    fecha_registro  = Column(DateTime, default=datetime.now)
    activo          = Column(Boolean, default=True)

    asistencias     = relationship("Asistencia", back_populates="estudiante")
    comportamientos = relationship("ComportamientoEstudiante", back_populates="estudiante")
    alertas         = relationship("Alerta", back_populates="estudiante")


class Sesion(Base):
    __tablename__ = "tb_sesiones"
    id          = Column(Integer, primary_key=True, autoincrement=True)
    materia     = Column(String(100), default="Clase General")
    fecha       = Column(String(20))
    hora_inicio = Column(DateTime, default=datetime.now)
    hora_fin    = Column(DateTime, nullable=True)
    activa      = Column(Boolean, default=True)


class Asistencia(Base):
    __tablename__ = "tb_asistencia"
    id             = Column(Integer, primary_key=True, autoincrement=True)
    sesion_id      = Column(Integer, ForeignKey("tb_sesiones.id"))
    estudiante_id  = Column(Integer, ForeignKey("tb_estudiantes.id"))
    timestamp      = Column(DateTime, default=datetime.now)
    confianza      = Column(Float, default=0.0)
    presente       = Column(Boolean, default=True)

    estudiante     = relationship("Estudiante", back_populates="asistencias")


class DeteccionObjeto(Base):
    __tablename__ = "tb_detecciones_objetos"
    id                   = Column(Integer, primary_key=True, autoincrement=True)
    sesion_id            = Column(Integer, ForeignKey("tb_sesiones.id"))
    estudiante_id        = Column(Integer, ForeignKey("tb_estudiantes.id"), nullable=True)
    nombre_estudiante    = Column(String(100), nullable=True)
    timestamp            = Column(DateTime, default=datetime.now)
    objeto_clase         = Column(String(50))
    confianza            = Column(Float, default=0.0)
    bbox                 = Column(String(100))    # "x1,y1,x2,y2"
    cercano_a_estudiante = Column(Boolean, default=False)


class Alerta(Base):
    __tablename__ = "tb_alertas"
    id                = Column(Integer, primary_key=True, autoincrement=True)
    sesion_id         = Column(Integer, ForeignKey("tb_sesiones.id"))
    estudiante_id     = Column(Integer, ForeignKey("tb_estudiantes.id"), nullable=True)
    nombre_estudiante = Column(String(100), nullable=True)
    tipo_alerta       = Column(String(50))
    timestamp         = Column(DateTime, default=datetime.now)
    confianza         = Column(Float, default=0.0)
    resuelta          = Column(Boolean, default=False)
    descripcion       = Column(Text, default="")
    severidad         = Column(String(20), default="BAJA")   # CRITICA | MEDIA | BAJA

    estudiante        = relationship("Estudiante", back_populates="alertas")


class ComportamientoEstudiante(Base):
    __tablename__ = "tb_comportamiento_estudiante"
    id                  = Column(Integer, primary_key=True, autoincrement=True)
    estudiante_id       = Column(Integer, ForeignKey("tb_estudiantes.id"))
    nombre_estudiante   = Column(String(100), nullable=True)
    sesion_id           = Column(Integer, ForeignKey("tb_sesiones.id"))
    clasificacion       = Column(String(50), default="NORMAL")
    objetos_detectados  = Column(Text, default="[]")   # JSON list
    num_alertas         = Column(Integer, default=0)
    nivel_distraccion   = Column(Integer, default=0)   # 0-100
    timestamp           = Column(DateTime, default=datetime.now)

    estudiante          = relationship("Estudiante", back_populates="comportamientos")


class SnapshotDistraccion(Base):
    """Registro detallado de distracción cada ~1 s por estudiante."""
    __tablename__ = "tb_distraccion"
    id                      = Column(Integer, primary_key=True, autoincrement=True)
    sesion_id               = Column(Integer, ForeignKey("tb_sesiones.id"))
    nombre_estudiante       = Column(String(100))
    timestamp               = Column(DateTime, default=datetime.now)
    # Score combinado
    score_distraccion       = Column(Integer, default=0)    # 0-100
    nivel_distraccion       = Column(String(50), default="")
    principal_factor        = Column(String(50), default="ninguno")
    recomendacion           = Column(String(50), default="ok")
    # Celular
    celular_presente        = Column(Boolean, default=False)
    posicion_celular        = Column(String(30), default="sin_celular")
    # Postura
    postura                 = Column(String(30), default="desconocido")
    score_postura           = Column(Integer, default=0)
    # Acumulados
    tiempo_celular_acumulado = Column(Integer, default=0)   # segundos
    frecuencia_distracciones = Column(Integer, default=0)


# ---------------------------------------------------------------------------

def crear_bd(ruta: str = "attendance.db"):
    """Crea el motor y las tablas. Retorna (engine, Session)."""
    engine = create_engine(f"sqlite:///{ruta}", echo=False)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    return engine, Session


class GestorBD:
    """Wrapper de alto nivel para operaciones frecuentes."""

    def __init__(self, ruta: str = "attendance.db"):
        self.engine, Session = crear_bd(ruta)
        self.Session = Session

    def _sesion(self):
        return self.Session()

    # --- Estudiantes ---
    def registrar_estudiante(self, nombre: str, carpeta_fotos: str) -> int:
        db = self._sesion()
        try:
            est = db.query(Estudiante).filter_by(nombre=nombre).first()
            if not est:
                est = Estudiante(nombre=nombre, carpeta_fotos=carpeta_fotos)
                db.add(est)
                db.commit()
                db.refresh(est)
            return est.id
        finally:
            db.close()

    def listar_estudiantes(self) -> list:
        db = self._sesion()
        try:
            return [{"id": e.id, "nombre": e.nombre, "carpeta": e.carpeta_fotos}
                    for e in db.query(Estudiante).filter_by(activo=True).all()]
        finally:
            db.close()

    def buscar_estudiante(self, nombre: str):
        db = self._sesion()
        try:
            e = db.query(Estudiante).filter_by(nombre=nombre, activo=True).first()
            return {"id": e.id, "nombre": e.nombre} if e else None
        finally:
            db.close()

    # --- Sesiones ---
    def abrir_sesion(self, materia: str = "Clase General") -> int:
        db = self._sesion()
        try:
            db.query(Sesion).filter_by(activa=True).update({"activa": False})
            db.commit()
            s = Sesion(materia=materia, fecha=datetime.now().strftime("%Y-%m-%d"))
            db.add(s)
            db.commit()
            db.refresh(s)
            return s.id
        finally:
            db.close()

    def cerrar_sesion(self, sesion_id: int):
        db = self._sesion()
        try:
            db.query(Sesion).filter_by(id=sesion_id).update(
                {"activa": False, "hora_fin": datetime.now()}
            )
            db.commit()
        finally:
            db.close()

    def sesion_activa(self):
        db = self._sesion()
        try:
            s = db.query(Sesion).filter_by(activa=True).first()
            if not s:
                return None
            return {"id": s.id, "materia": s.materia, "fecha": s.fecha,
                    "hora_inicio": s.hora_inicio.strftime("%H:%M") if s.hora_inicio else ""}
        finally:
            db.close()

    # --- Asistencia ---
    def registrar_asistencia(self, sesion_id: int, nombre: str, confianza: float):
        db = self._sesion()
        try:
            est = db.query(Estudiante).filter_by(nombre=nombre).first()
            if not est:
                return
            existe = db.query(Asistencia).filter_by(
                sesion_id=sesion_id, estudiante_id=est.id).first()
            if not existe:
                db.add(Asistencia(sesion_id=sesion_id, estudiante_id=est.id,
                                  confianza=confianza))
                db.commit()
        finally:
            db.close()

    def asistencia_sesion(self, sesion_id: int) -> list:
        db = self._sesion()
        try:
            rows = (db.query(Asistencia, Estudiante)
                    .join(Estudiante)
                    .filter(Asistencia.sesion_id == sesion_id)
                    .all())
            return [{"nombre": e.nombre, "confianza": a.confianza,
                     "hora": a.timestamp.strftime("%H:%M:%S")} for a, e in rows]
        finally:
            db.close()

    # --- Detecciones de objetos ---
    def registrar_deteccion(self, sesion_id: int, nombre_est: str,
                            objeto_clase: str, confianza: float,
                            bbox: tuple, cercano: bool):
        db = self._sesion()
        try:
            est = db.query(Estudiante).filter_by(nombre=nombre_est).first()
            est_id = est.id if est else None
            bbox_str = ",".join(str(int(v)) for v in bbox)
            db.add(DeteccionObjeto(
                sesion_id=sesion_id, estudiante_id=est_id,
                nombre_estudiante=nombre_est, objeto_clase=objeto_clase,
                confianza=confianza, bbox=bbox_str, cercano_a_estudiante=cercano))
            db.commit()
        finally:
            db.close()

    # --- Alertas ---
    def crear_alerta(self, sesion_id: int, nombre_est: str, tipo: str,
                     severidad: str, descripcion: str, confianza: float = 0.9) -> int:
        db = self._sesion()
        try:
            est = db.query(Estudiante).filter_by(nombre=nombre_est).first()
            est_id = est.id if est else None
            a = Alerta(sesion_id=sesion_id, estudiante_id=est_id,
                       nombre_estudiante=nombre_est, tipo_alerta=tipo,
                       severidad=severidad, descripcion=descripcion, confianza=confianza)
            db.add(a)
            db.commit()
            db.refresh(a)
            return a.id
        finally:
            db.close()

    def alertas_activas(self, sesion_id: int = None) -> list:
        db = self._sesion()
        try:
            q = db.query(Alerta).filter_by(resuelta=False)
            if sesion_id:
                q = q.filter(Alerta.sesion_id == sesion_id)
            return [{"id": a.id, "estudiante": a.nombre_estudiante,
                     "tipo": a.tipo_alerta, "severidad": a.severidad,
                     "descripcion": a.descripcion,
                     "hora": a.timestamp.strftime("%H:%M:%S")} for a in q.all()]
        finally:
            db.close()

    def resolver_alerta(self, alerta_id: int):
        db = self._sesion()
        try:
            db.query(Alerta).filter_by(id=alerta_id).update({"resuelta": True})
            db.commit()
        finally:
            db.close()

    # --- Comportamiento ---
    def actualizar_comportamiento(self, sesion_id: int, nombre_est: str,
                                  clasificacion: str, objetos: list,
                                  num_alertas: int, nivel_distraccion: int):
        db = self._sesion()
        try:
            est = db.query(Estudiante).filter_by(nombre=nombre_est).first()
            est_id = est.id if est else None
            c = (db.query(ComportamientoEstudiante)
                 .filter_by(sesion_id=sesion_id, nombre_estudiante=nombre_est).first())
            if c:
                c.clasificacion      = clasificacion
                c.objetos_detectados = json.dumps(objetos)
                c.num_alertas        = num_alertas
                c.nivel_distraccion  = nivel_distraccion
                c.timestamp          = datetime.now()
            else:
                db.add(ComportamientoEstudiante(
                    estudiante_id=est_id, nombre_estudiante=nombre_est,
                    sesion_id=sesion_id, clasificacion=clasificacion,
                    objetos_detectados=json.dumps(objetos),
                    num_alertas=num_alertas, nivel_distraccion=nivel_distraccion))
            db.commit()
        finally:
            db.close()

    def comportamiento_sesion(self, sesion_id: int) -> list:
        db = self._sesion()
        try:
            rows = db.query(ComportamientoEstudiante).filter_by(sesion_id=sesion_id).all()
            return [{"estudiante": r.nombre_estudiante,
                     "clasificacion": r.clasificacion,
                     "objetos": json.loads(r.objetos_detectados or "[]"),
                     "alertas": r.num_alertas,
                     "nivel_distraccion": r.nivel_distraccion} for r in rows]
        finally:
            db.close()

    # --- Distracción ---
    def guardar_snapshot_distraccion(self, sesion_id: int, nombre_est: str,
                                      score: int, nivel: str, factor: str,
                                      recomendacion: str, celular_presente: bool,
                                      posicion_celular: str, postura: str,
                                      score_postura: int, tiempo_celular: int,
                                      frecuencia: int):
        db = self._sesion()
        try:
            db.add(SnapshotDistraccion(
                sesion_id=sesion_id, nombre_estudiante=nombre_est,
                score_distraccion=score, nivel_distraccion=nivel,
                principal_factor=factor, recomendacion=recomendacion,
                celular_presente=celular_presente, posicion_celular=posicion_celular,
                postura=postura, score_postura=score_postura,
                tiempo_celular_acumulado=tiempo_celular,
                frecuencia_distracciones=frecuencia,
            ))
            db.commit()
        finally:
            db.close()

    def obtener_distraccion_sesion(self, sesion_id: int) -> list:
        db = self._sesion()
        try:
            rows = (db.query(SnapshotDistraccion)
                    .filter_by(sesion_id=sesion_id)
                    .order_by(SnapshotDistraccion.timestamp)
                    .all())
            return [
                {
                    "nombre":        r.nombre_estudiante,
                    "timestamp":     r.timestamp.isoformat(),
                    "score":         r.score_distraccion,
                    "nivel":         r.nivel_distraccion,
                    "factor":        r.principal_factor,
                    "celular":       r.celular_presente,
                    "posicion_cel":  r.posicion_celular,
                    "postura":       r.postura,
                    "tiempo_cel":    r.tiempo_celular_acumulado,
                    "frecuencia":    r.frecuencia_distracciones,
                }
                for r in rows
            ]
        finally:
            db.close()

    def obtener_ultimo_distraccion(self, nombre_est: str, sesion_id: int) -> dict:
        db = self._sesion()
        try:
            r = (db.query(SnapshotDistraccion)
                 .filter_by(sesion_id=sesion_id, nombre_estudiante=nombre_est)
                 .order_by(SnapshotDistraccion.timestamp.desc())
                 .first())
            if not r:
                return {}
            return {
                "score":         r.score_distraccion,
                "nivel":         r.nivel_distraccion,
                "factor":        r.principal_factor,
                "recomendacion": r.recomendacion,
                "celular":       r.celular_presente,
                "posicion_cel":  r.posicion_celular,
                "postura":       r.postura,
                "tiempo_cel":    r.tiempo_celular_acumulado,
                "frecuencia":    r.frecuencia_distracciones,
                "timestamp":     r.timestamp.isoformat(),
            }
        finally:
            db.close()

    def estadisticas_distraccion_sesion(self, sesion_id: int) -> dict:
        db = self._sesion()
        try:
            rows = db.query(SnapshotDistraccion).filter_by(sesion_id=sesion_id).all()
            if not rows:
                return {"estudiantes": [], "score_promedio_clase": 0}

            por_est: dict = {}
            for r in rows:
                n = r.nombre_estudiante
                if n not in por_est:
                    por_est[n] = {"scores": [], "tiempo_max": 0, "freq_max": 0}
                por_est[n]["scores"].append(r.score_distraccion)
                por_est[n]["tiempo_max"] = max(por_est[n]["tiempo_max"],
                                                r.tiempo_celular_acumulado)
                por_est[n]["freq_max"]   = max(por_est[n]["freq_max"],
                                                r.frecuencia_distracciones)

            resumen = []
            for nombre, d in por_est.items():
                scores = d["scores"]
                resumen.append({
                    "nombre":          nombre,
                    "score_promedio":  round(sum(scores) / len(scores), 1),
                    "score_maximo":    max(scores),
                    "tiempo_celular":  d["tiempo_max"],
                    "frecuencia":      d["freq_max"],
                })

            score_clase = round(sum(r["score_promedio"] for r in resumen) / len(resumen), 1)
            return {"estudiantes": resumen, "score_promedio_clase": score_clase}
        finally:
            db.close()

    # --- Estadísticas ---
    def estadisticas_globales(self) -> dict:
        db = self._sesion()
        try:
            total_est  = db.query(Estudiante).count()
            total_ses  = db.query(Sesion).count()
            total_ale  = db.query(Alerta).filter_by(resuelta=False).count()
            total_det  = db.query(DeteccionObjeto).count()
            return {"estudiantes": total_est, "sesiones": total_ses,
                    "alertas_activas": total_ale, "detecciones_total": total_det}
        finally:
            db.close()
