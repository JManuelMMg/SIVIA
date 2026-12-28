// Edificio y calle en 3D con tres daños señalados. Es decorativo: si no hay WebGL o red, no pasa nada.
export async function montar(cont) {
  try {
    const T = await import("https://unpkg.com/three@0.160.0/build/three.module.js");
    const r = new T.WebGLRenderer({ antialias: true, alpha: true });
    r.setPixelRatio(Math.min(devicePixelRatio, 2));
    cont.replaceChildren(r.domElement);
    const escena = new T.Scene(), camara = new T.PerspectiveCamera(32, 1, 0.1, 100), grupo = new T.Group();
    camara.position.set(9, 6.5, 11);
    camara.lookAt(0, 1.6, 0);
    escena.add(grupo, new T.HemisphereLight(0xffffff, 0x8894a6, 2.2));
    const sol = new T.DirectionalLight(0xffffff, 1.2);
    sol.position.set(4, 8, 5);
    escena.add(sol);
    const caja = (w, h, d, color, x, y, z) => {
      const m = new T.Mesh(new T.BoxGeometry(w, h, d), new T.MeshStandardMaterial({ color }));
      m.position.set(x, y, z);
      grupo.add(m);
      return m;
    };
    caja(7.4, 0.2, 7.4, 0xdfe4ea, 0, -0.1, 0);
    caja(7.4, 0.02, 1.8, 0x6b7380, 0, 0.02, 2.7);
    for (let x = -3; x <= 3; x += 1.2) caja(0.5, 0.01, 0.08, 0xffffff, x, 0.04, 2.7);
    for (let p = 0; p < 4; p++) {
      caja(3.6, 0.14, 2.8, 0x1f4e79, -0.4, 1 + p, -0.8);
      caja(3.3, 0.86, 2.5, 0xf7f9fb, -0.4, 0.5 + p, -0.8);
      for (let v = -1; v <= 1; v++) caja(0.55, 0.45, 0.05, 0x8fb3d4, -0.4 + v, 0.5 + p, 0.48);
    }
    const marcas = [[-1.6, 2.4, 0.55, 0xb42318], [0.8, 1.2, 0.55, 0xd08a12], [1.8, 0.15, 2.6, 0xd08a12]].map(([x, y, z, c]) => {
      const m = new T.Mesh(new T.TorusGeometry(0.34, 0.05, 10, 32), new T.MeshBasicMaterial({ color: c, depthTest: false }));
      m.position.set(x, y, z);
      m.renderOrder = 2;
      grupo.add(m);
      return m;
    });
    const quieto = matchMedia("(prefers-reduced-motion:reduce)").matches;
    let giro = -0.15, arrastre = null;
    r.domElement.onpointerdown = e => { arrastre = e.clientX; };
    r.domElement.onpointermove = e => { if (arrastre !== null) { giro += (e.clientX - arrastre) / 150; arrastre = e.clientX; } };
    r.domElement.onpointerup = r.domElement.onpointerleave = () => { arrastre = null; };
    const pinta = t => {
      if (!cont.isConnected) { r.setAnimationLoop(null); r.dispose(); return; }
      const w = cont.clientWidth, h = cont.clientHeight;
      r.setSize(w, h, false);
      camara.aspect = w / h;
      camara.updateProjectionMatrix();
      grupo.rotation.y = giro + (quieto ? 0 : Math.sin(t / 4000) * 0.35);
      marcas.forEach((m, i) => { m.lookAt(camara.position); m.scale.setScalar(quieto ? 1 : 1 + 0.12 * Math.sin(t / 350 + i * 2)); });
      r.render(escena, camara);
    };
    r.setAnimationLoop(pinta);
  } catch {
    cont.remove();
  }
}
