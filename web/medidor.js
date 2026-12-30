// Mide el ancho de una grieta en una foto comparándola con algo de tamaño conocido. Todo pasa en el navegador.
// Es una aproximación: la moneda y la grieta deben estar en el mismo plano y la foto tomada de frente.
export const REFERENCIAS = [["21", "Moneda de $1"], ["23", "Moneda de $2"], ["25.5", "Moneda de $5"], ["28", "Moneda de $10"], ["85.6", "Tarjeta (lado largo)"], ["", "Otra medida"]];

const largo = ([a, b]) => Math.hypot(b[0] - a[0], b[1] - a[1]);
/** Ancho en mm y margen, suponiendo que cada extremo se marcó con un error de un pixel. */
export function calcular(referencia, grieta, mm) {
  const r = largo(referencia), g = largo(grieta);
  if (!(r > 10 && g > 0 && mm > 0)) return null;
  const ancho = g / r * mm;
  return { mm: ancho, margen: ancho * Math.hypot(Math.SQRT2 / g, Math.SQRT2 / r) };
}

/** Prepara el lienzo. `mmReferencia` devuelve los milímetros elegidos; `cambio` recibe el resultado o null. */
export function montarMedidor(lienzo, lupa, imagen, mmReferencia, cambio) {
  const g = lienzo.getContext("2d"), z = lupa.getContext("2d");
  const lineas = { referencia: null, grieta: null };
  let cual = "referencia", activa = false;
  lienzo.width = imagen.naturalWidth; lienzo.height = imagen.naturalHeight;
  const pinta = () => {
    g.drawImage(imagen, 0, 0);
    for (const [n, color] of [["referencia", "#ffd35c"], ["grieta", "#ff5a36"]]) {
      const l = lineas[n];
      if (!l) continue;
      const fino = Math.max(1, lienzo.width / 900);
      g.strokeStyle = color; g.lineWidth = n === "grieta" ? fino : fino * 2;
      g.beginPath(); g.moveTo(...l[0]); g.lineTo(...l[1]); g.stroke();
      for (const [x, y] of l) { g.beginPath(); g.arc(x, y, fino * 6, 0, 7); g.stroke(); }
    }
  };
  const acercar = ([x, y]) => {
    const lado = lienzo.width / 14;
    z.fillStyle = "#1d2023"; z.fillRect(0, 0, lupa.width, lupa.height);
    z.imageSmoothingEnabled = false;
    z.drawImage(lienzo, x - lado / 2, y - lado / 2, lado, lado, 0, 0, lupa.width, lupa.height);
    z.strokeStyle = "#fff"; z.beginPath();
    z.moveTo(lupa.width / 2, 0); z.lineTo(lupa.width / 2, lupa.height); z.moveTo(0, lupa.height / 2); z.lineTo(lupa.width, lupa.height / 2); z.stroke();
  };
  const punto = e => {
    const r = lienzo.getBoundingClientRect();
    return [(e.clientX - r.left) / r.width * lienzo.width, (e.clientY - r.top) / r.height * lienzo.height];
  };
  const avisa = () => cambio(lineas.referencia && lineas.grieta ? calcular(lineas.referencia, lineas.grieta, mmReferencia()) : null, lineas);
  lienzo.onpointerdown = e => {
    try { lienzo.setPointerCapture(e.pointerId); } catch { /* sin captura se dibuja igual */ }
    activa = true; lupa.hidden = false;
    lineas[cual] = [punto(e), punto(e)];
    pinta(); acercar(punto(e));
  };
  lienzo.onpointermove = e => { if (activa) { lineas[cual][1] = punto(e); pinta(); acercar(punto(e)); avisa(); } };
  lienzo.onpointerup = lienzo.onpointercancel = () => { activa = false; lupa.hidden = true; avisa(); };
  pinta();
  return { elegir: n => { cual = n; }, recalcular: avisa };
}
