// Tres edificios y una calle que se escanean y marcan daños. Es decorativo: sin WebGL o sin red, desaparece.
export async function montar(cont) {
  try {
    const T = await import("https://unpkg.com/three@0.160.0/build/three.module.js");
    const r = new T.WebGLRenderer({ antialias: true, alpha: true });
    r.setPixelRatio(Math.min(devicePixelRatio, 2));
    r.shadowMap.enabled = true;
    const estado = Object.assign(document.createElement("span"), { className: "estado3d" });
    const ficha = Object.assign(document.createElement("div"), { className: "ficha3d", hidden: true });
    cont.replaceChildren(r.domElement, estado, ficha);

    const escena = new T.Scene(), camara = new T.PerspectiveCamera(34, 1, 0.1, 100), mundo = new T.Group();
    const sol = new T.DirectionalLight(0xffffff, 1.8);
    sol.position.set(6, 10, 4);
    sol.castShadow = true;
    sol.shadow.mapSize.set(1024, 1024);
    Object.assign(sol.shadow.camera, { left: -8, right: 8, top: 8, bottom: -8 });
    escena.add(mundo, sol, new T.HemisphereLight(0xfff8ee, 0x6d675f, 1.9));

    const crece = [];
    const caja = (w, h, d, color, x, y, z, retraso) => {
      const m = new T.Mesh(new T.BoxGeometry(w, h, d), new T.MeshStandardMaterial({ color, roughness: 0.7 }));
      m.position.set(x, y, z);
      m.castShadow = m.receiveShadow = true;
      mundo.add(m);
      if (retraso !== undefined) crece.push({ m, y, retraso });
    };
    caja(11, 0.25, 9, 0xe5e4e2, 0, -0.13, 0);
    caja(11, 0.03, 1.9, 0x4a4d50, 0, 0.02, 3);
    for (let x = -4.8; x < 5; x += 1.3) caja(0.6, 0.01, 0.09, 0xffffff, x, 0.05, 3);
    for (const [x, z, pisos, ancho, base, r0] of [[-2.6, -1, 4, 2.6, 0xfaf9f6, 0], [0.6, -1.4, 6, 2.2, 0xc85a32, 0.25], [3.6, -0.6, 3, 2.3, 0xfaf9f6, 0.5]]) {
      for (let p = 0; p < pisos; p++) {
        caja(ancho, 0.7, 2.1, base, x, 0.36 + p * 0.85, z, r0 + p * 0.09);
        caja(ancho + 0.25, 0.14, 2.35, p === pisos - 1 ? 0xc59b27 : 0x565c63, x, 0.78 + p * 0.85, z, r0 + p * 0.09 + 0.04);
        for (let v = -ancho / 2 + 0.45; v < ancho / 2 - 0.2; v += 0.72) caja(0.42, 0.4, 0.05, 0x35414b, x + v, 0.38 + p * 0.85, z + 1.08, r0 + p * 0.09 + 0.06);
      }
    }
    for (const x of [-4.8, -1, 2.1, 4.9]) {
      caja(0.14, 0.55, 0.14, 0x8a6a4a, x, 0.27, 1.5, 0.7);
      const copa = new T.Mesh(new T.IcosahedronGeometry(0.42, 0), new T.MeshStandardMaterial({ color: 0x6f7f5a, flatShading: true }));
      copa.position.set(x, 0.9, 1.5);
      copa.castShadow = true;
      mundo.add(copa);
    }

    const celeste = { color: 0xe3c468, transparent: true, side: T.DoubleSide, depthWrite: false };
    const barrido = new T.Mesh(new T.PlaneGeometry(0.12, 7.5), new T.MeshBasicMaterial({ ...celeste, opacity: 0.8 }));
    const halo = new T.Mesh(new T.PlaneGeometry(9, 5.6), new T.MeshBasicMaterial({ ...celeste, opacity: 0.12 }));
    barrido.rotation.x = -Math.PI / 2;
    barrido.position.y = 0.09;
    halo.rotation.y = Math.PI / 2;
    halo.position.y = 2.8;
    mundo.add(barrido, halo);

    const DANOS = [
      [-3.2, 2.2, 0.12, 0xd92d20, "Se ve el fierro", "Urgente. Aléjate de la zona y pide revisión hoy."],
      [0.9, 3.9, -0.3, 0xe0ac1f, "Grieta", "Pronto. Mídela con una regla y vuelve a revisar en una semana."],
      [3.9, 1.1, 0.6, 0x3f8f6b, "Manchas blancas", "Puede esperar. Busca alguna filtración."],
      [1.2, 0.25, 3, 0xe0ac1f, "Bache", "Pronto. Entrega la hoja en tu municipio."],
    ];
    const pines = DANOS.map(([x, y, z, color, titulo, texto]) => {
      const g = new T.Group(), mat = new T.MeshBasicMaterial({ color, depthTest: false, transparent: true });
      const aro = new T.Mesh(new T.TorusGeometry(0.3, 0.045, 10, 36), mat), punto = new T.Mesh(new T.SphereGeometry(0.13, 18, 12), mat);
      aro.renderOrder = punto.renderOrder = 3;
      g.add(aro, punto);
      g.position.set(x, y, z);
      g.userData = { titulo, texto, aro };
      g.scale.setScalar(0);
      mundo.add(g);
      return g;
    });

    let giro = -0.45, x0 = null, movido = 0;
    const rayo = new T.Raycaster(), lienzo = r.domElement;
    lienzo.onpointerdown = e => { x0 = e.clientX; movido = 0; };
    lienzo.onpointermove = e => {
      if (x0 === null) return;
      giro += (e.clientX - x0) / 160;
      movido += Math.abs(e.clientX - x0);
      x0 = e.clientX;
    };
    lienzo.onpointerleave = () => { x0 = null; };
    lienzo.onpointerup = e => {
      x0 = null;
      if (movido > 6) return;
      const q = lienzo.getBoundingClientRect();
      rayo.setFromCamera(new T.Vector2((e.clientX - q.left) / q.width * 2 - 1, 1 - (e.clientY - q.top) / q.height * 2), camara);
      const toque = rayo.intersectObjects(pines, true)[0];
      if (!toque) return;
      const { titulo, texto } = toque.object.parent.userData;
      ficha.hidden = false;
      ficha.replaceChildren(Object.assign(document.createElement("b"), { textContent: titulo }), Object.assign(document.createElement("div"), { textContent: texto }));
    };

    const quieto = matchMedia("(prefers-reduced-motion:reduce)").matches, inicio = performance.now();
    r.setAnimationLoop(ahora => {
      if (!cont.isConnected) { r.setAnimationLoop(null); r.dispose(); return; }
      const w = cont.clientWidth, h = cont.clientHeight, t = quieto ? 9 : (ahora - inicio) / 1000;
      r.setSize(w, h, false);
      camara.aspect = w / h;
      camara.updateProjectionMatrix();
      const lejos = camara.aspect < 1.2 ? 1.45 : 1.05;
      camara.position.set(0, 7.5 * lejos, 15 * lejos);
      camara.lookAt(0, 1.6, 0);
      mundo.rotation.y = giro + (quieto ? 0 : Math.sin(t / 5) * 0.18);
      crece.forEach(({ m, y, retraso }) => {
        const k = Math.min(1, Math.max(0, (t - retraso) * 1.6)), s = 1 - (1 - k) ** 3;
        m.scale.y = Math.max(0.001, s);
        m.position.y = y * s;
      });
      const pasada = quieto ? 1 : Math.min(1, Math.max(0, (t - 1.4) / 3)), bx = -5 + (((t - 1.4) % 5) / 3) * 10;
      barrido.visible = halo.visible = !quieto && t > 1.4 && bx < 5;
      barrido.position.x = halo.position.x = bx;
      let vistos = 0;
      pines.forEach((p, i) => {
        const toca = quieto || -5 + pasada * 10 >= DANOS[i][0];
        vistos += toca;
        p.scale.setScalar(toca ? Math.min(1, p.scale.x + 0.08) : 0);
        p.userData.aro.lookAt(camara.position);
        p.userData.aro.scale.setScalar(quieto ? 1 : 1 + 0.18 * Math.sin(t * 4 + i));
      });
      estado.textContent = vistos < pines.length ? `Escaneando… ${vistos} daños` : "Ejemplo · toca un punto";
      r.render(escena, camara);
    });
  } catch {
    cont.remove();
  }
}
