// Pantallas de SIVIA. Todo el texto entra con textContent; los permisos los decide el servidor.
import { cerrarTutorial, iniciarGuia, tutorialSiEsNuevo } from "/guia.js";
import { animarPortada } from "/portada.js";
import { celular, TRAMOS, ROLES_MUESTRA } from "/muestras.js";
import { montarOrbita } from "/orbita.js";
import { montarMedidor, REFERENCIAS } from "/medidor.js";

const $ = s => document.querySelector(s);
const vista = $("#vista"), dialogo = $("#dialogo");
let yo = null, ESTADOS = [], DANOS = {}, AVISO = {}, ESPECIALIDADES = [], camara = null, inicioCat = "edif";
let borrador = null;   // foto tomada sin cuenta: se conserva mientras la persona se registra

function h(etiqueta, props = {}, ...hijos) {
  const e = document.createElement(etiqueta);
  for (const [k, v] of Object.entries(props)) {
    if (k.startsWith("on") || k === "value" || k === "checked" || k === "disabled" || k === "htmlFor") e[k] = v;
    else if (v !== false && v != null) e.setAttribute(k, v);
  }
  e.append(...hijos.flat(Infinity).filter(x => x != null && x !== false));
  return e;
}
// replaceChildren escribe "null" o "false" como texto: se filtran aquí
function pon(donde, ...hijos) {
  donde.replaceChildren(...hijos.flat(Infinity).filter(x => x != null && x !== false));
}
const boton = (texto, onclick, clase) => h("button", { type: "button", onclick, class: clase }, texto);
const campo = (texto, control) => h("label", {}, texto, control);
const entrada = (nombre, props = {}) => h("input", { name: nombre, ...props });
const lista = (nombre, pares, props = {}) => h("select", { name: nombre, ...props }, pares.map(([v, t]) => h("option", { value: v }, t)));
// Opciones que se tocan en vez de una lista desplegable. Se usa igual que un <select>: .value y evento change.
function opciones(nombre, pares, etiqueta) {
  const caja = h("div", { class: "opciones", role: "radiogroup", "aria-label": etiqueta });
  const llenar = (nuevos, valor = "") => caja.replaceChildren(...nuevos.map(([v, t]) => h("label", { class: "opcion" }, entrada(nombre, { type: "radio", value: v, checked: v === valor }), h("span", {}, t))));
  Object.defineProperty(caja, "value", {
    get: () => caja.querySelector("input:checked")?.value || "",
    set: v => caja.querySelectorAll("input").forEach(i => { i.checked = i.value === v; }),
  });
  llenar(pares);
  return Object.assign(caja, { llenar });
}
const casillas = (nombre, valores, puestas = []) => h("div", { class: "opciones" }, valores.map(v => h("label", { class: "opcion" }, entrada(nombre, { type: "checkbox", value: v, checked: puestas.includes(v) }), h("span", {}, v))));
const marcadas = (f, nombre) => [...f.querySelectorAll(`[name=${nombre}]:checked`)].map(i => i.value);
const grupo = (texto, control) => h("div", { class: "grupo" }, h("b", {}, texto), control);
const nivel = u => h("span", { class: `nivel ${u}` }, { urgente: "Urgente", pronto: "Pronto", espera: "Puede esperar" }[u]);
const pesos = n => Number(n).toLocaleString("es-MX", { style: "currency", currency: "MXN", maximumFractionDigits: 0 });
const empresa = () => yo && (yo.rol === "supervisor" || yo.rol === "dueno");
const primera = () => ({ particular: "mias", cuadrilla: "tareas", supervisor: "solicitudes", dueno: "resumen", admin: "aprobar" })[yo.rol];

let reloj;
function avisar(t) {
  const a = $("#aviso");
  a.textContent = t;
  a.style.display = "block";
  clearTimeout(reloj);
  reloj = setTimeout(() => { a.style.display = "none"; }, 4000);
}

let vuelta = 0;   // cambia con cada pantalla
async function api(ruta, cuerpo) {
  const mia = vuelta;
  const r = await fetch(ruta, cuerpo === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(cuerpo),
  });
  const x = await r.json().catch(() => ({}));
  // La persona ya se fue a otra pantalla: una lectura que llega tarde no debe pintar encima (la promesa se abandona).
  if (cuerpo === undefined && mia !== vuelta) return new Promise(() => {});
  if (!r.ok) throw new Error(x.error || `El servidor respondió ${r.status}.`);
  return x;
}

// formulario que muestra el error debajo y no se envía dos veces
function formulario(campos, textoBoton, accion) {
  const falta = h("p", { class: "error", role: "alert" });
  const ok = h("button", { class: "principal" }, textoBoton);
  const f = h("form", {}, campos, falta, ok);
  f.onsubmit = async e => {
    e.preventDefault();
    falta.textContent = "";
    ok.disabled = true;
    try { await accion(Object.fromEntries(new FormData(f)), f); }
    catch (err) { falta.textContent = err.message; }
    finally { ok.disabled = false; }
  };
  return f;
}

async function reducir(fuente, maximo = 2048) {
  const img = fuente instanceof Blob ? await createImageBitmap(fuente) : fuente;
  const w = img.videoWidth || img.width, alto = img.videoHeight || img.height, e = Math.min(1, maximo / Math.max(w, alto));
  const c = h("canvas", { width: Math.round(w * e), height: Math.round(alto * e) });
  c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
  return c.toDataURL("image/jpeg", 0.88);
}
const sinPrefijo = url => url.split(",")[1];

// ---------- avisos ----------
async function refrescarCampana() {
  const c = $("#campana");
  c.hidden = !(yo?.correo_ok && yo.rol !== "admin");
  if (c.hidden) return;
  try {
    const { nuevos } = await api("/api/avisos");
    c.replaceChildren("Avisos", ...(nuevos ? [h("b", { class: "cuenta" }, String(nuevos))] : []));
    c.setAttribute("aria-label", nuevos ? `Avisos: ${nuevos} sin ver` : "Avisos");
  } catch { /* la pantalla ya muestra sus propios errores */ }
}
// Abre el registro de un aviso; al cerrarlo se refresca la pantalla de atrás.
async function abrirRegistro(id) {
  const d = (await api("/api/danos")).find(x => x.id === id);
  if (!d) return avisar("Ese registro ya no está a tu cargo.");
  detalle(d, async () => {});
  dialogo.addEventListener("close", () => pintar(), { once: true });
}
$("#campana").onclick = async () => {
  try {
    const { lista: avisos, nuevos } = await api("/api/avisos");
    const correo = entrada("avisos_correo", { type: "checkbox", checked: !!yo.avisos_correo });
    correo.onchange = async () => {
      try { yo = await api("/api/preferencias", { avisos_correo: correo.checked }); avisar(correo.checked ? "Te avisaremos también por correo." : "Ya no te enviaremos correos de avance."); }
      catch (e) { correo.checked = !correo.checked; avisar(e.message); }
    };
    pon(dialogo, h("h2", {}, "Avisos"),
      avisos.length ? h("div", { class: "lista" }, avisos.map(a => h("div", { class: `item${a.visto ? "" : " nuevo"}` }, h("span", { class: "texto" }, h("b", {}, a.texto), h("br"), h("span", { class: "gris" }, `${a.folio} · ${a.fecha.replace("T", " ")}`)), boton("Abrir", () => abrirRegistro(a.dano_id).catch(e => avisar(e.message)))))) : h("p", { class: "gris" }, "Aquí verás cuando algo cambie en tus registros."),
      yo.rol === "supervisor" ? null : h("label", { class: "aparte" }, correo, "Avisarme también por correo"), boton("Cerrar", () => dialogo.close()));
    dialogo.showModal();
    if (nuevos) { await api("/api/avisos", { hasta: avisos[0].id }); refrescarCampana(); }
  } catch (e) { avisar(e.message); }
};

// Una sola pregunta, cuando ya terminó un trabajo. «Ahora no» la esconde una semana en este navegador.
async function encuesta(sitio) {
  if (Date.now() < Number(localStorage.getItem("encuesta") || 0) || !(await api("/api/opinion")).pendiente) return;
  const puntos = opciones("puntos", Array.from({ length: 11 }, (_, i) => [String(i), String(i)]), "De 0 a 10");
  const f = formulario([h("h3", {}, "¿Qué tan probable es que recomiendes SIVIA?"), h("p", { class: "gris" }, "0 es nada probable y 10 es seguro que sí."), puntos,
    campo("¿Qué mejorarías? (opcional)", entrada("comentario", { maxlength: "300" }))], "Enviar", async v => {
    if (!puntos.value) throw new Error("Elige un número.");
    await api("/api/opinion", { puntos: Number(puntos.value), comentario: v.comentario });
    sitio.replaceChildren(h("p", { class: "caja nota", role: "status" }, "Gracias, nos ayuda a mejorar."));
  });
  f.append(" ", boton("Ahora no", () => { localStorage.setItem("encuesta", String(Date.now() + 7 * 864e5)); sitio.replaceChildren(); }));
  f.classList.add("caja", "bloque", "encuesta");
  sitio.append(f);
}

function apagarCamara() {
  camara?.getTracks().forEach(t => t.stop());
  camara = null;
}

// ---------- portada y cuentas ----------
// Dibujos de la historia de una grieta (fijos, sin datos del usuario).
const GRIETA = "M96 34 L128 74 L116 104 L158 132 L150 166 L188 196";
const muro = extra => `<svg viewBox="0 0 280 230" role="img" aria-hidden="true"><rect width="280" height="230" fill="#e5e4e2"/>
<path d="M0 58H280M0 116H280M0 174H280M70 0V58M180 58V116M90 116V174M200 174V230" stroke="#cfccc5" fill="none"/>${extra}</svg>`;
const trazo = (color, ancho, clase = "trazo") => `<path class="${clase}" pathLength="1" d="${GRIETA}" fill="none" stroke="${color}" stroke-width="${ancho}" stroke-linejoin="round"/>`;
const ETAPAS_PORTADA = [
  ["La ves", "Tomas la foto en el momento, con tu celular o desde la galería.",
    muro(trazo("#1a1a1a", 4) + '<path d="M62 44V18H92M192 18H222V44M222 188V214H192M92 214H62V188" fill="none" stroke="#c85a32" stroke-width="5"/>')],
  ["La guardas", "Eliges qué es y dónde está. Queda con folio y fecha.",
    muro(trazo("#1a1a1a", 4) + '<g class="sello"><rect x="148" y="24" width="112" height="44" fill="#2c3034"/><text x="204" y="52" text-anchor="middle" fill="#faf9f6" font-size="16">SIVIA-00003</text></g>')],
  ["La mides", "Anotas el ancho cada semana. Si crece, lo verás en el historial.",
    muro(trazo("#1a1a1a", 7) + '<g class="sello"><rect x="70" y="118" width="150" height="26" fill="#c59b27"/><path d="M80 118v12M95 118v8M110 118v12M125 118v8M140 118v12M155 118v8M170 118v12M185 118v8M200 118v12" stroke="#1a1a1a" stroke-width="2"/></g>')],
  ["La arreglan", "Pides cotización a una constructora. Al terminar sube la foto del después.",
    muro(trazo("#1a1a1a", 7, "") + trazo("#c85a32", 16) + '<g class="sello"><circle cx="230" cy="182" r="26" fill="#2f5d4a"/><path d="M218 182l9 9 16-18" fill="none" stroke="#fff" stroke-width="5"/></g>')],
];

