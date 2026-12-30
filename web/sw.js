// Permite instalar SIVIA y abrirla sin conexión. Solo guarda la página: nunca datos (/api) ni fotos (/archivos).
const CAJA = "sivia-1";
const PAGINA = ["/", "/app.js", "/guia.js", "/portada.js", "/muestras.js", "/orbita.js", "/medidor.js", "/estilo.css", "/icono.png", "/logo.png"];

self.addEventListener("install", e => e.waitUntil(caches.open(CAJA).then(c => c.addAll(PAGINA)).then(() => self.skipWaiting())));
self.addEventListener("activate", e => e.waitUntil(
  caches.keys().then(todas => Promise.all(todas.filter(n => n !== CAJA).map(n => caches.delete(n)))).then(() => self.clients.claim())));
// Primero la red, para no quedarse con una versión vieja; la copia es solo para cuando no hay señal.
self.addEventListener("fetch", e => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin || !PAGINA.includes(url.pathname)) return;
  e.respondWith(fetch(e.request).then(r => {
    if (r.ok) { const copia = r.clone(); e.waitUntil(caches.open(CAJA).then(c => c.put(url.pathname, copia))); }
    return r;
  }).catch(() => caches.match(url.pathname)));
});
