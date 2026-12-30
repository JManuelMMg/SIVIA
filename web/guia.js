// Tutorial paso a paso y asistente «Siv». El asistente responde con textos preparados: no usa IA ni manda nada fuera.
const $ = s => document.querySelector(s);
let rolActual = () => "visitante", contacto = () => "", paso = null;

const AYUDA = ["", "#abre", "¿Dudas?", "Pregúntale a Siv; te lleva a cada función."];
const TOUR = {
  visitante: [["inicio", "[data-t=escena]", "Recorre el túnel", "Baja despacio: cada tramo te muestra algo que puedes registrar."],
    ["inicio", "[data-t=empezar]", "Empieza aquí", "Puedes probar la cámara sin cuenta; para guardar, crea una."], AYUDA],
  particular: [["mias", "[data-t=foto]", "Toma la foto", "Desde aquí reportas: foto, qué ves y dónde."],
    ["mias", "[data-t=orbita]", "Tus revisiones en órbita", "Pasa el cursor para detenerlas, arrástralas para girar y toca una para abrirla."],
    ["mias", "[data-t=lista]", "Sigue el avance", "Cada tarjeta muestra en qué va. Ábrela para medir grietas, pedir revisión o imprimir."],
    ["reportar", "[data-t=visor]", "Cámara o galería", "En calle, SIVIA sugiere el daño. En casa o edificio lo eliges tú."],
    ["", '#menu a[href="#planos"]', "Tus planos", "Sube un plano y señala dónde está cada falla."], AYUDA],
  supervisor: [["solicitudes", "[data-t=tablero]", "Tus solicitudes", "De izquierda a derecha: por responder, en cotización, en obra y atendidas."],
    ["", '#menu a[href="#obras"]', "Tus obras", "Registra daños dentro de cada obra."], AYUDA],
  dueno: [["resumen", "[data-t=cifras]", "Lo pendiente", "Lo que falta responder y lo urgente."],
    ["resumen", "[data-t=embudo]", "Cuánto te rinde", "De las solicitudes que recibes, cuántas cotizas, cuántas contratas y en cuánto respondes."],
    ["", '#menu a[href="#equipo"]', "Tu equipo", "Da de alta o de baja a tus supervisores."], AYUDA],
  cuadrilla: [["tareas", "[data-t=tareas]", "Tus tareas", "Cada tarjeta dice qué hay que arreglar y cómo llegar. Al terminar, toma ahí mismo la foto del después."], AYUDA],
  admin: [["aprobar", "[data-t=aprobar]", "Aprobar constructoras", "Revisa sus datos: solo las aprobadas aparecen a los clientes."], AYUDA],
};

export function cerrarTutorial() {
  paso = null;
  $("#foco").hidden = $("#globo").hidden = true;
}

async function esperar(selector) {
  for (let i = 0; i < 30; i++) {
    const el = $(selector);
    if (el) return el;
    await new Promise(r => setTimeout(r, 100));
  }
  return null;
}

async function mostrar(i) {
  const rol = rolActual(), pasos = TOUR[rol];
  if (i >= pasos.length) return cerrarTutorial();
  paso = i;
  const [ruta, selector, titulo, texto] = pasos[i];
  if (ruta && location.hash !== `#${ruta}`) location.hash = ruta;
  const el = await esperar(selector);
  if (paso !== i || rolActual() !== rol) return;
  if (!el) return mostrar(i + 1);
  el.scrollIntoView({ block: "center" });
  requestAnimationFrame(() => {
    const r = el.getBoundingClientRect(), foco = $("#foco"), globo = $("#globo");
    foco.hidden = globo.hidden = false;
    Object.assign(foco.style, { left: `${r.left - 6}px`, top: `${r.top - 6}px`, width: `${r.width + 12}px`, height: `${r.height + 12}px` });
    const b = (t, onclick, clase = "") => Object.assign(document.createElement("button"), { type: "button", textContent: t, onclick, className: clase });
    const h = document.createElement("h3"), p = document.createElement("p"), pie = document.createElement("div"), cuenta = document.createElement("span");
    h.textContent = titulo;
    p.textContent = texto;
    cuenta.textContent = `${i + 1} de ${pasos.length}`;
    cuenta.className = "gris";
    pie.className = "fila entre";
    pie.append(cuenta, b("Saltar", cerrarTutorial), b(i + 1 === pasos.length ? "Listo" : "Siguiente", () => mostrar(i + 1), "principal"));
    globo.replaceChildren(h, p, pie);
    const alto = globo.offsetHeight, abajo = r.bottom + 16 + alto < innerHeight;
    globo.style.left = `${Math.max(8, Math.min(innerWidth - globo.offsetWidth - 8, r.left))}px`;
    globo.style.top = `${Math.max(8, Math.min(innerHeight - alto - 8, abajo ? r.bottom + 16 : r.top - alto - 16))}px`;
  });
}

/** La primera vez que alguien entra a su cuenta en este navegador, se le ofrece solo. */
export function tutorialSiEsNuevo() {
  const rol = rolActual(), clave = `tutorial-${rol}`;
  if (rol === "visitante" || localStorage.getItem(clave)) return;
  localStorage.setItem(clave, "1");
  mostrar(0);
}

