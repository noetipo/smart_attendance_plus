/* ═══════════════════════════════════════════════════
   Smart Attendance Plus — Dashboard JS
═══════════════════════════════════════════════════ */

"use strict";

// ── Estado global ──────────────────────────────────
const state = {
  sesionId:    null,
  alertasIds:  new Set(),
  histTimeline: {},   // nombre → [score, ...]
  WS_alerta:   null,
  WS_dist:     null,
};

const TIMELINE_MAX = 60;   // últimos N puntos en la línea de tiempo

// Paleta de colores por nivel de distracción
const NIVEL_COLOR = {
  muy_concentrado:       "#22c55e",
  concentrado:           "#84cc16",
  ligeramente_distraido: "#eab308",
  distraido:             "#f97316",
  muy_distraido:         "#ef4444",
  desconocido:           "#64748b",
};

const NIVEL_LABEL = {
  muy_concentrado:       "Muy concentrado",
  concentrado:           "Concentrado",
  ligeramente_distraido: "Ligeramente distraído",
  distraido:             "Distraído",
  muy_distraido:         "Muy distraído",
  desconocido:           "Desconocido",
};

const POSICION_LABEL = {
  sin_celular:    "Sin celular",
  visible:        "Visible",
  en_mano_pasivo: "En mano",
  en_mano_usando: "En uso 🚨",
};

// ══════════════════════════════════════════════════════════════
// Utilidades
// ══════════════════════════════════════════════════════════════
function fmt_seg(s) {
  if (!s) return "0s";
  const m = Math.floor(s / 60), r = s % 60;
  return m ? `${m}m ${r}s` : `${r}s`;
}

function score_to_color(score) {
  if (score < 20) return "#22c55e";
  if (score < 40) return "#84cc16";
  if (score < 60) return "#eab308";
  if (score < 80) return "#f97316";
  return "#ef4444";
}

function toast(msg, dur = 3000) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.classList.add("show");
  setTimeout(() => el.classList.remove("show"), dur);
}

async function api(path, opts = {}) {
  const r = await fetch(path, opts);
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

// ══════════════════════════════════════════════════════════════
// Tabs
// ══════════════════════════════════════════════════════════════
function mostrarTab(nombre, btn) {
  document.querySelectorAll(".tab-content").forEach(t => t.classList.remove("active"));
  document.querySelectorAll(".tab-btn").forEach(b => b.classList.remove("active"));
  document.getElementById(`tab-${nombre}`).classList.add("active");
  if (btn) btn.classList.add("active");

  if (nombre === "reportes") cargarEstadisticasDistraccion();
}

// ══════════════════════════════════════════════════════════════
// Sesión
// ══════════════════════════════════════════════════════════════
async function iniciarSesion() {
  const materia = document.getElementById("input-materia").value.trim() || "Clase General";
  try {
    const r = await api("/api/sesion/iniciar", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ materia }),
    });
    state.sesionId = r.sesion_id;
    toast(`✅ Sesión iniciada: ${materia}`);
    actualizarBadgeSesion({ id: r.sesion_id, materia });
  } catch (e) { toast("❌ Error al iniciar sesión"); }
}

async function cerrarSesion() {
  try {
    await api("/api/sesion/cerrar", { method: "POST" });
    state.sesionId = null;
    toast("■ Sesión cerrada");
    document.getElementById("badge-sesion").textContent = "Sin sesión";
  } catch (e) { toast("❌ Error al cerrar sesión"); }
}

async function recargarEncodings() {
  try {
    const r = await api("/api/recargar-encodings", { method: "POST" });
    toast(`↻ Encodings: ${r.personas.join(", ") || "ninguno"}`);
  } catch (e) { toast("❌ Error recargando encodings"); }
}

function actualizarBadgeSesion(sesion) {
  const el = document.getElementById("badge-sesion");
  if (sesion) {
    el.textContent  = `#${sesion.id} — ${sesion.materia || ""}`;
    el.className    = "badge badge-active";
    state.sesionId  = sesion.id;
  } else {
    el.textContent = "Sin sesión";
    el.className   = "badge";
  }
}