function inicio() {
  const ir = (texto, cat, clase) => boton(texto, () => { inicioCat = cat; location.hash = "reportar"; }, clase);
  const enlace = (texto, ruta, clase = "") => h("a", { href: `#${ruta}`, class: `boton ${clase}` }, texto);
  const dibujo = svg => { const d = h("div", { class: "dibujo" }); d.innerHTML = svg; return d; };
  const perfil = (clase, titulo, frase, puntos, accion) => h("article", { class: `perfil ${clase}` },
    h("div", {}, h("h3", {}, titulo), h("p", {}, frase), accion), h("ul", {}, puntos.map(p => h("li", {}, p))));
  const nombres = cat => Object.entries(DANOS).filter(([, d]) => d[1] === cat).map(([n]) => h("span", {}, n));
  const cinta = cat => h("div", { class: "cinta" }, h("div", {}, nombres(cat), nombres(cat)));
  const siv = () => h("span", { class: "siv", "aria-hidden": "true" }, h("i"), h("i"));
  const dice = (texto, n, mio) => h("p", { class: `globo-chat${mio ? " mio" : ""}`, style: `--n:${n}` }, texto);
  const duda = (pregunta, respuesta) => h("details", {}, h("summary", {}, pregunta), h("p", {}, respuesta));

  // Recorrido por las pantallas de cada tipo de cuenta, sin iniciar sesión.
  const muestra = h("div", { class: "muestra" }), pestanas = ROLES_MUESTRA.map(r => boton(r.nombre, () => mostrar(r)));
  function mostrar(r) {
    pestanas.forEach((b, i) => b.setAttribute("aria-pressed", String(ROLES_MUESTRA[i] === r)));
    pon(muestra, h("div", {}, h("h3", {}, r.titulo), h("ul", {}, r.puntos.map(p => h("li", {}, p))), enlace(r.accion, r.ruta, "principal")), celular(r.html, "suelto"));
  }
  mostrar(ROLES_MUESTRA[0]);

  const raiz = h("div", { class: "portada" },
    h("section", { class: "tunel" },
      h("div", { class: "boca", "data-t": "escena" },
        h("h1", {}, "Ve el daño antes de que crezca"),
        h("div", { class: "hondo", "aria-hidden": "true" }, h("canvas", { class: "arcos" }), celular(TRAMOS[0][2])),
        h("div", { class: "pie" },
          h("p", { class: "dicho" }, h("b", {}, TRAMOS[0][0]), h("span", {}, TRAMOS[0][1])),
          h("p", { class: "fila", "data-t": "empezar" }, ir("Reportar en casa o edificio", "edif", "principal"), ir("Reportar en la calle", "vial")),
          h("p", {}, h("a", { href: "#constructora" }, "¿Eres constructora? Regístrala aquí"))))),
    h("section", { class: "por-dentro" }, h("h2", {}, "Así se ve por dentro"),
      h("p", { class: "gris" }, "Elige quién eres. Son pantallas de ejemplo, con datos inventados."),
      h("div", { class: "pestanas", role: "group", "aria-label": "Tipo de cuenta" }, pestanas), muestra),
    h("section", { class: "charla-siv" }, siv(),
      dice("Hola, soy Siv. ¿Viste algo raro en tu casa o en tu calle?", 0),
      dice("Sí, una grieta en la sala.", 1, true),
      dice("Tómale una foto. La guardo con folio y fecha para ver si crece.", 2),
      dice("¿Me dices si es peligrosa?", 3, true),
      dice("Eso solo lo sabe un ingeniero. Te ayudo a pedirle la revisión; si hay peligro, sal y llama al 911.", 4)),
    h("section", { class: "recorrido" }, h("div", { class: "marco-recorrido" },
      h("h2", {}, "La historia de una grieta"),
      h("div", { class: "ventana", tabindex: "0", "aria-label": "Cuatro etapas de un daño" },
        h("ol", { class: "pista" }, ETAPAS_PORTADA.map(([t, d, svg]) => h("li", {}, dibujo(svg), h("h3", {}, t), h("p", {}, d))))),
      h("div", { class: "regla" }, h("i", { class: "hecho" })))),
    h("section", { class: "perfiles" },
      h("h2", {}, "Para quién es"),
      perfil("casa", "Para tu casa", "Cada daño con su foto, y tú decides a quién llamar.",
        ["Mide si una grieta crece, con una moneda como regla", "Pide cotización sin dar tu teléfono hasta que acepten", "Imprime la hoja o guárdala en PDF"], ir("Revisar mi casa", "edif", "principal")),
      perfil("obra", "Para constructoras", "Las solicitudes de tu zona, ordenadas por urgencia.",
        ["Cotiza desde el mismo registro", "Lleva tus obras y la foto del después", "Da acceso a tus supervisores"], enlace("Ver qué incluye", "ventas", "principal")),
      perfil("calle", "Para tu calle", "Junta el reporte y llévalo a tu municipio.",
        ["La foto sugiere el tipo de daño y puede equivocarse", "Súmate a un reporte que ya existe", "Imprime la hoja con folio"], ir("Reportar en la calle", "vial", "principal"))),
    h("section", { class: "registrables" }, h("h2", {}, "Qué puedes registrar"), cinta("edif"), cinta("vial")),
    h("section", { class: "dudas" }, h("h2", {}, "Preguntas frecuentes"), h("div", {},
      duda("¿SIVIA me dice si mi casa es segura?", "No. Te ayuda a registrar y dar seguimiento. Solo un ingeniero puede dictaminar una construcción. En una emergencia llama al 911."),
      duda("¿Quién ve mis fotos?", "Tú y la constructora que elijas. Tu teléfono y dirección se muestran solo cuando acepta tu solicitud."),
      duda("¿Cómo sé que la constructora es de fiar?", "Un administrador revisa sus datos antes de que aparezca. Aun así, pide factura y referencias antes de contratar."),
      duda("¿SIVIA arregla la calle?", "No. La calle pública la repara la autoridad: SIVIA te da la hoja con folio para entregarla."))),
    h("section", { class: "banda cierre" }, h("h2", {}, "¿Viste algo raro? Regístralo hoy."), enlace("Crear mi cuenta", "acceso")));
  pon(vista, raiz);
  animarPortada(raiz);
}

async function entrar(datos, ruta) {
  const r = await api(ruta, datos);
  if (r.doble) return doblePaso(datos);
  yo = r;
  seguir();
}

// Después de entrar o confirmar: a terminar lo que dejó a medias, o a su pantalla principal.
function seguir() {
  location.hash = borrador && yo.rol === "particular" ? "reportar" : primera();
  pintar();
}

// El administrador entra en dos pasos: contraseña y un código que le llega por correo.
function doblePaso(datos) {
  pon(vista, h("section", { class: "caja estrecha" }, h("h2", {}, "Revisa tu correo"),
    h("p", { class: "gris" }, `Enviamos un código de 6 números a ${datos.correo}.`),
    formulario([campo("Código", entrada("codigo", { required: "", inputmode: "numeric", autocomplete: "one-time-code", maxlength: "6" }))], "Entrar", d => entrar({ ...datos, codigo: d.codigo }, "/api/entrar"))));
}

function cuentaNueva() {
  const clave = () => campo("Contraseña (mínimo 10 caracteres)", entrada("clave", { type: "password", autocomplete: "new-password", required: "" }));
  return [campo("Tu nombre", entrada("nombre", { required: "", autocomplete: "name" })), campo("Correo", entrada("correo", { type: "email", required: "", autocomplete: "email" })), clave()];
}
const conAviso = d => ({ ...d, acepta_aviso: d.acepta_aviso === "on" });
const casillaAviso = () => h("label", {}, entrada("acepta_aviso", { type: "checkbox", required: "" }), "He leído y acepto el ", h("a", { href: "#privacidad", target: "_blank" }, "aviso de privacidad"), " y las ", h("a", { href: "#condiciones", target: "_blank" }, "condiciones de uso"), ".");

function acceso() {
  pon(vista, borrador ? h("p", { class: "caja nota", role: "status" }, "Tu foto sigue aquí: al entrar o crear tu cuenta continúas donde te quedaste.") : null, h("img", { class: "logo", src: "/logo.png", alt: "SIVIA, Sistema Inteligente de Vigilancia de Infraestructura y Anomalías" }), h("div", { class: "rej" },
    h("section", { class: "caja" }, h("h2", {}, "Entrar"),
      formulario([campo("Correo", entrada("correo", { type: "email", required: "", autocomplete: "username" })), campo("Contraseña", entrada("clave", { type: "password", required: "", autocomplete: "current-password" }))], "Entrar", d => entrar(d, "/api/entrar")), h("p", {}, h("a", { href: "#recuperar" }, "Olvidé mi contraseña"))),
    h("section", { class: "caja" }, h("h2", {}, "Crear cuenta personal"), h("p", { class: "gris" }, "Para guardar tus daños y pedir ayuda."),
      formulario([...cuentaNueva(), casillaAviso()], "Crear cuenta", d => entrar(conAviso(d), "/api/registro")))));
}

function ventas() {
  const punto = (t, x) => h("article", { class: "caja" }, h("h3", {}, t), h("p", {}, x));
  pon(vista, h("section", { class: "banda" }, h("div", {}, h("h2", {}, "Más trabajos y menos papeleo"), "Recibe solicitudes de tu zona con foto y urgencia, cotiza y da seguimiento en un solo lugar."), h("a", { class: "boton", href: "#constructora" }, "Registrar mi constructora")),
    h("div", { class: "rej" },
      punto("Clientes con el problema a la vista", "Cada solicitud llega con foto, municipio y urgencia sugerida. Solo te llega la del cliente que te eligió."),
      punto("Cotiza en minutos", "Conceptos, días y garantía. El cliente la acepta desde su cuenta y se puede guardar en PDF."),
      punto("Tu equipo en orden", "Agenda visitas, asigna cuadrillas y recibe la foto del trabajo terminado."),
      punto("Tu reputación cuenta", "Las calificaciones vienen solo de trabajos atendidos dentro de SIVIA."),
      punto("Obras y planos", "Lleva los daños de cada obra y márcalos sobre el plano."),
      punto("Tus cifras", "Lo cotizado, lo contratado y lo urgente. Exporta a Excel cuando quieras.")),
    h("section", { class: "caja estrecha" }, h("h2", {}, "Pide una demostración"), h("p", { class: "gris" }, "Déjanos tus datos y te buscamos."),
      formulario([campo("Tu nombre", entrada("nombre", { required: "", autocomplete: "name" })), campo("Empresa", entrada("empresa", { required: "", autocomplete: "organization" })),
        campo("Teléfono", entrada("telefono", { type: "tel", required: "" })), campo("Correo", entrada("correo", { type: "email", required: "", autocomplete: "email" })),
        campo("¿Qué tipo de obra haces? (opcional)", entrada("mensaje", { maxlength: "500" })), casillaAviso()], "Pedir demostración", async (v, f) => {
        await api("/api/demo", conAviso(v));
        f.replaceChildren(h("p", { role: "status" }, "Listo. Te vamos a contactar."));
      })));
}

function constructora() {
  const titulos = ["1 · Tu empresa", "2 · Dónde y qué", "3 · Tu cuenta"].map(t => h("b", {}, t));
  const pasos = [
    [campo("Nombre de la empresa", entrada("empresa", { required: "", autocomplete: "organization" })), campo("Teléfono de la empresa", entrada("telefono", { type: "tel", required: "" })),
      campo("RFC (puedes agregarlo después)", entrada("rfc", { maxlength: "15", autocapitalize: "characters" }))],
    [campo("Estado", lista("estado", ESTADOS.map(e => [e, e]))), campo("Municipios donde trabajas (separados por comas)", entrada("municipios", { required: "", placeholder: "Zapopan, Guadalajara" })),
      grupo("Trabajos que haces", casillas("especialidades", ESPECIALIDADES))],
    [...cuentaNueva(), casillaAviso()]].map(c => h("div", {}, c));
  let va = 0;
  const f = formulario(pasos, "Registrar", d => entrar({ ...conAviso(d), especialidades: marcadas(f, "especialidades") }, "/api/alta-constructora"));
  const ok = f.lastChild, atras = boton("Atrás", () => ir(va - 1)), sigue = boton("Siguiente", () => valido() && ir(va + 1), "principal");
  const valido = () => [...pasos[va].querySelectorAll("input,select")].every(i => i.reportValidity());
  const ir = n => {
    va = n;
    pasos.forEach((p, i) => { p.hidden = i !== n; });
    titulos.forEach((t, i) => t.classList.toggle("on", i === n));
    atras.hidden = !n; sigue.hidden = n === 2; ok.hidden = n !== 2;
  };
  f.append(h("div", { class: "fila entre" }, atras, sigue, ok));
  // Enter en los primeros pasos avanza en vez de enviar a medias
  f.addEventListener("keydown", e => { if (e.key === "Enter" && va < 2 && e.target.matches("input")) { e.preventDefault(); sigue.click(); } });
  ir(0);
  pon(vista, h("section", { class: "caja estrecha" }, h("h2", {}, "Registra tu constructora"),
    h("p", { class: "gris" }, "Son tres pasos. Después subes fotos de tus trabajos y revisamos tus datos antes de mostrarte a los clientes."),
    h("div", { class: "pasos3" }, titulos), f));
}

function confirmar() {
  pon(vista, h("section", { class: "caja estrecha" }, h("h2", {}, "Confirma tu correo"),
    h("p", { class: "gris" }, `Enviamos un código de 6 números a ${yo.correo}. Vence en 30 minutos.`),
    formulario([campo("Código", entrada("codigo", { required: "", inputmode: "numeric", autocomplete: "one-time-code", maxlength: "6" }))], "Confirmar", async d => {
      yo = await api("/api/confirmar", d);
      avisar("Correo confirmado.");
      seguir();
    }),
    h("p", {}, boton("Enviar otro código", async () => {
      try { await api("/api/reenviar", {}); avisar("Código enviado. Revisa tu correo."); } catch (e) { avisar(e.message); }
    }))));
}

function recuperar() {
  const correo = entrada("correo", { type: "email", required: "", autocomplete: "username" });
  pon(vista, h("div", { class: "rej" },
    h("section", { class: "caja" }, h("h2", {}, "1. Pide un código"),
      formulario([campo("Correo de tu cuenta", correo)], "Enviar código", async d => {
        await api("/api/recuperar", d);
        avisar("Si hay una cuenta con ese correo, te llegará un código.");
      })),
    h("section", { class: "caja" }, h("h2", {}, "2. Elige otra contraseña"),
      formulario([campo("Código que te llegó", entrada("codigo", { required: "", inputmode: "numeric", autocomplete: "one-time-code", maxlength: "6" })),
        campo("Contraseña nueva (mínimo 10 caracteres)", entrada("clave", { type: "password", required: "", autocomplete: "new-password" }))], "Cambiar contraseña", async d => {
        await api("/api/restablecer", { ...d, correo: correo.value });
        avisar("Contraseña cambiada. Ya puedes entrar.");
        location.hash = "acceso";
      }))));
}