// [palabras, respuesta, pantalla a la que puede llevar]
const SABE = [
  [/aviso|notific|campana/, "La campana de arriba junta los avisos de tus registros. Ahí mismo puedes apagar o encender los correos.", null],
  [/soporte|ayuda humana|hablar con|persona/, "El correo de soporte está al pie de la página, junto al aviso de privacidad.", null],
  [/seguimiento|compart|enlace|folio|estado de mi/, "Abre tu registro y toca «Compartir seguimiento»: quien reciba el enlace ve el avance sin cuenta, pero no tu foto, dirección ni teléfono.", "mias"],
  [/garant/, "Si el trabajo tiene garantía vigente, abre el registro y usa «Pedir garantía». La constructora recibe el aviso.", "mias"],
  [/calific|estrella|opini|rese/, "Cuando la constructora marca el trabajo como atendido, puedes darle de 1 a 5 estrellas desde el registro.", "mias"],
  [/moneda|regla|milimetr|milímetr/, "En una grieta elige «Medir con una foto»: marca la moneda, luego el ancho de la grieta, y SIVIA calcula los milímetros aproximados.", "mias"],
  [/instalar|celular|aplicaci|\bapp\b/, "En el menú de tu navegador elige «Instalar» o «Agregar a pantalla de inicio». Se abre como una aplicación.", null],
  [/911|emergencia|derrumb|se (está )?cay|olor a gas|peligro/, "Si hay peligro, aléjate y llama al 911. Después registra el daño.", null],
  [/segur|aguanta|habitar|dictam/, "No puedo decir si una construcción es segura: eso lo determina un ingeniero. Puedo ayudarte a pedir la revisión.", "mias"],
  [/grieta|medir|medida|crec/, "Pon una regla junto a la grieta y anota el ancho siempre en el mismo punto, desde «Ver detalle». Si crece, pide revisión.", "mias"],
  [/cotiz|precio|cuesta|presupuesto|cobr/, "La constructora que elijas envía monto y días desde Solicitudes; el cliente decide si acepta.", "solicitudes"],
  [/bache|coladera|calle|municipio|banqueta/, "La calle pública la repara el municipio: guarda el reporte e imprime tu hoja para entregarla.", "reportar"],
  [/constructora|pedir|revisi[oó]n/, "Abre tu registro, elige «Pedir revisión» y una constructora de tu municipio. Verá tu teléfono y dirección solo cuando acepte.", "mias"],
  [/plano|croquis/, "En Planos subes una imagen o PDF y señalas cada falla con círculo, flecha, punto o a mano.", "planos"],
  [/foto|reportar|registr|c[aá]mara|guardar/, "Toma o sube la foto, elige qué ves, escribe dónde está y guarda.", "reportar"],
  [/aprob|administrador|verific/, "Un administrador revisa los datos de cada constructora antes de que aparezca a los clientes.", "aprobar"],
  [/dato|privac|borrar mi/, "Tus fotos solo las ve quien tiene permiso. Puedes pedir acceso o borrado; está en el Aviso de privacidad.", "privacidad"],
  [/contrase|clave|c[oó]digo|correo|entrar/, "En «Entrar» usa «Olvidé mi contraseña». El código llega por correo; revisa también spam.", "recuperar"],
];
export const responder = q => SABE.find(([re]) => re.test(q.toLowerCase())) || null;

function decir(texto, mio, ruta) {
  const m = document.createElement("div");
  m.className = `msg${mio ? " mio" : ""}`;
  m.textContent = texto;
  if (ruta) {
    const b = Object.assign(document.createElement("button"), { type: "button", textContent: "Llévame" });
    b.onclick = () => { $("#chat").hidden = true; location.hash = ruta; };
    m.append(b);
  }
  $("#charla").append(m);
  $("#charla").scrollTop = 1e6;
}

function preguntar(q) {
  decir(q, true);
  const r = responder(q);
  // solo se ofrece llevar a donde esta cuenta puede entrar
  const puede = ruta => ruta && (ruta === "privacidad" || (ruta === "recuperar" && rolActual() === "visitante") || $(`#menu a[href="#${ruta}"]`));
  setTimeout(() => r ? decir(r[1], false, puede(r[2]) ? r[2] : null)
    : decir(`Aún no sé eso. Puedo ayudarte con: reportar, grietas, pedir constructora, cotizaciones, seguimiento, planos, contraseña y privacidad.${contacto() ? ` Si prefieres hablar con una persona, escribe a ${contacto()}.` : ""}`), 300);
}

export function iniciarGuia(rol, correo) {
  rolActual = rol;
  contacto = correo;
  $("#tutorial").onclick = () => mostrar(0);
  $("#abre").onclick = () => {
    $("#chat").hidden = !$("#chat").hidden;
    if (!$("#charla").childElementCount) decir("Hola, soy Siv. ¿Qué quieres hacer?");
  };
  for (const t of ["¿Cómo reporto?", "¿Es seguro mi muro?", "Pedir constructora", "Compartir seguimiento", "Olvidé mi contraseña"]) {
    $("#chips").append(Object.assign(document.createElement("button"), { type: "button", textContent: t, onclick: () => preguntar(t) }));
  }
  $("#pregunta").onsubmit = e => {
    e.preventDefault();
    const campo = e.target.querySelector("input"), q = campo.value.trim();
    campo.value = "";
    if (q) preguntar(q);
  };
  addEventListener("resize", () => paso !== null && mostrar(paso));
  addEventListener("keydown", e => { if (e.key === "Escape") { cerrarTutorial(); $("#chat").hidden = true; } });
}