// ══════════════════════════════════════════════════════════════
// Polling — Estado general (cada 1.5 s)
// ══════════════════════════════════════════════════════════════
async function actualizarEstado() {
  try {
    const d = await api("/api/estado");
    document.getElementById("badge-fps").textContent  = `${d.fps} FPS`;
    document.getElementById("badge-yolo").textContent = d.yolo_activo ? "YOLO ✓" : "YOLO ✗";
    document.getElementById("badge-fr").textContent   = d.fr_activo ? "FR ✓" : "FR sin encodings";

    const nalerts = d.alertas_activas ?? 0;
    const badgeA  = document.getElementById("badge-alertas");
    badgeA.textContent = `${nalerts} alerta${nalerts !== 1 ? "s" : ""}`;
    badgeA.className   = nalerts > 0 ? "badge badge-alert" : "badge";

    if (d.sesion) actualizarBadgeSesion(d.sesion);

    // Asistencia
    actualizarAsistencia();
    // Alertas activas
    actualizarAlertas();
  } catch (_) { /* sin conexión */ }
}

// ══════════════════════════════════════════════════════════════
// Asistencia
// ══════════════════════════════════════════════════════════════
async function actualizarAsistencia() {
  try {
    const lista = await api("/api/asistencia");
    const cont  = document.getElementById("lista-asistencia");
    if (!lista.length) {
      cont.innerHTML = '<div class="empty-msg">Sin registros</div>';
      return;
    }
    cont.innerHTML = lista.map(a => `
      <div class="asistencia-item">
        <div class="est-avatar">${a.nombre.charAt(0).toUpperCase()}</div>
        <div class="est-nombre">${a.nombre}</div>
        <div class="est-conf">${a.confianza.toFixed(1)}%</div>
        <div class="est-hora">${a.hora}</div>
      </div>`).join("");
  } catch (_) {}
}

// ══════════════════════════════════════════════════════════════
// Alertas
// ══════════════════════════════════════════════════════════════
async function actualizarAlertas() {
  try {
    const lista = await api("/api/alertas-activas");
    renderAlertas(lista, "lista-alertas");
  } catch (_) {}
}

function renderAlertas(lista, containerId) {
  const cont = document.getElementById(containerId);
  if (!lista.length) {
    cont.innerHTML = '<div class="empty-msg">Sin alertas</div>';
    return;
  }
  cont.innerHTML = lista.slice(-20).reverse().map(a => `
    <div class="alerta-item ${a.severidad || ''}">
      <div class="alerta-emoji">${emojiAlerta(a.tipo)}</div>
      <div class="alerta-body">
        <div class="alerta-tipo">${a.tipo.replace(/_/g," ")}</div>
        <div class="alerta-desc">${a.descripcion || a.estudiante || ""}</div>
        <div class="alerta-hora">${a.hora || ""}</div>
      </div>
      ${a.id ? `<button class="alerta-resolver" onclick="resolverAlerta(${a.id})">✓</button>` : ""}
    </div>`).join("");
}

function emojiAlerta(tipo) {
  const map = {
    CELULAR_EN_USO:           "📱",
    CELULAR_DETECTADO:        "📱",
    DISTRACCION_ALTA:         "🚨",
    DISTRACCION_MEDIA:        "⚠️",
    TIEMPO_CELULAR_EXCESIVO:  "⏱️",
    DISTRACCION_FRECUENTE:    "🔄",
    POSTURA_PROLONGADA:       "🪑",
    SIN_MATERIALES:           "📚",
    COMPORTAMIENTO_ANOMALO:   "⚠️",
  };
  return map[tipo] || "⚠️";
}

async function resolverAlerta(id) {
  try {
    await api("/api/resolver-alerta", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ alerta_id: id }),
    });
    actualizarAlertas();
  } catch (_) {}
}

// ══════════════════════════════════════════════════════════════
// WebSocket — Alertas
// ══════════════════════════════════════════════════════════════
function conectarWSAlertas() {
  const ws = new WebSocket(`ws://${location.host}/ws/alertas`);
  ws.onmessage = ev => {
    const msg = JSON.parse(ev.data);
    if (msg.tipo === "alerta") {
      toast(`🚨 ${msg.datos.tipo.replace(/_/g," ")}: ${msg.datos.descripcion}`);
      actualizarAlertas();
    }
  };
  ws.onclose = () => setTimeout(conectarWSAlertas, 3000);
  state.WS_alerta = ws;
}

