// Pantallas de ejemplo para la portada: el mismo aspecto de la plataforma, con datos inventados y sin conexión al servidor.
const muro = (extra = "") => `<svg viewBox="0 0 220 130" aria-hidden="true"><rect width="220" height="130" fill="#cfc7ba"/><path d="M0 44h220M0 88h220M60 0v44M150 0v44M100 44v44M190 44v44M50 88v42M140 88v42" stroke="#b8ae9f" stroke-width="2"/><path d="M70 0l16 30-10 22 26 26-8 24 20 28" fill="none" stroke="#2a2724" stroke-width="4"/>${extra}</svg>`;
const urge = (clase, texto) => `<span class="nivel ${clase}">${texto}</span>`;
const pasos = (hechos, lista) => `<ol class="m-pasos">${lista.map((t, i) => `<li class="${i < hechos ? "ok" : ""}">${t}</li>`).join("")}</ol>`;
const boton = t => `<span class="m-boton">${t}</span>`;

const CLIENTE = {
  foto: `<b>Reportar</b>${muro('<path d="M40 34V16H62M158 16H180V34M180 96V114H158M62 114H40V96" fill="none" stroke="#c85a32" stroke-width="5"/>')}<p>¿Qué ves?</p><div class="m-chips"><i class="on">Grieta</i><i>Óxido</i><i>Se ve el fierro</i></div>${boton("Guardar con folio")}`,
  medir: `<b>Medir grieta</b>${muro('<circle cx="164" cy="82" r="24" fill="#c59b27" stroke="#8a6a12" stroke-width="3"/><text x="164" y="88" text-anchor="middle" font-size="17" font-weight="700" fill="#3d2f06">$1</text><path d="M78 52h24" stroke="#c85a32" stroke-width="5"/>')}<p class="m-dato">1.2 mm</p><p>Hace una semana: 0.9 mm</p>${boton("Guardar medida")}`,
  pedir: `<b>Elige constructora</b><div class="m-caja"><strong>Constructora Ladera</strong><p>★ 4.8 · 12 trabajos cerrados</p><p>Responde en 2 horas</p></div><div class="m-caja"><strong>Obras del Valle</strong><p>★ 4.5 · 7 trabajos cerrados</p><p>Responde en 5 horas</p></div>${boton("Pedir cotización")}`,
  hoja: `<b>Hoja para tu municipio</b>${`<svg viewBox="0 0 220 130" aria-hidden="true"><rect width="220" height="130" fill="#8b9094"/><path d="M0 65h70M150 65h70" stroke="#f4f2ed" stroke-width="5" stroke-dasharray="22 14"/><ellipse cx="112" cy="70" rx="48" ry="25" fill="#3a3d40"/><ellipse cx="114" cy="74" rx="35" ry="16" fill="#24272a"/></svg>`}<p><strong>Bache</strong><br>Folio SIVIA-00012</p>${urge("pronto", "Pronto")}${boton("Imprimir hoja")}`,
  avance: `<b>Seguimiento</b><p>Folio SIVIA-00003</p>${pasos(4, ["Solicitud enviada", "Cotización recibida", "Constructora contratada", "Visita agendada", "Trabajo terminado"])}${boton("Compartir enlace")}`,
};
const OBRA = `<b>Resumen</b><div class="m-caja aviso"><p>1 solicitud lleva más de un día sin respuesta.</p></div><div class="m-cifras"><span><strong>8</strong>recibidas</span><span><strong>5</strong>cotizadas</span><span><strong>3</strong>contratadas</span></div><div class="m-caja">${urge("urgente", "Urgente")}<p><strong>Se ve el fierro</strong><br>Losa del patio, Zapopan</p></div>${boton("Cotizar")}`;
const CUADRILLA = `<b>Mis tareas</b>${muro()}${urge("urgente", "Urgente")}<p><strong>Grieta en muro</strong><br>Visita: mañana, 10:00 a. m.</p><span class="m-boton suave">Cómo llegar</span>${boton("Tomar foto del después")}`;

/** Un celular dibujado con una pantalla adentro. Es decorativo: el texto de al lado dice lo mismo. */
export function celular(html, clase = "") {
  const d = document.createElement("div");
  d.className = `celular ${clase}`;
  d.setAttribute("aria-hidden", "true");
  d.innerHTML = `<div class="pantalla">${html}</div>`;
  return d;
}

// Lo que aparece en el túnel: frase, explicación y pantalla de cada tramo.
export const TRAMOS = [
  ["Foto, folio y seguimiento.", "Registra un daño en tres pasos y pide cotización a una constructora revisada. Gratis para ti.", CLIENTE.foto],
  ["Mide la grieta en la foto.", "Pon una moneda junto a ella y mira si crece. La medida es aproximada.", CLIENTE.medir],
  ["Elige a quién llamar.", "Compara calificación, trabajos cerrados y cuánto tarda en responder.", CLIENTE.pedir],
  ["¿Es en la calle?", "Junta la hoja con folio y llévala a tu municipio.", CLIENTE.hoja],
  ["Sigue el arreglo.", "Comparte el avance con un enlace, sin mostrar tus datos.", CLIENTE.avance]];

export const ROLES_MUESTRA = [
  { nombre: "Cliente", titulo: "Tu daño, de la foto al arreglo", html: CLIENTE.avance, ruta: "reportar", accion: "Reportar un daño",
    puntos: ["Mide la grieta en la foto con una moneda", "Compara constructoras por calificación y tiempo de respuesta", "Recibe un aviso cada vez que algo avanza", "Comparte el seguimiento con un enlace sin datos personales"] },
  { nombre: "Constructora", titulo: "Que ninguna solicitud se te pase", html: OBRA, ruta: "ventas", accion: "Ver qué incluye",
    puntos: ["Mira qué solicitudes llevan más de un día sin respuesta", "Cotiza con plantillas y agenda la visita", "Muestra tus trabajos en un perfil público", "Consulta cuánto cotizas y cuánto te contratan"] },
  { nombre: "Cuadrilla", titulo: "Lo necesario en la obra, sin buscar", html: CUADRILLA, ruta: "ventas", accion: "Ver cómo funciona para equipos",
    puntos: ["Cada trabajo en una tarjeta con foto y dirección", "«Cómo llegar» abre el mapa", "Toma la foto del después y termina el trabajo ahí mismo"] }];