function privacidad() {
  const falta = "[por completar antes de publicar]";
  const punto = (titulo, ...textos) => [h("h3", {}, titulo), ...textos.map(t => h("p", {}, t))];
  pon(vista, h("article", { class: "caja" }, h("h2", {}, "Aviso de privacidad"),
    punto("Responsable", `${AVISO.responsable || falta}, con domicilio en ${AVISO.domicilio || falta}, es responsable de tus datos personales conforme a la Ley Federal de Protección de Datos Personales en Posesión de los Particulares.`),
    punto("Qué datos tratamos", "Nombre, correo, contraseña (guardada cifrada), teléfono cuando pides una revisión, las fotos y planos que subes, tu respuesta si contestas la encuesta (el administrador la ve sin tu nombre), la ubicación que escribes (estado, municipio y referencia) y las medidas, notas y cotizaciones de cada registro. De las constructoras, también su RFC, teléfono y fotos de sus trabajos.",
      "No pedimos datos sensibles. Al tomar fotos evita que salgan personas, placas o documentos. A las fotos les quitamos los metadatos, incluida la posición GPS."),
    punto("Para qué", "Para crear y proteger tu cuenta, guardar y dar seguimiento a tus registros, y ponerte en contacto con la constructora que tú elijas. Si pides una demostración, usamos tu nombre, empresa, teléfono y correo solo para contactarte. El RFC sirve para comprobar a la empresa y solo lo ven su dueño y el administrador. Contamos cuántas veces al día se abre la cámara, se toma una foto y se guarda un registro, sin saber de quién. Las calificaciones que escribas se muestran sin tu nombre a otros clientes. No usamos tus datos para publicidad de terceros."),
    punto("Con quién se comparten", "La constructora que elijas ve la foto, el municipio y el plano que adjuntes; tu teléfono y dirección, solo cuando acepta tu solicitud. Si alguien más reporta el mismo daño de calle, solo se muestra cuántas personas lo vieron.",
      "Si compartes el enlace de seguimiento, quien lo tenga ve el folio, el tipo de daño, el municipio y el avance; puedes apagarlo cuando quieras. Si alguien de la cuadrilla toca «Cómo llegar», la dirección se abre en Google Maps. El perfil de una constructora aprobada, con sus fotos y calificaciones, es público.",
      "Usamos proveedores de base de datos, almacenamiento y correo que tratan los datos por nuestra cuenta, con servidores fuera de México. No vendemos tus datos."),
    punto("Tus derechos (ARCO)", `Puedes pedir acceso, rectificación, cancelación u oposición, o retirar tu consentimiento, escribiendo a ${AVISO.contacto || falta}. Indica tu nombre, el correo de tu cuenta y lo que pides.`),
    punto("Cuánto tiempo", "Conservamos tus datos mientras tu cuenta exista. Al cancelarla se borran, salvo lo que una ley obligue a guardar."),
    punto("Cookies", "Solo usamos una cookie para mantener tu sesión, y tu navegador recuerda el último estado y municipio que escribiste."),
    punto("Cambios", "Si este aviso cambia, lo publicaremos en esta página.")));
}

function condiciones() {
  const punto = (titulo, ...textos) => [h("h3", {}, titulo), ...textos.map(t => h("p", {}, t))];
  pon(vista, h("article", { class: "caja" }, h("h2", {}, "Condiciones de uso"),
    punto("Qué es SIVIA", "Una herramienta para registrar daños visibles, darles seguimiento y ponerte en contacto con constructoras. No es un dictamen: solo un ingeniero puede evaluar la seguridad de una construcción. En una emergencia llama al 911."),
    punto("Las sugerencias pueden fallar", "En fotos de calle, SIVIA sugiere el tipo de daño y puede equivocarse o no ver nada. La medida de una grieta con foto es aproximada. Tú confirmas lo que se guarda."),
    punto("Tu cuenta", "Da datos verdaderos, cuida tu contraseña y no compartas tu cuenta."),
    punto("Lo que subes", "Sube solo fotos y planos que puedas usar, y evita que salgan personas, placas o documentos. Siguen siendo tuyos; nos permites guardarlos y mostrarlos a quien tú elijas. Podemos borrar contenido denunciado y dar de baja cuentas que lo suban."),
    punto("Constructoras", "Revisamos sus datos antes de mostrarlas, pero eso no garantiza su trabajo. El contrato, el precio, el pago y la garantía son entre tú y la constructora; SIVIA no cobra ni interviene en ese pago. Pide factura y referencias.",
      "Quien se registra como constructora declara que puede representarla y que sus fotos son de trabajos propios."),
    punto("Calificaciones", "Solo califica quien recibió un trabajo atendido dentro de SIVIA. No se aceptan insultos ni datos personales."),
    punto("Calle pública", "La repara la autoridad. SIVIA prepara la hoja con folio, pero no la entrega por ti ni asegura una respuesta."),
    punto("Costo y disponibilidad", "Hoy el uso es gratuito. Si eso cambia para las constructoras, se avisará antes y nadie pagará sin aceptarlo. El servicio puede interrumpirse."),
    punto("Código abierto", "El programa de SIVIA es libre, con licencia AGPL-3.0: puedes ver, usar y modificar su código desde el enlace al pie de la página. Eso no incluye los datos, fotos ni planos de las personas."),
    punto("Dudas", `Escribe a ${AVISO.contacto || "[contacto por completar]"}. Si estas condiciones cambian, se publicarán aquí.`)));
}

// ---------- páginas públicas ----------
const PASOS_VIALES = ["guardado", "entregado", "atendido", "cerrado"];

async function seguirEnlace(clave) {
  const s = await api(`/api/seguimiento/${encodeURIComponent(clave || "x")}`);
  const pasos = s.categoria === "vial" ? PASOS_VIALES : ETAPAS, va = pasos.indexOf(s.paso);
  const fecha = p => p === "guardado" ? s.creado : s.historial.findLast(x => x.paso === p)?.fecha;
  pon(vista, h("section", { class: "caja estrecha" }, h("p", { class: "gris" }, "Seguimiento"), h("p", { class: "folio" }, s.folio),
    h("p", {}, `${s.dano} · ${s.municipio}, ${s.estado}`),
    h("ol", { class: "ruta" }, pasos.map((p, i) => h("li", { class: i <= va ? "hecho" : "" }, h("b", {}, PASOS[p]), i <= va && fecha(p) ? h("span", { class: "gris" }, ` ${fecha(p)}`) : null))),
    h("p", { class: "gris" }, "Este enlace muestra solo el avance. No incluye la foto, la dirección ni datos de nadie."),
    yo ? null : h("p", {}, h("a", { class: "boton principal", href: "#reportar" }, "Reportar un daño"))));
}

const calificacion = e => e.estrellas ? `★ ${e.estrellas} (${e.opiniones})` : "Sin calificaciones todavía";
async function perfilPublico(id) {
  const e = await api(`/api/constructoras/${Number(id) || 0}`);
  pon(vista, h("section", { class: "caja" }, h("div", { class: "fila entre" }, h("h2", {}, e.nombre), h("span", { class: "nivel espera" }, "✓ Datos revisados por SIVIA")),
    h("p", {}, `${calificacion(e)} · ${e.trabajos} trabajo(s) cerrado(s)${e.horas_respuesta != null ? ` · responde en ${espera(e.horas_respuesta)}` : ""}`),
    h("p", { class: "gris" }, `Trabaja en ${e.municipios} (${e.estado})`),
    e.especialidades.length ? h("p", { class: "fila" }, e.especialidades.map(x => h("span", { class: "etiqueta" }, x))) : null),
    h("h3", { class: "aparte" }, "Trabajos anteriores"), e.fotos.length ? h("div", { class: "rej" }, e.fotos.map(f => h("figure", { class: "caja" }, h("img", { src: `/archivos/${f.foto}`, alt: f.titulo }), h("figcaption", {}, f.titulo)))) : h("p", { class: "caja gris" }, "Todavía no sube fotos."),
    h("h3", { class: "aparte" }, "Opiniones de clientes"), e.resenas.length ? e.resenas.map(r => h("p", { class: "caja" }, `«${r}»`)) : h("p", { class: "caja gris" }, "Todavía no hay opiniones."));
}
const espera = horas => horas < 1 ? "menos de 1 hora" : horas < 48 ? `${Math.round(horas)} h` : `${Math.round(horas / 24)} días`;

async function compartirTexto(titulo, texto, url) {
  if (navigator.share) { try { await navigator.share({ title: titulo, text: texto, url }); return; } catch (e) { if (e.name === "AbortError") return; } }
  try { await navigator.clipboard.writeText(url); avisar("Enlace copiado."); } catch { prompt("Copia el enlace:", url); }
}
const enlaceDe = clave => `${location.origin}/#seguir/${clave}`;
async function compartir(d) {
  const r = d.seguimiento ? d : await api(`/api/danos/${d.id}/compartir`, {});
  await compartirTexto(`Seguimiento ${r.folio}`, `Seguimiento de ${r.folio}: ${r.dano}`, enlaceDe(r.seguimiento));
  return r;
}

// ---------- reportar (cámara) ----------
const contados = new Set();
// Conteo anónimo del recorrido, una vez por visita. Si falla no pasa nada.
function contar(paso) {
  if (contados.has(paso) || empresa() || yo?.rol === "admin" || yo?.rol === "cuadrilla") return;
  contados.add(paso);
  api("/api/paso", { paso }).catch(() => {});
}

/** Avisa si la foto quedó demasiado oscura o quemada para verse bien. */
async function revisarLuz(url) {
  const img = new Image();
  img.src = url;
  await img.decode();
  const c = h("canvas", { width: 64, height: 48 }), g = c.getContext("2d");
  g.drawImage(img, 0, 0, 64, 48);
  const p = g.getImageData(0, 0, 64, 48).data;
  let luz = 0;
  for (let i = 0; i < p.length; i += 4) luz += (p[i] * 0.3 + p[i + 1] * 0.59 + p[i + 2] * 0.11) / (64 * 48);
  return luz < 45 ? "La foto salió muy oscura. Si puedes, repítela con más luz." : luz > 235 ? "La foto salió muy clara. Si puedes, repítela sin el sol de frente." : "";
}