// ══════════════════════════════════════════════════════════════
// WebSocket — Distracción
// ══════════════════════════════════════════════════════════════
function conectarWSDistraccion() {
  const ws = new WebSocket(`ws://${location.host}/ws/distraccion`);
  ws.onmessage = ev => {
    const datos = JSON.parse(ev.data);
    renderDistraccionEnVivo(datos);
  };
  ws.onclose = () => setTimeout(conectarWSDistraccion, 3000);
  state.WS_dist = ws;
}

function renderDistraccionEnVivo(datos) {
  const cont = document.getElementById("contenedor-estudiantes");

  if (!datos.length) {
    cont.innerHTML = '<div class="empty-msg">Sin personas detectadas</div>';
    actualizarResumen([]);
    return;
  }

  // Actualizar historial para la timeline
  datos.forEach(est => {
    if (!state.histTimeline[est.nombre]) state.histTimeline[est.nombre] = [];
    state.histTimeline[est.nombre].push(est.score_distraccion);
    if (state.histTimeline[est.nombre].length > TIMELINE_MAX)
      state.histTimeline[est.nombre].shift();
  });

  // Renderizar cards
  datos.forEach(est => {
    let card = document.getElementById(`dist-card-${_esc(est.nombre)}`);
    if (!card) {
      card = document.createElement("div");
      card.id = `dist-card-${_esc(est.nombre)}`;
      card.className = "estudiante-dist-card";
      cont.appendChild(card);
    }

    const color  = score_to_color(est.score_distraccion);
    const nivel  = est.nivel || "desconocido";
    const label  = NIVEL_LABEL[nivel] || nivel;
    const pCel   = POSICION_LABEL[est.posicion_celular] || est.posicion_celular;

    card.className = `estudiante-dist-card nivel-${nivel}`;
    card.innerHTML = `
      <div class="card-est-header">
        <div class="card-est-nombre">👤 ${est.nombre}</div>
        <div>
          <div class="card-est-score" style="color:${color}">${est.score_distraccion}</div>
          <div class="card-est-nivel">${label}</div>
        </div>
      </div>
      <div class="barra-wrap">
        <div class="barra-fill" style="width:${est.score_distraccion}%;background:${color}"></div>
      </div>
      <div class="card-est-detalles">
        <div class="detalle-chip">
          <span class="dc-label">📱 Celular</span>
          <span class="dc-val">${pCel}</span>
        </div>
        <div class="detalle-chip">
          <span class="dc-label">⏱️ Tiempo</span>
          <span class="dc-val">${fmt_seg(est.tiempo_celular)}</span>
        </div>
        <div class="detalle-chip">
          <span class="dc-label">🔄 Eventos</span>
          <span class="dc-val">${est.frecuencia_eventos}</span>
        </div>
      </div>`;
  });

  // Limpiar cards de estudiantes que ya no están visibles
  const nombres = new Set(datos.map(e => _esc(e.nombre)));
  cont.querySelectorAll(".estudiante-dist-card").forEach(c => {
    const id = c.id.replace("dist-card-", "");
    if (!nombres.has(id)) c.remove();
  });

  actualizarResumen(datos);
  dibujarTimeline();
  actualizarAlertasDist();
}

function _esc(s) { return s.replace(/[^a-zA-Z0-9_-]/g, "_"); }

function actualizarResumen(datos) {
  const scores    = datos.map(e => e.score_distraccion);
  const promedio  = scores.length
    ? Math.round(scores.reduce((a, b) => a + b, 0) / scores.length)
    : "--";
  const distraidos = datos.filter(e => e.score_distraccion >= 60).length;
  const conCelular = datos.filter(e =>
    ["en_mano_usando","en_mano_pasivo"].includes(e.posicion_celular)).length;

  document.getElementById("res-score-clase").textContent  = promedio;
  document.getElementById("res-distraidos").textContent   = distraidos;
  document.getElementById("res-con-celular").textContent  = conCelular;
}

async function actualizarAlertasDist() {
  try {
    const lista = await api("/api/alertas-activas");
    const distAlertas = lista.filter(a => [
      "DISTRACCION_ALTA","DISTRACCION_MEDIA",
      "TIEMPO_CELULAR_EXCESIVO","DISTRACCION_FRECUENTE","POSTURA_PROLONGADA"
    ].includes(a.tipo));
    renderAlertas(distAlertas, "lista-alertas-dist");
    document.getElementById("res-alertas-dist").textContent = distAlertas.length;
  } catch (_) {}
}

