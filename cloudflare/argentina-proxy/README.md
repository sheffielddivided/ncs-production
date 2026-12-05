# Argentina-proxy (Cloudflare Worker)

> **Status desember 2026: virker ikke.** Testet fra GitHub Actions via
> Workeren: `datos.energia.gob.ar` og `www.energia.gob.ar` gir 522
> (Cloudflare får tidsavbrudd mot opphavsserveren),
> `estadisticasenergia.mecon.gob.ar` 523 (ikke nåbar) og
> `sig.energia.gob.ar` 403 Forbidden. SE stenger altså ute Cloudflare også.
> Workeren beholdes i tilfelle SE åpner opp; prøv testen nedenfor på nytt da.

Argentinas energidepartement (Secretaría de Energía, SE) avviser tilkoblinger
fra datasentre: både dette miljøet og GitHub Actions får tidsavbrudd mot
`datos.energia.gob.ar`, `www.energia.gob.ar` og
`estadisticasenergia.mecon.gob.ar` (testet desember 2026). Uten tilgang
mangler `argentina.html` produksjon per brønn og konsesjon (Capítulo IV),
frakkingdata (Adjunto IV), SEs konsesjonskart og reserver.

Denne Workeren henter filene fra Cloudflares nettverk og strømmer dem videre.
Den slipper bare gjennom `GET` med riktig token, og bare SEs egne verter
(listen `ALLOWED_HOSTS` i `worker.js`), også etter videresendinger. Den er
separat fra `cloudflare/anp-proxy/`, så Brasil-oppsettet ikke berøres.

SEs data på datos.energia.gob.ar er publisert under CC BY 4.0.

## Oppsett

1. Cloudflare-dashbordet → **Workers & Pages** → **Create** → **Create Worker**.
   Gi den et navn (f.eks. `argentina-proxy`) og trykk **Deploy**.
2. **Edit code**: erstatt innholdet med `worker.js` fra denne mappen og trykk
   **Deploy**.
3. **Settings** → **Variables and Secrets** → **Add**: type **Secret**, navn
   `TOKEN`, verdi = en lang tilfeldig streng (f.eks. fra
   `openssl rand -hex 32`). Lagre og deploy.
4. I GitHub: repoet → **Settings** → **Secrets and variables** → **Actions** →
   **New repository secret**:
   - `AR_PROXY` = Workerens adresse, f.eks. `https://argentina-proxy.<konto>.workers.dev`
   - `AR_PROXY_TOKEN` = samme streng som `TOKEN`

## Test

```bash
curl -s -w '\n%{http_code} %{size_download}B %{time_total}s\n' \
  -H "Authorization: Bearer $TOKEN" \
  "$AR_PROXY/?url=http%3A%2F%2Fdatos.energia.gob.ar%2Fapi%2F3%2Faction%2Fpackage_list" | tail -c 400
```

- `200` og en JSON-liste med datasett: SE slipper Cloudflare inn.
- `403 Forbidden`: feil token.
- `504 Upstream connection failed` eller `522`/`524`: SE stenger ute
  Cloudflare også. Da er reserven å hente filene fra en vanlig
  internettilkobling (egen maskin) og legge dem i `data/argentina-raw/`.

Gratisplanen holder: en kjøring er noen titalls forespørsler.