async function reportar() {
  let foto = null, obras = [];
  if (empresa()) obras = await api("/api/obras");
  const video = h("video", { autoplay: "", muted: "", playsinline: "" }), imagen = h("img", { alt: "Foto a registrar" });
  const texto = h("div", { class: "consejos" }, h("b", {}, "Para que se vea bien"), h("ol", {}, h("li", {}, "Tómala de frente, a un metro más o menos."), h("li", {}, "Pon una moneda junto a la grieta: sirve para medirla."), h("li", {}, "Evita sombras fuertes y que salgan personas o placas."))), marco = h("canvas", { class: "marco" });
  const guia = h("div", { class: "guia" }, h("span", {}, "De frente · con una moneda junto · sin sombras"));
  const luz = h("p", { class: "nota", role: "status", hidden: "" });
  const visor = h("div", { class: "visor" }, texto);
  const sugerencia = h("p", { class: "gris", role: "status" });
  const repetido = h("div", { class: "fila" });
  const cat = opciones("categoria", [["edif", "Casa o edificio"], ["vial", "Calle"]], "Dónde es el daño");
  cat.value = inicioCat;
  const dano = opciones("dano", [], "Qué ves");
  const llenaDanos = () => dano.llenar(Object.entries(DANOS).filter(([, d]) => d[1] === cat.value).map(([n]) => [n, n]));
  llenaDanos();

  const poner = async url => {
    foto = url;
    apagarCamara();
    imagen.src = url;
    visor.replaceChildren(imagen, marco);
    encender.textContent = "Tomar otra";
    contar("foto");
    const falla = await revisarLuz(url).catch(() => "");
    luz.textContent = falla;
    luz.hidden = !falla;
    avance();
    await analizar();
  };
  const analizar = async () => {
    marco.getContext("2d").clearRect(0, 0, marco.width, marco.height);
    if (!foto) return;
    if (cat.value !== "vial") { sugerencia.textContent = "En casas y edificios lo eliges tú: toca abajo lo que más se parezca a lo que ves."; return; }
    sugerencia.textContent = "Analizando…";
    try {
      const r = await api("/api/detectar", { foto: sinPrefijo(foto) });
      if (!r.disponible) sugerencia.textContent = "El análisis no está disponible ahora. No pasa nada: toca lo que ves y continúa.";
      else if (!r.hallazgos.length) sugerencia.textContent = "No reconocí el daño automáticamente. Pasa seguido: si tú lo ves, tócalo en «Qué ves» y continúa, o toma otra foto más de cerca.";
      else {
        const m = r.hallazgos.reduce((a, b) => (b.confianza > a.confianza ? b : a));
        dano.value = m.dano;
        avance();
        sugerencia.textContent = `Parece: ${m.dano} (${Math.round(m.confianza * 100)} % de confianza). Si no es, toca el correcto.`;
        await imagen.decode();
        marco.width = imagen.naturalWidth; marco.height = imagen.naturalHeight;
        marco.style.objectFit = "contain";
        const g = marco.getContext("2d"), [x, y, w, alto] = m.caja;
        g.strokeStyle = "#ffb020"; g.lineWidth = Math.max(3, marco.width / 200);
        g.strokeRect(x * marco.width, y * marco.height, w * marco.width, alto * marco.height);
        await revisarRepetido();
      }
    } catch (e) { sugerencia.textContent = e.message; }
  };

  const encender = boton("Encender cámara", async () => {
    if (camara) {
      await poner(await reducir(video));
      return;
    }
    try {
      camara = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } });
      video.srcObject = camara;
      visor.replaceChildren(video, guia);
      contar("camara");
      encender.textContent = "Tomar foto";
    } catch { sugerencia.textContent = "No pude abrir la cámara. Revisa el permiso o sube una foto."; }
  }, "principal");
  const archivo = entrada("archivo", { type: "file", accept: "image/*" });
  archivo.onchange = async () => {
    if (!archivo.files[0]) return;
    try { await poner(await reducir(archivo.files[0])); }
    catch { sugerencia.textContent = "No pude leer esa imagen. Usa JPG o PNG."; }
  };

  const estado = lista("estado", ESTADOS.map(e => [e, e])), municipio = entrada("municipio", {}), donde = entrada("donde", { placeholder: "Calle, número o parte de la casa" });
  estado.value = localStorage.getItem("estado") || "Jalisco";
  municipio.value = localStorage.getItem("municipio") || "";
  const revisarRepetido = async () => {
    repetido.replaceChildren();
    if (yo?.rol !== "particular" || cat.value !== "vial" || !dano.value || !municipio.value.trim()) return;
    const q = new URLSearchParams({ dano: dano.value, estado: estado.value, municipio: municipio.value });
    const { personas } = await api(`/api/repetidos?${q}`);
    if (!personas) return;
    repetido.append(h("span", {}, `${personas} persona(s) ya reportaron esto en ${municipio.value}.`), boton("Yo también lo vi", async () => {
      const r = await api("/api/testigo", { dano: dano.value, estado: estado.value, municipio: municipio.value });
      repetido.replaceChildren(h("span", {}, `Sumado: ya son ${r.personas}.`));
    }));
  };
  dano.onchange = municipio.onchange = estado.onchange = revisarRepetido;
  cat.onchange = () => { inicioCat = cat.value; llenaDanos(); repetido.replaceChildren(); analizar(); };

  const nota = entrada("nota", { maxlength: "500", placeholder: "Desde cuándo está, si gotea, si creció…" });
  const marcas3 = ["1 · Foto", "2 · Qué ves", "3 · Dónde"].map(t => h("b", {}, t));
  const avance = () => { const va = !foto ? 0 : !dano.value ? 1 : 2; marcas3.forEach((m, i) => m.classList.toggle("on", i === va)); };
  visor.setAttribute("data-t", "visor");
  avance();
  dano.addEventListener("change", avance);
  cat.addEventListener("change", avance);
  imagen.addEventListener("load", () => setTimeout(avance, 800));
  let datosFormulario;
  const conservar = () => { borrador = foto ? { foto, cat: cat.value, dano: dano.value } : null; };
  if (yo?.rol === "cuadrilla" || yo?.rol === "admin") datosFormulario = h("p", { class: "gris" }, "Aquí puedes probar la cámara; los registros los crea tu supervisor.");
  else if (!yo) datosFormulario = h("div", {}, h("p", {}, "Para guardarlo con folio y darle seguimiento necesitas una cuenta gratis. Tu foto se queda aquí mientras tanto."),
    h("a", { class: "boton principal", href: "#acceso", onclick: conservar }, "Continuar"));
  else if (empresa() && !obras.length) datosFormulario = h("p", {}, "Primero ", h("a", { href: "#obras" }, "crea una obra"), " para guardar daños en ella.");
  else {
    const lugar = empresa()
      ? [campo("Obra", lista("obra_id", obras.map(o => [o.id, o.nombre]))), campo("Dónde en la obra", donde)]
      : [campo("Estado", estado), campo("Municipio", municipio), campo("Dónde está", donde), campo("Algo más que ayude (opcional)", nota)];
    datosFormulario = formulario([...lugar, repetido], "Guardar registro", async d => {
      if (!foto) throw new Error("Falta la foto.");
      if (!dano.value) throw new Error("Elige qué ves.");
      if (!empresa()) { localStorage.setItem("estado", d.estado); localStorage.setItem("municipio", d.municipio); }
      const r = await api("/api/danos", { ...d, obra_id: d.obra_id ? Number(d.obra_id) : undefined, dano: dano.value, foto: sinPrefijo(foto) });
      borrador = null;
      if (yo.rol === "particular") return guardado(r);
      avisar(`Guardado con folio ${r.folio}.`);
      location.hash = "obras";
    });
  }
  pon(vista, h("h2", {}, "Reportar un daño"), h("div", { class: "pasos3" }, marcas3), h("div", { class: "rej" },
    h("section", {}, visor, h("p", { class: "fila" }, encender, h("label", { class: "boton" }, "Subir foto", Object.assign(archivo, { hidden: true }))), luz, sugerencia),
    h("section", { class: "caja" }, grupo("Es en", cat), grupo("Qué ves", dano), datosFormulario)));
  if (borrador && yo?.rol === "particular") {
    const b = borrador;
    cat.value = b.cat; llenaDanos();
    await poner(b.foto);
    if (b.dano) { dano.value = b.dano; avance(); }
  }
}

// Confirmación: el folio a la vista y lo que sigue, sin tener que buscarlo.
function guardado(d) {
  const vial = d.categoria === "vial";
  pon(vista, h("section", { class: "caja estrecha listo", role: "status" }, h("p", { class: "gris" }, "Quedó guardado con el folio"), h("p", { class: "folio" }, d.folio),
    h("p", {}, d.consejo),
    h("div", { class: "pila" },
      vial ? boton("Imprimir la hoja para el municipio", () => imprimir(d), "principal") : boton("Pedir revisión a una constructora", () => pedir(d, async () => {}).catch(e => avisar(e.message)), "principal"),
      boton("Compartir seguimiento", () => compartir(d).then(r => { d = r; }).catch(e => avisar(e.message))),
      h("a", { class: "boton", href: "#mias" }, "Ver mis revisiones")),
    h("p", { class: "gris" }, vial ? "La calle la repara tu municipio: entrega la hoja y marca aquí cuando lo hagas." : "Tú decides a quién pedirle la revisión. Te avisamos por correo cuando responda.")));
  scrollTo(0, 0);
}

// Plantillas de cotización: conceptos comunes por tipo de daño, sin precio. La constructora los ajusta.
const PLANTILLAS = {
  "Grieta": ["Revisión en sitio", "Abrir y limpiar la grieta", "Sellado de la grieta", "Resane y pintura"],
  "Se ve el fierro": ["Revisión en sitio", "Retirar concreto suelto", "Limpieza y protección de la varilla", "Mortero de reparación", "Acabado"],
  "Se cayó un pedazo": ["Revisión en sitio", "Protección de la zona", "Retirar material suelto", "Reposición de concreto", "Acabado"],
  "Óxido": ["Revisión en sitio", "Limpieza del óxido", "Recubrimiento anticorrosivo", "Resane y pintura"],
  "Manchas blancas": ["Revisión en sitio", "Buscar y corregir la filtración", "Limpieza de la superficie", "Impermeabilizante"],
};
const conceptosDe = dano => (PLANTILLAS[dano] || ["Revisión en sitio", "Materiales", "Mano de obra"]).map(concepto => ({ concepto }));

// Medir con una foto: primero la referencia y luego el ancho de la grieta.
function medirConFoto(d, hacer, volver) {
  const lienzo = h("canvas", { "aria-label": "Foto para medir" }), lupa = h("canvas", { class: "lupa", width: 150, height: 150, hidden: "" });
  const mmOtra = entrada("otra", { type: "number", min: "1", max: "1000", step: "0.1" }), otra = campo("¿Cuántos milímetros mide?", mmOtra);
  otra.hidden = true;
  const ref = lista("ref", REFERENCIAS), salida = h("p", { role: "status", class: "resultado" }, "Elige la foto para empezar.");
  const que = opciones("linea", [["referencia", "1 · Marcar la referencia"], ["grieta", "2 · Marcar el ancho de la grieta"]], "Qué vas a marcar");
  que.value = "referencia";
  let medidor = null, resultado = null;
  const guardar = boton("Guardar medida", () => hacer("medida", { mm: Math.max(0.1, Number(resultado.mm.toFixed(1))) }), "principal");
  guardar.disabled = true;
  const cambio = (r, l) => {
    resultado = r;
    guardar.disabled = !r;
    if (r) salida.textContent = `Ancho aproximado: ${r.mm.toFixed(1)} mm (± ${Math.max(0.1, r.margen).toFixed(1)}).`;
    else salida.textContent = !l.referencia ? "Arrastra de un borde al otro de la moneda." : !l.grieta ? "Ahora toca «2» y arrastra de un borde al otro de la grieta." : "Revisa la medida de la referencia.";
  };
  const cargar = async url => {
    const img = new Image();
    img.src = url;
    await img.decode();
    medidor = montarMedidor(lienzo, lupa, img, () => Number(ref.value || mmOtra.value), cambio);
    medidor.elegir(que.value);
    cambio(null, {});
    lienzo.hidden = false;
  };
  lienzo.hidden = true;
  que.addEventListener("change", () => medidor?.elegir(que.value));
  ref.onchange = () => { otra.hidden = !!ref.value; medidor?.recalcular(); };
  mmOtra.oninput = () => medidor?.recalcular();
  const archivo = entrada("foto", { type: "file", accept: "image/*", hidden: "" });
  const mal = () => { salida.textContent = "No pude leer esa imagen. Usa JPG o PNG."; };
  archivo.onchange = async () => { if (archivo.files[0]) await reducir(archivo.files[0], 2400).then(cargar).catch(mal); };
  pon(dialogo, h("h2", {}, "Medir con una foto"),
    h("p", { class: "gris" }, "La moneda debe estar pegada a la pared, junto a la grieta, y la foto tomada de frente. La foto nueva no se guarda."),
    h("p", { class: "fila" }, h("label", { class: "boton" }, "Tomar o subir otra foto", archivo), boton("Usar la foto del registro", () => cargar(`/archivos/${d.foto}`).catch(mal))),
    campo("Referencia", ref), otra, que, h("div", { class: "medidor" }, lienzo, lupa), salida,
    h("p", { class: "fila entre" }, boton("Volver", volver), guardar));
}