// ══════════════════════════════════════════════════════════════
// Timeline canvas
// ══════════════════════════════════════════════════════════════
const PALETA_LINEAS = ["#4f6ef7","#22c55e","#eab308","#ef4444","#a855f7","#06b6d4"];

function dibujarTimeline() {
  const canvas = document.getElementById("canvas-timeline");
  const ctx    = canvas.getContext("2d");
  const W = canvas.offsetWidth  || 400;
  const H = canvas.offsetHeight || 160;
  canvas.width  = W;
  canvas.height = H;

  ctx.clearRect(0, 0, W, H);

  // Cuadrícula
  ctx.strokeStyle = "#1e2235";
  ctx.lineWidth   = 1;
  for (let y = 0; y <= 100; y += 25) {
    const ry = H - (y / 100) * H;
    ctx.beginPath();
    ctx.moveTo(0, ry);
    ctx.lineTo(W, ry);
    ctx.stroke();
    ctx.fillStyle = "#475569";
    ctx.font       = "10px sans-serif";
    ctx.fillText(y, 2, ry - 2);
  }

  // Líneas por estudiante
  const nombres = Object.keys(state.histTimeline);
  const legend  = document.getElementById("timeline-legend");
  legend.innerHTML = "";

  nombres.forEach((nombre, i) => {
    const datos  = state.histTimeline[nombre];
    const color  = PALETA_LINEAS[i % PALETA_LINEAS.length];
    const step   = W / (TIMELINE_MAX - 1);

    ctx.beginPath();
    ctx.strokeStyle = color;
    ctx.lineWidth   = 2;

    datos.forEach((score, j) => {
      const x = j * step;
      const y = H - (score / 100) * H;
      j === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y);
    });
    ctx.stroke();

    // Leyenda
    const item = document.createElement("span");
    item.innerHTML = `<span class="legend-dot" style="background:${color}"></span>${nombre}`;
    legend.appendChild(item);
  });
}

// ══════════════════════════════════════════════════════════════
// Reportes
// ══════════════════════════════════════════════════════════════
async function generarReporte(tipo) {
  const el = document.getElementById("reporte-resultado");
  el.style.display = "none";
  try {
    const r = await api("/api/reporte", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ tipo }),
    });
    if (r.ok) {
      el.textContent   = `✅ Generado: ${r.ruta}`;
      el.style.display = "block";
      toast("✅ Reporte generado");
    } else {
      toast("❌ Error: " + (r.msg || "desconocido"));
    }
  } catch (e) { toast("❌ " + e.message); }
}

async function cargarEstadisticasDistraccion() {
  const cont = document.getElementById("tabla-estadisticas");
  try {
    const d = await api("/api/distraccion/estadisticas");
    if (!d.estudiantes.length) {
      cont.innerHTML = '<div class="empty-msg">Sin datos en esta sesión</div>';
      return;
    }
    cont.innerHTML = `
      <table class="stats-table">
        <thead>
          <tr>
            <th>Estudiante</th>
            <th>Score prom.</th>
            <th>Score máx.</th>
            <th>Tiempo celular</th>
            <th>Frecuencia</th>
          </tr>
        </thead>
        <tbody>
          ${d.estudiantes.map(e => `
            <tr>
              <td><strong>${e.nombre}</strong></td>
              <td style="color:${score_to_color(e.score_promedio)}">${e.score_promedio}</td>
              <td style="color:${score_to_color(e.score_maximo)}">${e.score_maximo}</td>
              <td>${fmt_seg(e.tiempo_celular)}</td>
              <td>${e.frecuencia} eventos</td>
            </tr>`).join("")}
        </tbody>
      </table>
      <div style="margin-top:10px;padding:8px;background:var(--surface2);border-radius:6px;font-size:12px;color:var(--muted)">
        Score promedio clase: <strong style="color:${score_to_color(d.score_promedio_clase)}">${d.score_promedio_clase}</strong>/100
      </div>`;
  } catch (e) {
    cont.innerHTML = '<div class="empty-msg">Error cargando estadísticas</div>';
  }
}

// ══════════════════════════════════════════════════════════════
// Bootstrap
// ══════════════════════════════════════════════════════════════
document.addEventListener("DOMContentLoaded", () => {
  // Polling estado general
  actualizarEstado();
  setInterval(actualizarEstado, 1500);

  // WebSockets
  conectarWSAlertas();
  conectarWSDistraccion();
});
