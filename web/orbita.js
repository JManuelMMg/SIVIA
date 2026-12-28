// Las revisiones giran alrededor de un edificio. Se detienen al pasar el cursor o enfocarlas; se arrastran para girar.
export function montarOrbita(cont, registros) {
  const crear = (etiqueta, props = {}) => Object.assign(document.createElement(etiqueta), props);
  const giro = crear("div", { className: "giro" });
  const tarjetas = registros.map(r => {
    const b = crear("button", { type: "button" });
    const barra = crear("i");
    barra.style.setProperty("--v", `${Math.round(r.avance * 100)}%`);
    b.append(crear("img", { src: r.foto, alt: "" }), crear("b", { textContent: r.titulo }), crear("span", { textContent: r.sub }), barra);
    b.onclick = () => { if (arrastrado < 8) r.abrir(); };
    giro.append(b);
    return b;
  });
  const centro = crear("div", { className: "centro" });
  centro.setAttribute("aria-hidden", "true");
  cont.append(centro, giro);

  const quieto = matchMedia("(prefers-reduced-motion:reduce)").matches;
  let angulo = 0, antes = 0, encima = false, x0 = null, arrastrado = 0;
  cont.onpointerdown = e => { x0 = e.clientX; arrastrado = 0; };
  cont.onpointermove = e => {
    if (x0 === null) return;
    angulo += (e.clientX - x0) / 180;
    arrastrado += Math.abs(e.clientX - x0);
    x0 = e.clientX;
  };
  cont.onpointerup = cont.onpointercancel = () => { x0 = null; };
  cont.onpointerleave = () => { x0 = null; encima = false; };
  giro.onpointerover = () => { encima = true; };
  giro.onpointerout = () => { encima = false; };
  // con teclado, la tarjeta enfocada pasa al frente
  giro.onfocusin = e => { const i = tarjetas.indexOf(e.target); if (i >= 0 && e.target.matches(":focus-visible")) angulo = -i / tarjetas.length * Math.PI * 2; };

  function cuadro(t) {
    if (antes && !cont.isConnected) return;
    if (!quieto && !encima && x0 === null && !giro.matches(":focus-within")) angulo += Math.min(50, t - antes) / 7000;
    antes = t;
    const radio = Math.min(380, cont.clientWidth * 0.36);
    tarjetas.forEach((b, i) => {
      const a = i / tarjetas.length * Math.PI * 2 + angulo, z = Math.cos(a);
      b.style.transform = `translate3d(${Math.sin(a) * radio}px,${z * 26}px,${z * 220}px) rotateY(${Math.sin(a) * -26}deg)`;
      b.style.opacity = 0.35 + 0.65 * (z + 1) / 2;
      b.style.zIndex = z > 0 ? 2 : 0;
    });
    centro.style.zIndex = 1;
    requestAnimationFrame(cuadro);
  }
  requestAnimationFrame(cuadro);
}