// Cita de calendario (.ics) para la visita; la abre cualquier calendario.
function calendario(d) {
  const f = t => t.toISOString().replace(/[-:]|\.\d{3}/g, ""), ini = new Date(d.visita), limpio = t => String(t || "").replace(/([\\;,])/g, "\\$1").replace(/\s+/g, " ");
  const ics = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//SIVIA//ES", "BEGIN:VEVENT", `UID:${d.folio}-${f(ini)}@sivia`, `DTSTAMP:${f(new Date())}`, `DTSTART:${f(ini)}`,
    `DTEND:${f(new Date(ini.getTime() + 36e5))}`, `SUMMARY:${limpio(`Visita ${d.folio}: ${d.dano}`)}`, `LOCATION:${limpio(`${d.donde || ""} ${d.municipio} ${d.estado}`)}`, "END:VEVENT", "END:VCALENDAR"].join("\r\n");
  descargar(ics, "text/calendar", `visita-${d.folio}.ics`);
}
function descargar(texto, tipo, nombre) {
  const url = URL.createObjectURL(new Blob([texto], { type: tipo }));
  h("a", { href: url, download: nombre }).click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

// ---------- registros ----------
const PASOS = { guardado: "Guardado", solicitado: "Solicitado", aceptado: "Aceptado", cotizado: "Cotizado", contratado: "Contratado", atendido: "Atendido", cerrado: "Cerrado", entregado: "Entregado al municipio" };

function fila(d, recargar) {
  return h("div", { class: "item entra" },
    h("img", { class: "mini", src: `/archivos/${d.foto}`, alt: "" }),
    h("span", { class: "texto" }, h("b", {}, `${d.folio} · ${d.dano}`), h("br"),
      h("span", { class: "gris" }, `${d.donde || d.municipio} · ${PASOS[d.paso]}${d.testigos > 1 ? ` · ${d.testigos} personas` : ""}`)),
    nivel(d.urgencia), boton("Ver detalle", () => detalle(d, recargar)));
}

const listado = (filas, vacio) => filas.length ? h("div", { class: "lista" }, filas) : h("p", { class: "caja gris" }, vacio);

function detalle(d, recargar) {
  const vial = d.categoria === "vial", cuadrilla = yo.rol === "cuadrilla", obra = (empresa() || cuadrilla) && !d.constructora;
  const pasos = vial && !obra ? ["guardado", "entregado", "atendido", "cerrado"] : obra ? ["guardado", "atendido", "cerrado"] : ["guardado", "solicitado", "aceptado", "cotizado", "contratado", "atendido", "cerrado"];
  const va = pasos.indexOf(d.paso);
  const hacer = async (accion, cuerpo = {}) => {
    try {
      const r = await api(`/api/danos/${d.id}/${accion}`, cuerpo);
      await recargar();
      if (accion === "rechazar") { dialogo.close(); avisar("Solicitud rechazada."); } else detalle(r, recargar);
    } catch (e) { avisar(e.message); }
  };
  const acciones = [];
  if (d.paso === "solicitado" && empresa()) acciones.push(boton("Aceptar solicitud", () => hacer("aceptar"), "principal"));
  if (empresa() && !obra && ["aceptado", "cotizado"].includes(d.paso)) acciones.push(cotizador(d, hacer));
  if (empresa() && !obra && ["aceptado", "cotizado", "contratado"].includes(d.paso))
    acciones.push(formulario([campo("Día y hora de la visita", entrada("fecha", { type: "datetime-local", value: d.visita || "", required: "" }))], "Agendar visita", v => hacer("visita", v)));
  if (empresa() && !obra && ["solicitado", "aceptado", "cotizado"].includes(d.paso))
    acciones.push(formulario([campo("Motivo del rechazo", entrada("motivo", { required: "" }))], "Rechazar", v => hacer("rechazar", v)));
  const subirDespues = () => {
    const f = entrada("foto", { type: "file", accept: "image/*", required: "" });
    return formulario([campo("Foto del después", f)], "Marcar atendido", async () => hacer("atender", { foto: sinPrefijo(await reducir(f.files[0])) }));
  };
  if (cuadrilla) {
    if ((obra && d.paso === "guardado") || d.paso === "contratado") acciones.push(subirDespues());
  } else if (empresa()) {
    const u = lista("urgencia", [["urgente", "Urgente"], ["pronto", "Pronto"], ["espera", "Puede esperar"]]);
    u.value = d.urgencia;
    u.onchange = () => hacer("urgencia", { urgencia: u.value });
    acciones.push(campo("Urgencia confirmada", u));
    if ((obra && d.paso === "guardado") || d.paso === "contratado") {
      const sitio = h("div");
      api("/api/cuadrilla").then(gente => {
        if (!gente.length) return sitio.append(h("p", { class: "gris" }, "El dueño puede invitar cuadrillas en «Equipo»."));
        const q = lista("usuario_id", [["", "Sin asignar"], ...gente.map(g => [g.id, g.nombre])], { onchange: () => hacer("asignar", { usuario_id: Number(q.value) || null }) });
        q.value = d.asignado_id ?? "";
        sitio.append(campo("Cuadrilla asignada", q));
      }).catch(e => avisar(e.message));
      acciones.push(sitio, subirDespues());
    }
    if (d.paso !== "cerrado") acciones.push(h("details", {}, h("summary", {}, "Denunciar contenido"),
      formulario([campo("Qué tiene de malo", entrada("motivo", { required: "", maxlength: "200" }))], "Enviar denuncia", async v => { await api(`/api/danos/${d.id}/denunciar`, v); avisar("Denuncia enviada."); })));
  } else {
    if (d.paso === "guardado" && !vial) acciones.push(boton("Pedir revisión a una constructora", () => pedir(d, recargar), "principal"));
    if (d.paso === "cotizado") acciones.push(boton("Aceptar cotización", () => hacer("contratar"), "principal"));
    if (vial && d.paso === "guardado") acciones.push(boton("Ya entregué la hoja al municipio", () => hacer("entregar")));
    if (!d.constructora && ["guardado", "entregado"].includes(d.paso)) acciones.push(boton("Ya lo arreglaron", () => hacer("atender")));
    acciones.push(boton(d.seguimiento ? "Copiar enlace de seguimiento" : "Compartir seguimiento", async () => { try { detalle(await compartir(d), recargar); } catch (e) { avisar(e.message); } }));
    if (d.seguimiento) acciones.push(boton("Dejar de compartir", () => hacer("descompartir")));
  }
  if (yo.rol === "particular" && d.constructora && ["atendido", "cerrado"].includes(d.paso)) {
    if (!d.calificacion) acciones.push(formulario([campo("¿Cómo te fue?", lista("estrellas", [5, 4, 3, 2, 1].map(n => [n, "★".repeat(n)]))),
      campo("Comentario (lo verán otros clientes; no pongas datos personales)", entrada("resena", { maxlength: "300" }))], "Calificar", v => hacer("calificar", { estrellas: Number(v.estrellas), resena: v.resena })));
    if (d.garantia_hasta && d.garantia_hasta >= new Date().toLocaleDateString("sv"))
      acciones.push(formulario([campo("Qué falló", entrada("motivo", { required: "", maxlength: "180" }))], "Pedir garantía", v => hacer("garantia", v)));
  }
  const propio = !cuadrilla && (!d.constructora || empresa());
  if (d.paso === "atendido" && propio) acciones.push(boton("Cerrar", () => hacer("cerrar"), "principal"));
  if (["atendido", "cerrado"].includes(d.paso) && propio) acciones.push(boton("Reabrir", () => hacer("reabrir")));

  const medidas = [];
  if (d.dano === "Grieta" && (yo.rol === "particular" || obra)) {
    const m = d.medidas, crecio = m.length > 1 ? +(m.at(-1).mm - m[0].mm).toFixed(1) : null;
    medidas.push(h("h3", {}, "¿Está creciendo?"), h("p", { class: "gris" }, "Mide el ancho siempre en el mismo punto, con una regla o con una moneda en la foto."), boton("Medir con una foto", () => medirConFoto(d, hacer, () => detalle(d, recargar))),
      m.map(x => h("div", {}, `${x.fecha}: ${x.mm} mm`)),
      crecio === null ? null : h("p", { class: crecio > 0 ? "error" : "gris" }, crecio > 0 ? `Creció ${crecio} mm desde el ${m[0].fecha}. Pide que la revise un ingeniero.` : "Sin crecimiento desde la primera medida."),
      formulario([campo("Ancho de hoy en milímetros", entrada("mm", { type: "number", step: "0.1", min: "0.1", required: "" }))], "Anotar medida", v => hacer("medida", v)));
  }

  pon(dialogo, 
    h("h2", {}, `${d.folio} · ${d.dano}`), h("p", { class: "gris" }, `${d.donde || "La dirección se muestra al aceptar"} · ${d.municipio}, ${d.estado}`),
    nivel(d.urgencia), h("p", {}, d.consejo), d.nota ? h("p", {}, `Nota: ${d.nota}`) : null,
    h("ol", { class: "linea" }, pasos.map((p, i) => h("li", { class: i <= va ? "hecho" : "" }, PASOS[p]))),
    h("div", { class: "fotos" }, h("img", { src: `/archivos/${d.foto}`, alt: "Antes" }), d.foto_despues ? h("img", { src: `/archivos/${d.foto_despues}`, alt: "Después" }) : null),
    d.constructora && !empresa() ? h("p", {}, "Constructora: ", h("a", { href: `#perfil/${d.constructora_id}`, target: "_blank" }, d.constructora)) : null,
    d.motivo ? h("p", { class: "error" }, d.motivo.startsWith("Garantía") ? d.motivo : `Solicitud rechazada: ${d.motivo}`) : null,
    d.visita ? h("p", { class: "fila" }, `Visita: ${cuando(d.visita)}`, boton("Agregar a mi calendario", () => calendario(d))) : null,
    d.garantia_hasta ? h("p", { class: "gris" }, `Garantía hasta el ${d.garantia_hasta}`) : null,
    d.calificacion ? h("p", {}, `Calificación: ${"★".repeat(d.calificacion)} ${d.resena || ""}`) : null,
    d.conceptos.length ? tabla(filasCotizacion(d)) : null,
    d.asignado ? h("p", { class: "gris" }, `Cuadrilla: ${d.asignado}`) : null,
    d.monto ? h("h3", {}, `Cotización: ${pesos(d.monto)} · ${d.dias} días`) : null,
    empresa() && d.telefono ? h("p", {}, `Teléfono del cliente: ${d.telefono}`) : null,
    ...acciones, ...medidas.flat().filter(Boolean),
    h("p", { class: "fila entre" }, boton("Cerrar ventana", () => dialogo.close()), boton("Imprimir o guardar PDF", () => imprimir(d))));
  if (!dialogo.open) dialogo.showModal();
}

const cuando = t => new Date(t).toLocaleString("es-MX", { dateStyle: "long", timeStyle: "short" });
const filasCotizacion = d => [["Concepto", "Cantidad", "Precio", "Importe"], ...d.conceptos.map(c => [c.concepto, String(c.cantidad), pesos(c.precio), pesos(c.cantidad * c.precio)])];

// Cotización por conceptos: el total se suma solo y el servidor lo vuelve a calcular.
function cotizador(d, hacer) {
  const caja = h("div"), total = h("p", { role: "status" });
  const filas = () => [...caja.children].map(f => Object.fromEntries([...f.querySelectorAll("input")].map(i => [i.name, i.value])));
  const suma = () => { total.textContent = `Total: ${pesos(filas().reduce((s, f) => s + f.cantidad * f.precio, 0))}`; };
  const nueva = (c = {}) => {
    const f = h("div", { class: "concepto" }, entrada("concepto", { placeholder: "Concepto", "aria-label": "Concepto", value: c.concepto || "", required: "", maxlength: "120" }),
      entrada("cantidad", { type: "number", step: "0.01", min: "0.01", placeholder: "Cantidad", "aria-label": "Cantidad", value: c.cantidad || "1", required: "" }),
      entrada("precio", { type: "number", step: "0.01", min: "0.01", placeholder: "Precio unitario", "aria-label": "Precio unitario", value: c.precio || "", required: "" }),
      boton("Quitar", () => { if (caja.children.length > 1) { f.remove(); suma(); } }));
    f.oninput = suma;
    caja.append(f);
  };
  (d.conceptos.length ? d.conceptos : [{}]).forEach(nueva);
  suma();
  const plantilla = boton(`Usar plantilla de «${d.dano}»`, () => {
    if (filas().some(f => f.concepto || f.precio) && !confirm("Se reemplazan los conceptos que ya escribiste.")) return;
    caja.replaceChildren();
    conceptosDe(d.dano).forEach(nueva);
    suma();
    caja.querySelector("[name=precio]").focus();
  });
  return formulario([h("h3", {}, "Cotización"), h("p", {}, plantilla), caja, h("p", {}, boton("Agregar concepto", () => nueva())), total,
    campo("Días de trabajo", entrada("dias", { type: "number", min: "1", value: d.dias || "", required: "" })),
    campo("Meses de garantía (0 si no das)", entrada("garantia", { type: "number", min: "0", max: "120", value: d.garantia ?? "0" }))],
    "Enviar cotización", v => hacer("cotizar", { conceptos: filas(), dias: v.dias, garantia: v.garantia }));
}

async function imprimir(d) {
  const fotos = [d.foto, d.foto_despues].filter(Boolean).map((f, i) => h("img", { src: `/archivos/${f}`, alt: i ? "Después" : "Antes" }));
  const logo = h("img", { class: "logo", src: "/logo.png", alt: "SIVIA" });
  $("#hoja").replaceChildren(logo, h("h1", {}, `SIVIA · Folio ${d.folio}`), h("p", {}, `${d.dano} · ${d.donde || ""} · ${d.municipio}, ${d.estado}`),
    h("p", {}, `Urgencia: ${d.urgencia} · Situación: ${PASOS[d.paso]} · Personas que lo reportan: ${d.testigos}`), ...fotos,
    ...d.medidas.map(x => h("p", {}, `Medida del ${x.fecha}: ${x.mm} mm`)),
    ...(d.monto ? [h("h2", {}, `Cotización de ${d.constructora || yo.empresa?.nombre || ""}`), h("p", {}, `Teléfono: ${d.constructora_tel || ""}`),
      d.conceptos.length ? tabla(filasCotizacion(d)) : "", h("p", {}, `Total: ${pesos(d.monto)} · ${d.dias} días de trabajo · Garantía: ${d.garantia ? `${d.garantia} meses` : "no incluida"}`)] : []),
    h("p", {}, "Registro informativo. No es un dictamen técnico."));
  await Promise.all([logo, ...fotos].map(i => i.decode().catch(() => {})));
  dialogo.close();
  print();
}

async function pedir(d, recargar) {
  const [empresas, planos] = await Promise.all([
    api(`/api/constructoras?${new URLSearchParams({ estado: d.estado, municipio: d.municipio })}`), api("/api/planos")]);
  const cerrar = boton("Cancelar", () => dialogo.close());
  if (!empresas.length) {
    pon(dialogo, h("h2", {}, "Aún no hay constructoras en tu zona"), h("p", {}, `No tenemos ninguna verificada en ${d.municipio}, ${d.estado}. Tu registro queda guardado.`), cerrar);
    return;
  }
  pon(dialogo, h("h2", {}, "Pedir revisión"), formulario([
    h("p", { class: "gris" }, "Elige una. Solo esa constructora verá tu solicitud; tu teléfono y dirección, hasta que la acepte."),
    empresas.map((e, i) => h("label", { class: "eleccion" }, entrada("empresa_id", { type: "radio", value: e.id, checked: !i }), h("b", {}, e.nombre), h("span", { class: "gris" }, `${calificacion(e)} · ${e.trabajos} trabajo(s) cerrado(s)${e.horas_respuesta != null ? ` · responde en ${espera(e.horas_respuesta)}` : ""}`),
      e.especialidades.length ? h("span", { class: "gris" }, e.especialidades.join(", ")) : null, e.resenas.map(r => h("span", { class: "gris" }, `«${r}»`)),
      h("a", { href: `#perfil/${e.id}`, target: "_blank" }, "Ver perfil y fotos"))),
    campo("Tu teléfono", entrada("telefono", { type: "tel", required: "" })),
    planos.length ? campo("Adjuntar un plano (opcional)", lista("plano_id", [["", "Ninguno"], ...planos.map(p => [p.id, p.nombre])])) : null,
    h("label", {}, entrada("acepto", { type: "checkbox" }), "Acepto compartir la foto y la ubicación, y mi teléfono y dirección cuando acepten."),
  ], "Enviar solicitud", async v => {
    const r = await api(`/api/danos/${d.id}/pedir`, { empresa_id: Number(v.empresa_id), telefono: v.telefono, plano_id: v.plano_id ? Number(v.plano_id) : null, acepto: v.acepto === "on" });
    await recargar();
    detalle(r, recargar);
  }), cerrar);
}

const ETAPAS = ["guardado", "solicitado", "aceptado", "cotizado", "contratado", "atendido", "cerrado"];
function tarjeta(d, recargar) {
  const va = d.paso === "entregado" ? 2 : ETAPAS.indexOf(d.paso);
  return h("article", { class: "caja tarjeta entra" },
    h("img", { class: "foto", src: `/archivos/${d.foto}`, alt: "" }), nivel(d.urgencia),
    h("h3", {}, d.dano), h("div", { class: "gris" }, `${d.folio} · ${d.donde || d.municipio}`),
    h("div", { class: "avance" }, h("i", { style: `width:${Math.round((va + 1) / ETAPAS.length * 100)}%` })),
    h("p", { class: "gris" }, `${PASOS[d.paso]}${d.testigos > 1 ? ` · ${d.testigos} personas` : ""}`),
    boton("Ver detalle", () => detalle(d, recargar)));
}

async function registros(titulo, filtro, vacio) {
  const danos = (await api("/api/danos")).filter(filtro);
  const recargar = () => registros(titulo, filtro, vacio);
  const caja = h("div", { "data-t": "lista" });
  const cat = lista("categoria", [["", "Todo"], ["edif", "Edificación"], ["vial", "Vialidad"]], { "aria-label": "Filtrar" });
  const pintarFilas = () => {
    const ver = danos.filter(d => !cat.value || d.categoria === cat.value);
    pon(caja, ver.length ? h("div", { class: "rej" }, ver.map(d => tarjeta(d, recargar))) : h("p", { class: "caja gris" }, vacio));
  };
  cat.onchange = pintarFilas;
  pintarFilas();
  const aviso1 = (texto, accion, d) => h("div", { class: "caja nota fila entre" }, h("span", {}, texto), boton(accion, () => detalle(d, recargar), "principal"));
  const orbita = yo.rol === "particular" && danos.length ? h("div", { class: "orbita", "data-t": "orbita" }) : null;
  const pregunta = h("div");
  pon(vista,
    h("div", { class: "banda", "data-t": "foto" }, h("div", {}, h("h2", {}, "¿Viste algo raro?"), "Tómale foto; son tres pasos."), h("a", { class: "boton", href: "#reportar" }, "📷 Tomar foto")),
    danos.filter(d => yo.rol === "particular" && d.paso === "cotizado").map(d => aviso1(`${d.constructora} te cotizó ${pesos(d.monto)} por «${d.dano}».`, "Ver cotización", d)),
    danos.filter(d => yo.rol === "particular" && d.constructora && !d.calificacion && ["atendido", "cerrado"].includes(d.paso)).map(d => aviso1(`${d.constructora} terminó «${d.dano}». ¿Cómo te fue?`, "Calificar", d)),
    pregunta, orbita,
    h("div", { class: "fila entre" }, h("h2", {}, titulo), h("div", {}, cat)), caja);
  encuesta(pregunta).catch(() => {});
  if (orbita) montarOrbita(orbita, danos.slice(0, 8).map(d => ({
    titulo: d.dano, sub: `${d.folio} · ${PASOS[d.paso]}`, foto: `/archivos/${d.foto}`,
    avance: ((d.paso === "entregado" ? 2 : ETAPAS.indexOf(d.paso)) + 1) / ETAPAS.length,
    abrir: () => detalle(d, recargar),
  })));
}

// CSV que Excel abre directo. Lo que empiece como fórmula se escribe como texto.
async function exportar() {
  const danos = await api("/api/danos");
  const celda = v => { const t = String(v ?? ""); return `"${(/^[=+\-@\t]/.test(t) ? `'${t}` : t).replaceAll('"', '""')}"`; };
  const filas = [["Folio", "Fecha", "Daño", "Urgencia", "Situación", "Municipio", "Dónde", "Cuadrilla", "Monto", "Días", "Visita", "Calificación"],
    ...danos.map(d => [d.folio, d.creado.replace("T", " "), d.dano, d.urgencia, PASOS[d.paso], d.municipio, d.donde, d.asignado, d.monto, d.dias, d.visita?.replace("T", " "), d.calificacion])];
  descargar("\ufeff" + filas.map(f => f.map(celda).join(",")).join("\r\n"), "text/csv", "sivia.csv");
}

const COLUMNAS = [["Por responder", ["solicitado"]], ["En cotización", ["aceptado", "cotizado"]], ["En obra", ["contratado"]], ["Atendidas", ["atendido", "cerrado"]]];
async function solicitudes() {
  const danos = (await api("/api/danos")).filter(d => !d.obra_id);
  const busca = entrada("busca", { type: "search", placeholder: "Folio, daño, municipio o cuadrilla", "aria-label": "Buscar" });
  const urge = lista("urgencia", [["", "Toda urgencia"], ["urgente", "Urgente"], ["pronto", "Pronto"], ["espera", "Puede esperar"]], { "aria-label": "Urgencia" });
  const tablero = h("div", { class: "tablero", "data-t": "tablero" });
  const llano = t => String(t || "").toLowerCase().normalize("NFD").replace(/\p{M}/gu, "");
  const pinta = () => {
    const q = llano(busca.value.trim());
    const ver = danos.filter(d => (!urge.value || d.urgencia === urge.value) && (!q || llano([d.folio, d.dano, d.municipio, d.donde, d.asignado].join(" ")).includes(q)));
    pon(tablero, COLUMNAS.map(([titulo, pasos]) => {
      const suyas = ver.filter(d => pasos.includes(d.paso));
      return h("div", { class: "columna" }, h("h3", {}, `${titulo} · ${suyas.length}`), suyas.length ? suyas.map(d => h("div", { class: "caja entra" },
        nivel(d.urgencia), h("h3", {}, d.dano), h("p", { class: "gris" }, `${d.folio} · ${d.donde || d.municipio}`), boton("Ver detalle", () => detalle(d, solicitudes)))) : h("p", { class: "gris" }, q || urge.value ? "Nada con ese filtro." : "Vacío."));
    }));
  };
  busca.oninput = urge.onchange = pinta;
  pinta();
  pon(vista, h("div", { class: "fila entre" }, h("h2", {}, "Solicitudes"), boton("Exportar a Excel", exportar)),
    danos.length ? h("div", { class: "fila filtros" }, busca, urge) : h("p", { class: "caja" }, yo.empresa.verificada ? "Todavía no te llegan solicitudes. Un perfil con fotos ayuda a que los clientes te elijan." : "Cuando se apruebe tu empresa, aquí verás las solicitudes de tus municipios, con foto y urgencia."), tablero);
}

async function tareas() {
  const danos = await api("/api/danos");
  const pendientes = danos.filter(d => !["atendido", "cerrado"].includes(d.paso)), hechas = danos.filter(d => !pendientes.includes(d));
  // Todo lo que hace falta en la calle, sin abrir nada: qué, dónde, cuándo y la foto del después.
  const trabajo = d => {
    const f = entrada("foto", { type: "file", accept: "image/*", capture: "environment", hidden: "" }), estado = h("p", { role: "status", class: "error" });
    const subir = h("label", { class: "boton principal grande" }, "Tomar foto del después", f);
    f.onchange = async () => {
      if (!f.files[0]) return;
      let foto;
      try { foto = await reducir(f.files[0]); } catch { estado.textContent = "No pude leer esa foto. Intenta otra vez."; return; }
      pon(estado);
      const ok = boton("Terminar trabajo", async () => {
        ok.disabled = true;
        try { await api(`/api/danos/${d.id}/atender`, { foto: sinPrefijo(foto) }); avisar(`${d.folio} terminado.`); await tareas(); }
        catch (e) { ok.disabled = false; estado.textContent = `${e.message} La foto sigue aquí: vuelve a intentar.`; }
      }, "principal grande");
      pon(cierre, h("img", { class: "foto", src: foto, alt: "Foto del después" }), ok, boton("Repetir foto", () => pon(cierre, subir)));
      f.value = "";
    };
    const cierre = h("div", { class: "pila" }, subir);
    return h("article", { class: "caja tarjeta entra" }, h("img", { class: "foto", src: `/archivos/${d.foto}`, alt: "" }), nivel(d.urgencia), h("h3", {}, d.dano),
      h("p", {}, `${d.donde}, ${d.municipio}`), d.nota ? h("p", {}, `Nota: ${d.nota}`) : null, d.motivo ? h("p", { class: "error" }, d.motivo) : null,
      d.visita ? h("p", {}, `Visita: ${cuando(d.visita)}`) : null,
      h("p", { class: "fila" }, h("a", { class: "boton", target: "_blank", rel: "noopener", href: `https://www.google.com/maps/search/?${new URLSearchParams({ api: "1", query: `${d.donde}, ${d.municipio}, ${d.estado}` })}` }, "Cómo llegar"), boton("Ver detalle", () => detalle(d, tareas))),
      cierre, estado);
  };
  pon(vista, h("h2", {}, "Mis tareas"), h("div", { "data-t": "tareas" }, pendientes.length ? h("div", { class: "rej" }, pendientes.map(trabajo)) : h("p", { class: "caja gris" }, "No tienes trabajos pendientes. Cuando te asignen uno, te llega un aviso.")),
    hechas.length ? [h("h3", {}, "Hechas"), listado(hechas.map(d => fila(d, tareas)))] : null);
}

