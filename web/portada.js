// Movimiento de la portada, ligado al desplazamiento. Sin librerías.
//  · .tunel: al bajar se atraviesan arcos y cambia la frase.
//  · .recorrido: al bajar, las etapas avanzan de lado (en celular o con movimiento reducido se deslizan con el dedo).
//  · .cinta: dos renglones que corren en sentidos opuestos.
export function animarPortada(raiz) {
  const sec = raiz.querySelector(".recorrido"), pista = sec.querySelector(".pista"), barra = sec.querySelector(".hecho");
  const etapas = [...pista.children], cintas = [...raiz.querySelectorAll(".cinta > div")];
  const quieto = matchMedia("(prefers-reduced-motion:reduce)");
  const fijo = matchMedia("(min-width:801px) and (min-height:620px) and (prefers-reduced-motion:no-preference)");
  const charla = raiz.querySelector(".charla-siv"), gotas = [...raiz.querySelectorAll(".siv")];
  const mirar = e => {
    if (quieto.matches) return;
    gotas.forEach(g => {
      const r = g.getBoundingClientRect(), dx = e.clientX - r.x - r.width / 2, dy = e.clientY - r.y - r.height / 2;
      const k = Math.min(1, Math.hypot(dx, dy) / 200) / (Math.hypot(dx, dy) || 1);
      g.style.setProperty("--ox", `${dx * k * r.width * 0.07}px`);
      g.style.setProperty("--oy", `${dy * k * r.height * 0.07}px`);
    });
  };
  const acota = v => Math.min(1, Math.max(0, v));
  const tunel = raiz.querySelector(".tunel"), arcos = tunel.querySelector(".arcos"), aro = tunel.querySelector(".aro");
  const dicho = [tunel.querySelector(".dicho b"), tunel.querySelector(".dicho span")];
  const DICHOS = [[dicho[0].textContent, dicho[1].textContent],
    ["Una grieta.", "Anota cuánto mide y mira si crece."],
    ["Un fierro a la vista.", "Aléjate de la zona y pide revisión."],
    ["Un bache en tu calle.", "Junta la hoja y llévala a tu municipio."],
    ["Todo queda con folio.", "Comparte el avance con un enlace."]];
  // Los arcos se dibujan en un solo lienzo: mover una docena de capas grandes trababa la página.
  const lapiz = arcos.getContext("2d");
  let dichoActual = 0, ultimo = -1;
  function hondura() {
    const caja = tunel.getBoundingClientRect();
    if (caja.bottom < 0 || caja.top > innerHeight) return;     // fuera de la vista no se gasta nada
    const p = quieto.matches ? 0 : acota(-caja.top / (tunel.offsetHeight - innerHeight || 1));
    const ancho = arcos.clientWidth, alto = arcos.clientHeight;
    if (ancho < 40 || !alto) return;                          // oculta o sin medir todavía
    if (arcos.width !== ancho || arcos.height !== alto) { arcos.width = ancho; arcos.height = alto; ultimo = -1; }
    if (p === ultimo) return;
    ultimo = p;
    lapiz.clearRect(0, 0, ancho, alto);
    lapiz.strokeStyle = "#dfe8ef";
    const base = Math.min(ancho * 0.92, 760) / 2;
    const lejos = Array.from({ length: 14 }, (_, i) => ((i * 260 + p * 2600) % 3640) - 3000).sort((a, b) => a - b);
    for (const z of lejos) {
      const k = 700 / (700 - z), alfa = acota((z + 3000) / 900) * acota((560 - z) / 300);
      if (!alfa) continue;
      lapiz.globalAlpha = alfa;
      lapiz.lineWidth = 30 * k;
      lapiz.beginPath();
      lapiz.arc(ancho / 2, alto / 2, (base - 15) * k, 0, Math.PI * 2);
      lapiz.stroke();
    }
    aro.style.transform = `rotateY(${p * 720}deg) rotateX(${18 + p * 24}deg)`;
    const n = Math.min(DICHOS.length - 1, Math.floor(p * DICHOS.length));
    if (n !== dichoActual) { dichoActual = n; dicho[0].textContent = DICHOS[n][0]; dicho[1].textContent = DICHOS[n][1]; }
  }
  let pendiente = false, sobra = 0;

  function medir() {
    sec.classList.toggle("fijo", fijo.matches);
    pista.style.transform = "";
    sobra = fijo.matches ? Math.max(0, pista.scrollWidth - pista.parentElement.clientWidth) : 0;
    sec.style.height = fijo.matches ? `${innerHeight + sobra}px` : "";
    pintar();
  }
  function pintar() {
    pendiente = false;
    hondura();
    let avance;
    if (fijo.matches) {
      avance = acota(-sec.getBoundingClientRect().top / (sobra || 1));
      pista.style.transform = `translate3d(${-avance * sobra}px,0,0)`;
    } else {
      avance = acota(pista.parentElement.scrollLeft / (pista.parentElement.scrollWidth - pista.parentElement.clientWidth || 1));
    }
    barra.style.transform = `scaleX(${Math.max(0.04, avance)})`;
    etapas.forEach(e => {
      const r = e.getBoundingClientRect();
      if (r.left < innerWidth * 0.82 && r.top < innerHeight * 0.8 && r.right > 0) e.classList.add("vista");
    });
    const r0 = charla.getBoundingClientRect();
    if (r0.top < innerHeight * 0.7) charla.classList.add("vista");
    if (!quieto.matches) cintas.forEach((c, i) => {
      const r = c.parentElement.getBoundingClientRect(), p = acota((innerHeight - r.top) / (innerHeight + r.height));
      const largo = Math.max(0, c.scrollWidth - c.parentElement.clientWidth);
      c.style.transform = `translate3d(${-(i % 2 ? 1 - p : p) * largo}px,0,0)`;
    });
  }
  const pedir = () => {
    if (!raiz.isConnected) return soltar();
    if (!pendiente) { pendiente = true; requestAnimationFrame(pintar); }
  };
  const remedir = () => (raiz.isConnected ? medir() : soltar());
  function soltar() {
    removeEventListener("scroll", pedir);
    removeEventListener("resize", remedir);
    removeEventListener("pointermove", mirar);
  }
  addEventListener("scroll", pedir, { passive: true });
  addEventListener("resize", remedir);
  addEventListener("pointermove", mirar, { passive: true });
  pista.parentElement.addEventListener("scroll", pedir, { passive: true });
  requestAnimationFrame(medir);
}
