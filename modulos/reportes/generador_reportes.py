"""
GeneradorReportes - Genera reportes en PDF (ReportLab) y CSV (pandas).
Tipos: asistencia, comportamiento, distracciones, análisis individual, ejecutivo.
"""
import json
import logging
from datetime import datetime
from pathlib import Path

log = logging.getLogger(__name__)

REPORTES_DIR = "reportes"


class GeneradorReportes:

    def __init__(self, gestor_bd, estadisticas, reportes_dir: str = REPORTES_DIR):
        self.gestor_bd    = gestor_bd
        self.estadisticas = estadisticas
        self.reportes_dir = Path(reportes_dir)
        self.reportes_dir.mkdir(exist_ok=True)

    # ------------------------------------------------------------------
    def _timestamp(self) -> str:
        return datetime.now().strftime("%Y%m%d_%H%M%S")

    # ------------------------------------------------------------------
    def reporte_asistencia_csv(self, sesion_id: int) -> str:
        """Genera CSV con asistencia de la sesión."""
        try:
            import pandas as pd
        except ImportError:
            log.error("pandas no instalado.")
            return ""

        filas = self.gestor_bd.asistencia_sesion(sesion_id)
        if not filas:
            log.warning("Sin datos de asistencia.")
            return ""

        df   = pd.DataFrame(filas)
        ruta = self.reportes_dir / f"asistencia_sesion{sesion_id}_{self._timestamp()}.csv"
        df.to_csv(str(ruta), index=False, encoding="utf-8")
        log.info(f"Reporte asistencia: {ruta}")
        return str(ruta)

    # ------------------------------------------------------------------
    def reporte_comportamiento_csv(self, sesion_id: int) -> str:
        try:
            import pandas as pd
        except ImportError:
            return ""

        filas = self.gestor_bd.comportamiento_sesion(sesion_id)
        if not filas:
            return ""

        rows = []
        for f in filas:
            rows.append({
                "estudiante":         f["estudiante"],
                "clasificacion":      f["clasificacion"],
                "objetos":            ", ".join(f.get("objetos", [])),
                "alertas":            f["alertas"],
                "nivel_distraccion":  f["nivel_distraccion"],
            })

        df   = pd.DataFrame(rows)
        ruta = self.reportes_dir / f"comportamiento_sesion{sesion_id}_{self._timestamp()}.csv"
        df.to_csv(str(ruta), index=False, encoding="utf-8")
        log.info(f"Reporte comportamiento: {ruta}")
        return str(ruta)

    # ------------------------------------------------------------------
    def reporte_pdf_sesion(self, sesion_id: int) -> str:
        """Genera PDF completo de la sesión con ReportLab."""
        try:
            from reportlab.lib.pagesizes import letter
            from reportlab.lib import colors
            from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
            from reportlab.lib.units import cm
            from reportlab.platypus import (
                SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable
            )
        except ImportError:
            log.error("reportlab no instalado.")
            return ""

        ruta = self.reportes_dir / f"reporte_sesion{sesion_id}_{self._timestamp()}.pdf"
        doc  = SimpleDocTemplate(str(ruta), pagesize=letter,
                                  leftMargin=2*cm, rightMargin=2*cm,
                                  topMargin=2*cm, bottomMargin=2*cm)

        styles = getSampleStyleSheet()
        story  = []

        # ---- Encabezado ----
        titulo_style = ParagraphStyle("titulo",
            parent=styles["Heading1"], fontSize=18, textColor=colors.HexColor("#1a237e"))
        sub_style = ParagraphStyle("sub",
            parent=styles["Normal"], fontSize=10, textColor=colors.grey)

        sesion = self.gestor_bd.sesion_activa() or {"materia": "N/A", "fecha": "N/A"}
        story.append(Paragraph("Smart Attendance Plus", titulo_style))
        story.append(Paragraph(f"Reporte de Sesión #{sesion_id}", styles["Heading2"]))
        story.append(Paragraph(
            f"Generado: {datetime.now().strftime('%d/%m/%Y %H:%M')} | Materia: {sesion.get('materia', 'N/A')}",
            sub_style))
        story.append(HRFlowable(width="100%", thickness=1,
                                 color=colors.HexColor("#3949ab")))
        story.append(Spacer(1, 0.5*cm))

        # ---- Resumen ----
        resumen = self.estadisticas.resumen_sesion(sesion_id)
        story.append(Paragraph("Resumen Ejecutivo", styles["Heading3"]))

        datos_res = [
            ["Métrica", "Valor"],
            ["Estudiantes presentes",    str(resumen["asistentes"])],
            ["Total detecciones",        str(resumen["detecciones_total"])],
            ["Alertas generadas",        str(resumen["alertas_total"])],
            ["Alertas críticas",         str(resumen["alertas_criticas"])],
            ["Tasa distracción clase",   f"{resumen['tasa_distraccion']}%"],
            ["Nivel distracción promedio", str(resumen["nivel_distraccion_promedio"])],
        ]
        t = Table(datos_res, colWidths=[10*cm, 6*cm])
        t.setStyle(TableStyle([
            ("BACKGROUND",  (0, 0), (-1, 0), colors.HexColor("#3949ab")),
            ("TEXTCOLOR",   (0, 0), (-1, 0), colors.white),
            ("FONTNAME",    (0, 0), (-1, 0), "Helvetica-Bold"),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#e8eaf6")]),
            ("BOX",         (0, 0), (-1, -1), 0.5, colors.grey),
            ("INNERGRID",   (0, 0), (-1, -1), 0.25, colors.grey),
            ("ALIGN",       (1, 0), (1, -1), "CENTER"),
        ]))
        story.append(t)
        story.append(Spacer(1, 0.5*cm))

        # ---- Asistencia ----
        story.append(Paragraph("Lista de Asistencia", styles["Heading3"]))
        asistentes = self.gestor_bd.asistencia_sesion(sesion_id)
        if asistentes:
            filas_a = [["Estudiante", "Confianza", "Hora"]]
            for a in asistentes:
                filas_a.append([a["nombre"],
                                 f"{a['confianza']:.1f}%",
                                 a.get("hora", "")])
            ta = Table(filas_a, colWidths=[8*cm, 4*cm, 4*cm])
            ta.setStyle(TableStyle([
                ("BACKGROUND",  (0, 0), (-1, 0), colors.HexColor("#1565c0")),
                ("TEXTCOLOR",   (0, 0), (-1, 0), colors.white),
                ("FONTNAME",    (0, 0), (-1, 0), "Helvetica-Bold"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#e3f2fd")]),
                ("INNERGRID",   (0, 0), (-1, -1), 0.25, colors.grey),
                ("BOX",         (0, 0), (-1, -1), 0.5, colors.grey),
            ]))
            story.append(ta)
        else:
            story.append(Paragraph("Sin registros de asistencia.", styles["Normal"]))

        story.append(Spacer(1, 0.5*cm))

        # ---- Comportamiento ----
        story.append(Paragraph("Análisis de Comportamiento", styles["Heading3"]))
        comportamientos = self.gestor_bd.comportamiento_sesion(sesion_id)
        if comportamientos:
            filas_c = [["Estudiante", "Clasificación", "Objetos", "Alertas", "Nivel dist."]]
            for c in comportamientos:
                filas_c.append([
                    c["estudiante"],
                    c["clasificacion"],
                    ", ".join(c.get("objetos", [])) or "—",
                    str(c["alertas"]),
                    str(c["nivel_distraccion"]),
                ])
            tc = Table(filas_c, colWidths=[5*cm, 3.5*cm, 4*cm, 2*cm, 2.5*cm])
            tc.setStyle(TableStyle([
                ("BACKGROUND",  (0, 0), (-1, 0), colors.HexColor("#2e7d32")),
                ("TEXTCOLOR",   (0, 0), (-1, 0), colors.white),
                ("FONTNAME",    (0, 0), (-1, 0), "Helvetica-Bold"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#e8f5e9")]),
                ("INNERGRID",   (0, 0), (-1, -1), 0.25, colors.grey),
                ("BOX",         (0, 0), (-1, -1), 0.5, colors.grey),
            ]))
            story.append(tc)
        else:
            story.append(Paragraph("Sin datos de comportamiento.", styles["Normal"]))

        story.append(Spacer(1, 0.5*cm))

        # ---- Objetos más comunes ----
        story.append(Paragraph("Objetos Más Detectados", styles["Heading3"]))
        objetos = resumen.get("objetos_mas_comunes", [])
        if objetos:
            filas_o = [["Objeto", "Detecciones"]]
            filas_o += [[o["clase"], str(o["conteo"])] for o in objetos]
            to = Table(filas_o, colWidths=[8*cm, 8*cm])
            to.setStyle(TableStyle([
                ("BACKGROUND",  (0, 0), (-1, 0), colors.HexColor("#e65100")),
                ("TEXTCOLOR",   (0, 0), (-1, 0), colors.white),
                ("FONTNAME",    (0, 0), (-1, 0), "Helvetica-Bold"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#fff3e0")]),
                ("INNERGRID",   (0, 0), (-1, -1), 0.25, colors.grey),
                ("BOX",         (0, 0), (-1, -1), 0.5, colors.grey),
                ("ALIGN",       (1, 0), (1, -1), "CENTER"),
            ]))
            story.append(to)

        story.append(Spacer(1, cm))
        story.append(Paragraph(
            f"Generado automáticamente por Smart Attendance Plus — {datetime.now().year}",
            sub_style))

        doc.build(story)
        log.info(f"PDF generado: {ruta}")
        return str(ruta)

    # ------------------------------------------------------------------
    def reporte_ejecutivo_txt(self, sesion_id: int) -> str:
        """Resumen en texto plano."""
        resumen = self.estadisticas.resumen_sesion(sesion_id)
        comp    = self.estadisticas.patrones_por_estudiante(sesion_id)

        lineas = [
            "=" * 60,
            "SMART ATTENDANCE PLUS — REPORTE EJECUTIVO",
            f"Sesión #{sesion_id} | {datetime.now().strftime('%d/%m/%Y %H:%M')}",
            "=" * 60,
            f"  Asistentes         : {resumen['asistentes']}",
            f"  Detecciones total  : {resumen['detecciones_total']}",
            f"  Alertas            : {resumen['alertas_total']} ({resumen['alertas_criticas']} críticas)",
            f"  Tasa distracción   : {resumen['tasa_distraccion']}%",
            f"  Nivel dist. prom.  : {resumen['nivel_distraccion_promedio']}",
            "",
            "Comportamiento por estudiante:",
        ]
        for c in comp:
            lineas.append(
                f"  {c['estudiante']:<20} {c['clasificacion']:<14} "
                f"dist:{c['nivel_distraccion']} alertas:{c['alertas']}")

        if resumen.get("con_celular"):
            lineas += ["", "Estudiantes con celular detectado:"]
            for n in resumen["con_celular"]:
                lineas.append(f"  - {n}")

        ruta = self.reportes_dir / f"ejecutivo_sesion{sesion_id}_{self._timestamp()}.txt"
        ruta.write_text("\n".join(lineas), encoding="utf-8")
        return str(ruta)