// ---------- constructora ----------
async function obras() {
  const [o, danos] = await Promise.all([api("/api/obras"), api("/api/danos")]);
  pon(vista, h("h2", {}, "Obras"), h("div", { class: "rej" },
    h("section", {}, o.length ? o.map(x => h("div", { class: "caja entra" }, h("h3", {}, x.nombre), h("p", { class: "gris" }, `${x.municipio} · ${x.atendidos} de ${x.total} daños atendidos`),
      h("progress", { max: Math.max(1, x.total), value: x.atendidos }),
      listado(danos.filter(d => d.obra_id === x.id).map(d => fila(d, obras)), "Sin daños registrados."))) : h("p", { class: "caja gris" }, "Todavía no tienes obras.")),
    h("section", { class: "caja" }, h("h3", {}, "Nueva obra"),
      formulario([campo("Nombre", entrada("nombre", { required: "" })), campo("Municipio", entrada("municipio", { required: "" }))], "Crear obra", async d => { await api("/api/obras", d); await obras(); }),
      h("p", {}, h("a", { href: "#reportar" }, "Registrar un daño en una obra")))));
}

function grafica(d) {
  const grupos = [["Guardados", ["guardado", "entregado"]], ...COLUMNAS];
  const cuantos = grupos.map(([, pasos]) => d.filter(x => pasos.includes(x.paso)).length), tope = Math.max(1, ...cuantos);
  return h("div", { class: "caja bloque", "data-t": "grafica" }, h("h3", {}, "Registros por etapa"),
    h("div", { class: "graf" }, grupos.map(([t], i) => h("div", {}, h("b", {}, String(cuantos[i])), h("i", { style: `height:${cuantos[i] / tope * 120}px` }), t))));
}

const estrellas = d => { const c = d.filter(x => x.calificacion); return c.length ? `★ ${(c.reduce((s, x) => s + x.calificacion, 0) / c.length).toFixed(1)}` : "—"; };

// Qué falta para aparecer ante los clientes. Se quita cuando la empresa está aprobada y con fotos.
function estadoEmpresa(e, fotos) {
  const partes = [["Datos de contacto", true], ["RFC", !!e.rfc], ["Trabajos que haces", !!e.especialidades], [`Fotos de trabajos (${Math.min(fotos.length, 3)} de 3)`, fotos.length >= 3], ["Revisión de SIVIA", !!e.verificada]];
  if (partes.every(p => p[1])) return null;
  return h("section", { class: "caja bloque" }, h("h3", {}, e.verificada ? "Completa tu perfil" : "Tu empresa está en revisión"),
    e.verificada ? null : h("p", { class: "gris" }, "Todavía no apareces para los clientes. Con esto completo la revisión es más rápida; te avisamos por correo."),
    e.observacion ? h("p", { class: "error" }, `SIVIA pidió: ${e.observacion}`) : null,
    h("ul", { class: "ruta" }, partes.map(([t, ok]) => h("li", { class: ok ? "hecho" : "" }, t, h("span", { class: "gris" }, ok ? " · listo" : " · falta")))),
    partes.slice(0, 4).some(p => !p[1]) ? h("a", { class: "boton principal", href: "#empresa" }, "Completar") : null);
}

