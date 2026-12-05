// Cloudflare Worker: henter åpne data fra Argentinas energidepartement
// (Secretaría de Energía, SE) for fetch_argentina.py.
//
// SEs portaler avviser tilkoblinger fra datasentre, også fra GitHub Actions
// (testet desember 2026: tidsavbrudd). Workeren henter filen fra Cloudflares
// nettverk og strømmer den videre uendret.
//
//   GET https://<worker>/?url=https%3A%2F%2Fdatos.energia.gob.ar%2F…
//   Authorization: Bearer <TOKEN>
//
// Sikring: bare GET, bare med riktig token (hemmeligheten TOKEN på Workeren),
// og bare SEs egne verter — også etter videresendinger. Workeren er altså
// ingen åpen proxy. Oppsett: se README.md i samme mappe.

const ALLOWED_HOSTS = new Set([
  'datos.energia.gob.ar',             // CKAN-portalen: Capítulo IV, Adjunto IV, konsesjoner, reserver
  'www.energia.gob.ar',
  'energia.gob.ar',
  'estadisticasenergia.mecon.gob.ar', // SESCO
  'sig.energia.gob.ar',               // kartlag (ArcGIS/GeoServer)
  'apps.energia.gob.ar',
]);
const MAX_REDIRECTS = 5;

// Portalen lenker mange ressurser over http, så begge tillates
function allowed(u) {
  return (u.protocol === 'https:' || u.protocol === 'http:') && ALLOWED_HOSTS.has(u.hostname);
}

// Sammenligning som ikke avslører tokenet gjennom svartiden
function sameToken(a, b) {
  if (!a || !b || a.length !== b.length) return false;
  let d = 0;
  for (let i = 0; i < a.length; i++) d |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return d === 0;
}

export default {
  async fetch(request, env) {
    if (request.method !== 'GET') return new Response('Method not allowed\n', {status: 405});
    const auth = request.headers.get('Authorization') || '';
    if (!env.TOKEN || !sameToken(auth, `Bearer ${env.TOKEN}`)) return new Response('Forbidden\n', {status: 403});

    let target;
    try {
      target = new URL(new URL(request.url).searchParams.get('url') || '');
    } catch {
      return new Response('Missing or invalid url\n', {status: 400});
    }
    if (!allowed(target)) return new Response('Only energia.gob.ar hosts are allowed\n', {status: 403});

    // Videresendinger følges manuelt, så de ikke kan føre ut av SEs verter
    let upstream;
    try {
      for (let hop = 0; ; hop++) {
        upstream = await fetch(target.toString(), {
          headers: {'User-Agent': request.headers.get('User-Agent') || 'Mozilla/5.0 (ncs-insight data fetch)', 'Accept': '*/*'},
          redirect: 'manual',
        });
        if (upstream.status < 300 || upstream.status >= 400) break;
        const loc = upstream.headers.get('Location');
        if (!loc || hop >= MAX_REDIRECTS) return new Response('Too many or invalid redirects\n', {status: 502});
        target = new URL(loc, target);
        if (!allowed(target)) return new Response('Redirect outside energia.gob.ar\n', {status: 502});
      }
    } catch (e) {
      // Tilkoblingen feilet: SE stenger trolig ute Cloudflare også
      return new Response(`Upstream connection failed: ${e.message}\n`, {status: 504});
    }

    const headers = new Headers();
    for (const k of ['content-type', 'content-length', 'last-modified', 'etag']) {
      const v = upstream.headers.get(k);
      if (v) headers.set(k, v);
    }
    headers.set('Cache-Control', 'no-store');
    return new Response(upstream.body, {status: upstream.status, headers});
  },
};