function embudo(m) {
  const pct = n => m.recibidas ? `${Math.round(n / m.recibidas * 100)} %` : "—";
  const barra = (t, n) => h("div", { class: "tramo" }, h("span", {}, t), h("i", { style: `--v:${m.recibidas ? n / m.recibidas * 100 : 0}%` }), h("b", {}, `${n} · ${pct(n)}`));
  return h("div", { class: "caja bloque", "data-t": "embudo" }, h("h3", {}, `Solicitudes de los últimos ${m.dias} días`),
    m.recibidas ? [barra("Recibidas", m.recibidas), barra("Cotizadas", m.cotizadas), barra("Contratadas", m.contratadas), barra("Atendidas", m.atendidas),
      h("p", { class: "gris" }, m.horas_respuesta == null ? "Aún no hay respuestas para calcular el tiempo." : `Tiempo promedio de respuesta: ${espera(m.horas_respuesta)}.`)]
      : h("p", { class: "gris" }, "Aquí verás cuántas solicitudes cotizas y contratas, y en cuánto tiempo respondes. Se llena con las solicitudes nuevas."));
}

async function resumen() {
  const [d, o, m, fotos] = await Promise.all([api("/api/danos"), api("/api/obras"), api("/api/metricas"), api("/api/trabajos")]);
  yo = (await api("/api/yo")).usuario;      // por si ya la aprobaron o le pidieron algo
  const abiertos = d.filter(x => !["atendido", "cerrado"].includes(x.paso));
  const cifra = (n, t, ruta) => h(ruta ? "a" : "div", { class: "caja cifra entra", href: ruta && `#${ruta}` }, h("b", {}, String(n)), t);
  const suyas = d.filter(x => !x.obra_id), cuantas = (...p) => suyas.filter(x => p.includes(x.paso)).length;
  const pregunta = h("div"), tarde = d.filter(x => m.atrasadas.includes(x.id));
  encuesta(pregunta).catch(() => {});
  pon(vista, h("h2", {}, yo.empresa.nombre),
    tarde.length ? h("div", { class: "caja nota fila entre" }, h("span", {}, `${tarde.length} solicitud(es) llevan más de un día sin respuesta. Los clientes ven cuánto tardas en responder.`), boton("Responder", () => detalle(tarde[0], resumen), "principal")) : null, pregunta,
    estadoEmpresa(yo.empresa, fotos),
    h("div", { class: "rej cuatro", "data-t": "cifras" }, cifra(cuantas("solicitado"), "por responder", "solicitudes"), cifra(cuantas("aceptado"), "por cotizar", "solicitudes"),
      cifra(suyas.filter(x => x.paso === "contratado" && !x.asignado_id).length, "por asignar", "solicitudes"), cifra(pesos(m.contratado_mes), "contratado este mes")),
    embudo(m),
    h("div", { class: "rej cuatro" }, cifra(abiertos.filter(x => x.urgencia === "urgente").length, "urgentes abiertos"), cifra(o.length, "obras", "obras"), cifra(pesos(d.filter(x => x.paso === "cotizado").reduce((s, x) => s + x.monto, 0)), "cotizado sin respuesta"),
      cifra(pesos(d.filter(x => !x.obra_id && ["contratado", "atendido", "cerrado"].includes(x.paso)).reduce((s, x) => s + x.monto, 0)), "en trabajos contratados"),
      cifra(estrellas(d), "calificación de tus clientes")),
    grafica(d),
    h("h3", {}, "Próximas visitas"), listado(d.filter(x => x.visita && x.visita >= new Date().toLocaleDateString("sv")).sort((a, b) => a.visita.localeCompare(b.visita)).map(x => h("div", { class: "item" }, h("span", { class: "texto" }, h("b", {}, cuando(x.visita)), h("br"), `${x.folio} · ${x.donde || x.municipio}`), boton("Ver detalle", () => detalle(x, resumen)))), "Sin visitas agendadas."),
    h("h3", {}, "Lo urgente"), listado(abiertos.filter(x => x.urgencia === "urgente").map(x => fila(x, resumen)), "Nada urgente."));
}

async function equipo() {
  const personas = await api("/api/equipo");
  pon(vista, h("h2", {}, "Equipo"), h("div", { class: "rej" },
    h("div", { class: "lista" }, personas.map(p => h("div", { class: "item" }, h("span", { class: "texto" }, h("b", {}, p.nombre), h("br"), h("span", { class: "gris" }, `${p.correo} · ${ROLES[p.rol]}${p.activo ? "" : " · de baja"}`)),
      p.rol !== "dueno" ? boton(p.activo ? "Dar de baja" : "Reactivar", async () => { await api(`/api/equipo/${p.id}`, { activo: !p.activo }); await equipo(); }) : null))),
    h("section", { class: "caja" }, h("h3", {}, "Invitar personal"), h("p", { class: "gris" }, "Entrégale su contraseña en persona."),
      formulario([campo("Puesto", lista("rol", [["cuadrilla", "Cuadrilla"], ["supervisor", "Supervisor"]])), cuentaNueva()], "Agregar", async d => { await api("/api/equipo", d); await equipo(); }))));
}

async function datosEmpresa() {
  const [b, fotos] = await Promise.all([api("/api/bitacora"), api("/api/trabajos")]);
  const e = yo.empresa, archivo = entrada("archivo", { type: "file", accept: "image/*", required: "" });
  const deEmpresa = () => { const f = formulario([campo("Municipios donde trabajas", entrada("municipios", { value: e.municipios, required: "" })), campo("Teléfono", entrada("telefono", { type: "tel", value: e.telefono, required: "" })),
    campo("RFC", entrada("rfc", { value: e.rfc || "", maxlength: "15", autocapitalize: "characters", disabled: !!(e.verificada && e.rfc) })), grupo("Trabajos que haces", casillas("especialidades", ESPECIALIDADES, (e.especialidades || "").split(",")))], "Guardar cambios", async d => {
    await api("/api/empresa", { ...d, especialidades: marcadas(f, "especialidades") }); yo = (await api("/api/yo")).usuario; avisar("Guardado.");
  }); return f; };
  pon(vista, h("h2", {}, "Empresa"), h("div", { class: "rej" },
    h("section", { class: "caja" }, h("h3", {}, e.nombre), h("p", { class: "gris" }, `${e.estado} · ${e.verificada ? "Verificada" : "En revisión"}`),
      e.observacion ? h("p", { class: "error" }, `SIVIA pidió: ${e.observacion}`) : null, deEmpresa()),
    h("section", { class: "caja" }, h("h3", {}, "Fotos de tus trabajos"), h("p", { class: "gris" }, "Se ven en tu perfil público. Usa fotos propias, sin personas ni placas. Hasta 6."),
      h("div", { class: "galeria" }, fotos.map(f => h("figure", {}, h("img", { src: `/archivos/${f.foto}`, alt: f.titulo }), h("figcaption", {}, f.titulo), boton("Quitar", () => { if (confirm("Se borra esta foto de tu perfil.")) intenta(() => api(`/api/trabajos/${f.id}/quitar`, {}), datosEmpresa); })))),
      fotos.length < 6 ? formulario([campo("Foto", archivo), campo("Qué trabajo es", entrada("titulo", { required: "", maxlength: "80", placeholder: "Reparación de losa en Zapopan" }))], "Subir foto", async d => {
        await api("/api/trabajos", { titulo: d.titulo, foto: sinPrefijo(await reducir(archivo.files[0], 1600)) }); await datosEmpresa();
      }) : null,
      e.verificada ? h("p", { class: "fila" }, h("a", { class: "boton", href: `#perfil/${e.id}`, target: "_blank" }, "Ver mi perfil"), boton("Compartir mi perfil", () => compartirTexto(e.nombre, `${e.nombre} en SIVIA`, `${location.origin}/#perfil/${e.id}`))) : h("p", { class: "gris" }, "Tu perfil será público cuando se apruebe la empresa.")),
    h("section", { class: "caja" }, h("h3", {}, "Bitácora"), h("table", {}, b.map(x => h("tr", {}, h("td", {}, x.fecha.replace("T", " ")), h("td", {}, x.usuario), h("td", {}, x.accion)))))));
}

// ---------- administrador ----------
async function aprobar() {
  const empresas = await api("/api/admin/empresas");
  const fila = e => h("div", { class: "item" },
    h("span", { class: "texto" }, h("b", {}, e.nombre), h("br"),
      h("span", { class: "gris" }, `${e.estado}: ${e.municipios} · tel. ${e.telefono}`), h("br"),
      h("span", { class: "gris" }, `${e.dueno} · ${e.correo}${e.correo_ok ? "" : " (sin confirmar)"}`), h("br"),
      h("span", { class: "gris" }, `RFC ${e.rfc || "sin capturar"} · ${(e.especialidades || "sin trabajos elegidos").replaceAll(",", ", ")}`),
      e.fotos.length ? h("span", { class: "fila" }, e.fotos.map(f => h("img", { class: "mini", src: `/archivos/${f.foto}`, alt: f.titulo, title: f.titulo }))) : null,
      e.verificada ? null : h("details", {}, h("summary", {}, e.observacion ? `Pediste: ${e.observacion}` : "Pedir algo que falta"),
        formulario([campo("Qué le falta (se le envía por correo)", entrada("observacion", { required: "", maxlength: "300" }))], "Enviar", async v => { await api(`/api/admin/empresas/${e.id}`, v); avisar("Enviado."); await aprobar(); }))),
    h("span", { class: `nivel ${e.verificada ? "espera" : "pronto"}` }, e.verificada ? "Aprobada" : "Por revisar"),
    boton(e.verificada ? "Suspender" : "Aprobar", async () => {
      try { await api(`/api/admin/empresas/${e.id}`, { verificada: !e.verificada }); await aprobar(); }
      catch (err) { avisar(err.message); }
    }, e.verificada ? "" : "principal"));
  pon(vista, h("h2", {}, "Constructoras"),
    h("p", { class: "gris" }, "Antes de aprobar, revisa la constancia fiscal y llama al teléfono."),
    h("div", { "data-t": "aprobar" }, listado(empresas.map(fila), "Todavía no se registra ninguna constructora.")));
}

const ROLES = { particular: "Particular", cuadrilla: "Cuadrilla", supervisor: "Supervisor", dueno: "Dueño", admin: "Administrador" };
const intenta = async (accion, despues) => { try { await accion(); await despues(); } catch (e) { avisar(e.message); } };
const tabla = filas => h("div", { class: "caja", style: "overflow-x:auto" }, h("table", {}, filas.map(f => h("tr", {}, f.map(c => h("td", {}, c))))));

async function usuarios() {
  const todos = await api("/api/admin/usuarios");
  pon(vista, h("h2", {}, "Usuarios"), h("div", { class: "lista" }, todos.map(p => h("div", { class: "item" },
    h("span", { class: "texto" }, h("b", {}, p.nombre), h("br"), h("span", { class: "gris" }, `${p.correo} · ${ROLES[p.rol]}${p.activo ? "" : " · de baja"}`)),
    p.rol === "admin" ? null : boton(p.activo ? "Dar de baja" : "Reactivar", () => intenta(() => api(`/api/admin/usuarios/${p.id}`, { activo: !p.activo }), usuarios))))));
}

async function denuncias() {
  const todas = await api("/api/admin/denuncias");
  const resolver = (n, borrar) => intenta(() => api(`/api/admin/denuncias/${n.id}`, { borrar }), denuncias);
  pon(vista, h("h2", {}, "Denuncias"), listado(todas.map(n => h("div", { class: "item" },
    h("img", { class: "mini", src: `/archivos/${n.foto}`, alt: "Foto denunciada" }),
    h("span", { class: "texto" }, h("b", {}, `${n.dano} · ${n.municipio}, ${n.estado}`), h("br"), h("span", { class: "gris" }, `«${n.motivo}» · ${n.denuncia} · ${n.fecha.replace("T", " ")}`)),
    boton("Descartar", () => resolver(n, false)),
    boton("Borrar registro", () => { if (confirm("Se borra el registro y sus fotos. No se puede deshacer.")) resolver(n, true); }))), "No hay denuncias pendientes."));
}

async function interesados() {
  const todos = await api("/api/admin/interesados");
  pon(vista, h("h2", {}, "Interesados"), listado(todos.map(i => h("div", { class: "item" },
    h("span", { class: "texto" }, h("b", {}, `${i.empresa} · ${i.nombre}`), h("br"), h("span", { class: "gris" }, `${i.telefono} · ${i.correo} · ${i.fecha.replace("T", " ")}`), i.mensaje ? h("span", { class: "gris", style: "display:block" }, i.mensaje) : null),
    boton(i.atendido ? "Marcar pendiente" : "Ya lo contacté", () => intenta(() => api(`/api/admin/interesados/${i.id}`, { atendido: !i.atendido }), interesados), i.atendido ? "" : "principal"))), "Nadie ha pedido demostración todavía."));
}

const ESPACIO_AVISO = 5e9;   // a partir de aquí conviene revisar el costo del almacenamiento
async function negocio() {
  const n = await api("/api/admin/negocio"), e = n.embudo;
  const cifra = (v, t) => h("div", { class: "caja cifra" }, h("b", {}, String(v)), t);
  const pct = (a, b) => b ? `${Math.round(a / b * 100)} %` : "—";
  pon(vista, h("h2", {}, "Negocio"), h("div", { class: "rej cuatro" }, cifra(n.particulares, "particulares con correo confirmado"), cifra(n.aprobadas, "constructoras aprobadas"), cifra(n.por_revisar, "constructoras por revisar"), cifra(n.activas, "constructoras que cotizaron en 30 días"),
    cifra(`${(n.bytes / 1e6).toFixed(1)} MB`, `en ${n.archivos} fotos y planos`)),
    n.bytes > ESPACIO_AVISO ? h("p", { class: "caja nota" }, "Las fotos ya ocupan más de 5 GB: revisa el costo del almacenamiento.") : null,
    embudo({ ...n.solicitudes, dias: n.dias }),
    h("h3", {}, "Recorrido para reportar, últimos 30 días"),
    tabla([["Paso", "Veces", "Contra fotos"], ["Abrió la cámara", String(e.camara), ""], ["Tomó o subió foto", String(e.foto), ""], ["Guardó el registro", String(e.guardado), pct(e.guardado, e.foto)], ["Pidió revisión", String(e.solicitado), pct(e.solicitado, e.foto)]]),
    h("h3", {}, "¿Recomendarían SIVIA?"),
    tabla([["Quién", "Respuestas", "NPS (−100 a 100)"], ["Clientes", String(n.clientes.respuestas), String(n.clientes.nps ?? "—")], ["Dueños de constructora", String(n.duenos.respuestas), String(n.duenos.nps ?? "—")]]),
    n.comentarios.map(c => h("p", { class: "caja" }, `${c.puntos}/10 · ${ROLES[c.rol]} · «${c.comentario}»`)),
    h("p", { class: "gris" }, "Con menos de unas 30 respuestas el NPS cambia mucho: lee los comentarios."),
    h("p", { class: "gris" }, "Son conteos sin datos de personas. Empezaron el 30 de diciembre de 2026: lo anterior no aparece."));
}

async function movimientos() {
  const b = await api("/api/admin/bitacora");
  pon(vista, h("h2", {}, "Bitácora"), tabla(b.map(x => [x.fecha.replace("T", " "), x.empresa || "SIVIA", x.usuario, x.accion])));
}

// ---------- planos ----------
async function paginaAImagen(archivo, pagina) {
  if (archivo.type !== "application/pdf") return reducir(archivo, 2400);
  const pdf = await import("https://unpkg.com/pdfjs-dist@4.4.168/build/pdf.min.mjs");
  pdf.GlobalWorkerOptions.workerSrc = "https://unpkg.com/pdfjs-dist@4.4.168/build/pdf.worker.min.mjs";
  const doc = await pdf.getDocument({ data: await archivo.arrayBuffer(), isEvalSupported: false }).promise;
  const p = await doc.getPage(Math.min(Math.max(1, pagina), doc.numPages));
  const base = p.getViewport({ scale: 1 }), vp = p.getViewport({ scale: 2000 / Math.max(base.width, base.height) });
  const c = h("canvas", { width: Math.round(vp.width), height: Math.round(vp.height) });
  await p.render({ canvasContext: c.getContext("2d"), viewport: vp }).promise;
  return c.toDataURL("image/jpeg", 0.9);
}

async function planos(elegido) {
  const todos = await api("/api/planos");
  const actual = todos.find(p => p.id === elegido) || todos[0];
  const archivo = entrada("archivo", { type: "file", accept: "image/png,image/jpeg,application/pdf", required: "" });
  const subir = formulario([campo("Nombre", entrada("nombre", { required: "" })), campo("Imagen o PDF", archivo), campo("Página (si es PDF)", entrada("pagina", { type: "number", min: "1", value: "1" }))], "Subir plano", async d => {
    let imagen;
    try { imagen = await paginaAImagen(archivo.files[0], Number(d.pagina)); }
    catch { throw new Error("No pude leer el archivo. Usa JPG, PNG o PDF; un DWG hay que exportarlo a PDF."); }
    const p = await api("/api/planos", { nombre: d.nombre, imagen: sinPrefijo(imagen) });
    await planos(p.id);
  });
  const lado = h("section", { class: "caja" }, h("h3", {}, "Subir plano o croquis"), subir,
    todos.length ? campo("Ver plano", Object.assign(lista("ver", todos.map(p => [p.id, p.nombre])), { value: String(actual.id), onchange: e => planos(Number(e.target.value)) })) : null);
  if (yo.rol === "cuadrilla") lado.replaceChildren(h("h3", {}, "Planos de tus trabajos"), todos.length ? lado.lastChild : h("p", { class: "gris" }, "Ninguno por ahora."));
  if (!actual) { pon(vista, h("h2", {}, "Planos"), h("div", { class: "rej" }, lado, h("p", { class: "caja gris" }, "Sube un plano para señalar dónde está cada falla."))); return; }

  let marcas = structuredClone(actual.marcas), trazo = null;
  const fondo = new Image();
  fondo.src = `/archivos/${actual.archivo}`;
  await fondo.decode();
  const c = h("canvas", { width: fondo.width, height: fondo.height, "aria-label": "Plano con marcas" }), g = c.getContext("2d");
  const notas = h("div");
  const herramienta = lista("t", [["circulo", "Encerrar en círculo"], ["flecha", "Flecha"], ["punto", "Punto"], ["lapiz", "Lápiz"]]);
  const tipo = lista("dano", Object.keys(DANOS).map(n => [n, n]));
  const dibuja = () => {
    g.drawImage(fondo, 0, 0);
    const grueso = Math.max(3, c.width / 250);
    [...marcas, trazo].filter(Boolean).forEach((m, i) => {
      const p = m.p.map(([x, y]) => [x * c.width, y * c.height]), [a, b] = [p[0], p.at(-1)];
      g.strokeStyle = g.fillStyle = { urgente: "#9f1d1d", pronto: "#7a5a06", espera: "#2f5d4a" }[DANOS[m.dano][0]];
      g.lineWidth = grueso; g.lineCap = "round"; g.beginPath();
      if (m.t === "circulo") g.ellipse((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, Math.abs(b[0] - a[0]) / 2 + 4, Math.abs(b[1] - a[1]) / 2 + 4, 0, 0, 7);
      else if (m.t === "punto") g.arc(a[0], a[1], grueso * 2.5, 0, 7);
      else {
        p.forEach(([x, y], j) => (j ? g.lineTo(x, y) : g.moveTo(x, y)));
        if (m.t === "flecha") {
          const ang = Math.atan2(b[1] - a[1], b[0] - a[0]);
          for (const d of [2.6, -2.6]) { g.moveTo(...b); g.lineTo(b[0] + grueso * 5 * Math.cos(ang + d), b[1] + grueso * 5 * Math.sin(ang + d)); }
        }
      }
      m.t === "punto" ? g.fill() : g.stroke();
      g.font = `700 ${grueso * 6}px sans-serif`;
      g.fillText(String(i + 1), a[0] + grueso * 2, a[1] - grueso * 2);
    });
  };
  const refrescaNotas = () => notas.replaceChildren(...marcas.map((m, i) => {
    const n = entrada("nota", { value: m.nota, placeholder: "Nota", "aria-label": `Nota de la marca ${i + 1}`, disabled: !actual.editable });
    n.oninput = () => { m.nota = n.value; };
    return h("div", { class: "item" }, h("b", {}, `${i + 1}. ${m.dano}`), h("span", { class: "texto" }, n),
      actual.editable ? boton("Borrar", () => { marcas.splice(i, 1); dibuja(); refrescaNotas(); }) : null);
  }));
  const punto = e => { const r = c.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top].map((v, i) => Math.min(1, Math.max(0, v / (i ? r.height : r.width)))); };
  c.onpointerdown = e => {
    if (!actual.editable) return;
    try { c.setPointerCapture(e.pointerId); } catch { /* sin captura se dibuja igual */ }
    trazo = { t: herramienta.value, dano: tipo.value, nota: "", p: [punto(e)] };
    dibuja();
  };
  c.onpointermove = e => {
    if (!trazo || trazo.t === "punto") return;
    trazo.p = trazo.t === "lapiz" ? [...trazo.p, punto(e)].slice(0, 500) : [trazo.p[0], punto(e)];
    dibuja();
  };
  c.onpointerup = () => { if (trazo) { marcas.push(trazo); trazo = null; dibuja(); refrescaNotas(); } };
  const controles = actual.editable
    ? h("div", { class: "fila" }, h("div", {}, herramienta), h("div", {}, tipo), boton("Deshacer", () => { marcas.pop(); dibuja(); refrescaNotas(); }),
      boton("Guardar marcas", async () => { try { await api(`/api/planos/${actual.id}`, { marcas }); avisar("Marcas guardadas."); } catch (e) { avisar(e.message); } }, "principal"))
    : h("p", { class: "gris" }, "Plano compartido por tu cliente: solo lectura.");
  dibuja(); refrescaNotas();
  pon(vista, h("h2", {}, "Planos"), lado, h("h3", {}, actual.nombre), controles,
    h("div", { class: "hoja-plano" }, c), h("p", {}, boton("Descargar imagen", () => h("a", { href: c.toDataURL("image/png"), download: "plano_con_fallas.png" }).click())), notas);
}

// ---------- navegación ----------
const mias = () => registros("Mis revisiones", () => true, "Todavía no guardas ningún daño.");
const PANTALLAS = { aprobar, inicio, acceso, recuperar, privacidad, constructora, reportar, mias, planos, solicitudes, obras, resumen, equipo, empresa: datosEmpresa, tareas, usuarios, denuncias, movimientos, ventas, interesados, condiciones, negocio, seguir: seguirEnlace, perfil: perfilPublico };
const PUBLICAS = ["privacidad", "condiciones", "seguir", "perfil"];   // cualquiera, con o sin cuenta
const MENUS = {
  admin: [["aprobar", "Constructoras"], ["negocio", "Negocio"], ["interesados", "Interesados"], ["denuncias", "Denuncias"], ["usuarios", "Usuarios"], ["movimientos", "Bitácora"]],
  cuadrilla: [["tareas", "Mis tareas"], ["planos", "Planos"], ["reportar", "Cámara"]],
  visitante: [["inicio", "Inicio"], ["reportar", "Cámara"], ["ventas", "Para constructoras"]],
  particular: [["mias", "Mis revisiones"], ["reportar", "Reportar"], ["planos", "Mis planos"]],
  supervisor: [["solicitudes", "Solicitudes"], ["obras", "Obras"], ["planos", "Planos"], ["reportar", "Cámara"]],
  dueno: [["resumen", "Resumen"], ["solicitudes", "Solicitudes"], ["obras", "Obras"], ["planos", "Planos"], ["reportar", "Cámara"], ["equipo", "Equipo"], ["empresa", "Empresa"]],
};

async function pintar() {
  vuelta++;
  apagarCamara();
  if (dialogo.open) dialogo.close();
  const menu = MENUS[yo?.rol || "visitante"];
  let [ruta, dato] = location.hash.slice(1).split("/");
  const permitidas = [...menu.map(m => m[0]), ...PUBLICAS, ...(yo ? [] : ["acceso", "recuperar", "constructora"])];
  if (!permitidas.includes(ruta)) ruta = menu[0][0];
  $("#menu").replaceChildren(...menu.map(([r, t]) => h("a", { href: `#${r}`, class: r === ruta ? "on" : "" }, t)));
  $("#cuenta").replaceChildren(yo
    ? h("div", { class: "fila" }, h("span", { class: "gris" }, yo.nombre), boton("Salir", async () => { await api("/api/salir", {}); cerrarTutorial(); document.querySelector("#charla").replaceChildren(); document.querySelector("#chat").hidden = true; yo = borrador = null; location.hash = "inicio"; pintar(); }))
    : h("a", { class: "boton principal", href: "#acceso" }, "Entrar"));
  refrescarCampana();
  try {
    await (yo && !yo.correo_ok && !PUBLICAS.includes(ruta) ? confirmar : PANTALLAS[ruta])(dato);
    if (yo?.correo_ok && !PUBLICAS.includes(ruta) && !borrador) tutorialSiEsNuevo();
  } catch (e) { pon(vista, h("p", { class: "caja error" }, e.message)); }
}

iniciarGuia(() => yo?.correo_ok ? yo.rol : "visitante", () => AVISO.contacto);
navigator.serviceWorker?.register("/sw.js").catch(() => {});
try {
  ({ usuario: yo, estados: ESTADOS, danos: DANOS, aviso: AVISO, especialidades: ESPECIALIDADES } = await api("/api/yo"));
  if (AVISO.contacto) $("#soporte").append(h("a", { href: AVISO.contacto.includes("@") ? `mailto:${AVISO.contacto}` : "#privacidad" }, "Soporte"), " · ");
  addEventListener("hashchange", pintar);
  pintar();
} catch {
  pon(vista, h("section", { class: "caja estrecha" }, h("h2", {}, "Sin conexión"), h("p", {}, "No pude comunicarme con SIVIA. Revisa tu internet e intenta otra vez."), boton("Reintentar", () => location.reload(), "principal")));
}
