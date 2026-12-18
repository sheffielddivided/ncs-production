# SOLUTION-CONTEXT — NCS Insight (Norge)

Teknisk referansedokument skrevet for å kunne slå denne løsningen sammen med
søsterløsninger for andre land. Målet er at datainnsamlingen kan reimplementeres
og datamodellen forstås uten å lese kildekoden.

Alt nedenfor er verifisert mot kildekoden og mot live-APIet 2026-09-14, og
oppdatert fortløpende etter hvert som hub- og reservedimensjonen kom til.
Påstander som ikke lot seg verifisere er markert med **USIKKER:**.

Dokumentert tilstand: `main` etter PR #36. **Samtlige 197
linjereferanser er etterkontrollert maskinelt mot kilden 2026-10-16** — hver
peker på en ikke-tom blokk som inneholder det dokumentet beskriver. Endres
`index.html`, forskyver de seg igjen; referansen til et navngitt symbol er
derfor mer varig enn linjenummeret ved siden av.
NVE-appen som tidligere lå her som `nve.html` er flyttet til et eget repo
(`sheffielddivided/nve`) og er ikke en del av denne løsningen.

---

## 1. Oversikt

**Land:** Norge — norsk kontinentalsokkel (Norwegian Continental Shelf, NCS).

**Myndighet/kilde:** Sokkeldirektoratet (Sodir, engelsk: Norwegian Offshore
Directorate; het tidligere Oljedirektoratet / NPD). All data hentes fra Sodirs
åpne ArcGIS-tjeneste **FactMaps**, som er maskinlesbar speiling av FactPages.

- API-rot: `https://factmaps.sodir.no/api/rest/services/DataService/Data/FeatureServer`
  (`fetch_sodir.py:27`, `index.html:375`)
- Menneskelesbar kilde: `https://factpages.sodir.no`

**Hva løsningen gjør:** Én mobiloptimalisert enkeltsides webapp som viser
produksjonshistorikk på norsk sokkel som stablede søylediagram i **boe/dag**.
Brukeren velger *hub*, *felt*, *funn* eller *selskap*, og en periodeoppløsning
(månedlig / kvartalsvis / årlig). For hub og felt finnes i tillegg en
reservevisning i **mill fat o.e.** som har sin egen årsakse og ignorerer
periodevelgeren, og både felt og funn har en profilvisning som samler alt
Sodir har om den enkelte forekomsten. Data kan lastes ned som Excel.

**Arkitektur i to deler:**

1. **Innsamling** — en Python-jobb (`fetch_sodir.py`) kjører daglig i GitHub
   Actions, henter 16 datasett fra Sodir og committer dem som kompakte
   JSON-filer under `data/` i selve repoet.
2. **Presentasjon** — `index.html` er en helt statisk fil som leser disse
   JSON-filene ved oppstart. Finnes de ikke, faller appen tilbake til å kalle
   Sodir-APIet direkte fra nettleseren (`index.html:819-841`, `837-845`, `903-909`).

Det finnes **ingen backend, ingen database og ingen byggesteg**. Repoet *er*
deployet.

---

## 2. Teknologistack

| Lag | Teknologi | Referanse |
|---|---|---|
| Frontend | Vanilla JS/HTML/CSS i én fil, ingen rammeverk, ingen bundler | `index.html` (3403 linjer, 169 KB) |
| Grafer | Chart.js 4.4.1 via cdnjs | `index.html:11` |
| Excel-eksport | ExcelJS 4.3.0 via cdnjs | `index.html:12` |
| Hub-seeding | `seed_hubs.py` — engangsscript, **ikke** i daglig pipeline |
| Kystlinje | `make_coastline.py` — engangsscript, **ikke** i daglig pipeline |
| Innsamling | Python 3.12 + `requests` (eneste avhengighet) | `fetch_sodir.py:25`, workflow linje 28, 31 |
| Lagring | Statiske JSON-filer i git under `data/` | `fetch_sodir.py:44` |
| Hosting | energy.kbak.no (Servetheworld, Apache/Plesk) henter `main` via Plesks Git-utvidelse; GitHub Pages er slått av | `.htaccess`, README «Publisering» |
| CI/scheduler | GitHub Actions | `.github/workflows/update-sodir-data.yml` |

**Ingen database.** Ingen `package.json`, `requirements.txt`, lockfil,
testsuite eller linter finnes i repoet.

### Kjøre lokalt

```bash
# Innsamling (skriver/oppdaterer data/)
pip install requests
python fetch_sodir.py

# Frontend — må serveres over HTTP, ikke åpnes som file://,
# fordi den fetcher data/*.json med relativ sti (index.html:301, 221)
python3 -m http.server 8000
# -> http://localhost:8000/index.html
```

### Deploy

Push til `main` publiseres automatisk på energy.kbak.no: en webhook i GitHub
får Plesks Git-utvidelse til å hente repoet til `httpdocs`. `.htaccess` sperrer
skript, workflows og rådata. Datafilene oppdateres av workflowene, som
committer direkte til `main`, og når siden samme vei.

---

## 3. Datakilder

Alle datasettene kommer fra samme ArcGIS FeatureServer. **Ingen autentisering,
ingen API-nøkkel, ingen rate limiting observert.**

| Lag-ID | Navn i tjenesten | Type | Rader (2026-09-14) | Brukes til |
|---|---|---|---|---|
| 7100 | `field` | Feature Layer (polygon) | 142 | Feltliste (id + navn) |
| 7300 | `profiles` | Table | 32 220 | Produksjonstall |
| 7108 | `field_licensee_hst` | Table | 10 090 | Eierandeler over tid |
| 7114 | `field_reserves_company` | Table | 417 | Reserver per selskap |
| 7113 | `field_reserves` | Table | 2 333 | Reserver per felt per år (2004→) |
| 7000 | `discovery` | Feature Layer (polygon) | 649 | Funn: navn, status, funnår, eier, operatør — og omriss til funnprofilen |
| 7001 | `discovery_description` | Table | 18 | Sodirs funnbeskrivelser (9 på engelsk) |
| 7008 | `discovery_reserves` | Table | 105 | Ressursanslag per funn |
| 3007 | `licence_licensee_hst` | Table | 33 321 | Eierandeler i utvinningstillatelser |
| 3304 | `bsns_arr_area_licensee_hst` | Table | 5 617 | Eierandeler i forretningsavtaleområder (gjeldende i `licence_licensees.json`, hele historikken i `baa.json`) |
| 3300 | `bsns_arr_area` | Feature Layer | 79 | Forretningsavtaleområdene (BAA) — type, godkjent, gyldighet, operatør (`baa.json`) |
| 3302 | `bsns_arr_area_operator` | Table | 56 | BAA-operatører over tid (`baa.json`) |
| 3305 | `bsns_arr_area_transfer_hst` | Table | 2 185 | BAA-overdragelser, FROM/TO-rader (`baa.json`) |
| 6000 | `facility` | Feature Layer (punkt) | 798 på felt | Innretninger — type, funksjoner, fase, posisjon |
| 3000 | `licence` | Feature Layer (polygon) | 540 aktive | Utvinningstillatelser — område, fase, gyldighet, operatør |
| 1200 | `company` | Table | 1 039 | Selskapsfakta — konsern, orgnr., nasjonalitet, roller |

Lag-ID-ene er hardkodet to steder: `fetch_sodir.py:29-41` og `index.html:411-419`.

**Lag 7113 er en tidsserie, ikke et øyeblikksbilde.** `fldVersion` er årstallet
estimatet gjelder for, og tabellen inneholder én rad per felt per årgang tilbake
til 2004. 144 felt er dekket; 111 av dem har minst ti årganger og 66 har hele
serien. Dette er den eneste kilden i APIet med historikk for *estimater* —
lag 7114 har kun siste vurdering.

**Reserver før 2004** kommer fra Sodirs ressursregnskap 1980–2003 (Excel, lagt
for hånd i `data/reserves-raw/`, siden sodir.no avviser automatiske
nedlastinger). `build_reserves_hist.py` (engangsscript, krever `xlrd`) leser
opprinnelig utvinnbart per felt, kobler navnene til dagens felt (sammenslåtte
forekomster som Rimfaks, Loke og Borg legges til feltet de i dag hører til),
kontrollerer 2004-filen mot lag 7113 (alle 66 felt innenfor 1 %) og skriver
`data/reserves_field_hist.json`. 1975-regnskapet er utelatt med vilje
(foreløpig grensedragning for Frigg og Statfjord, olje i tonn og gass i Nm³).
Appen regner gjenværende som opprinnelig utvinnbart minus kumulativ produksjon
og fyller år uten regnskap (1981–84, 1986–89, 1996) med forrige anslag
(`buildLongReserves`). Den lange serien brukes alltid i reservegrafene per felt
og hub, i NCS → Fields → Reserve change og i NCS → Reserves. NCS → Reserves viser
bare årene med regnskap (hullårene står tomme, `ncsReserveAccountYears`), fordi
videreførte anslag på sokkelnivå ville gitt et kunstig hopp når felt med PUD i
hullet (Troll, Oseberg, Snorre, Heidrun i 1986–89) dukker opp i 1990, og merker
omklassifiseringen av Troll- og Visund-gassen i 2001. Summen før 2004 dekker
bare felt; Sodirs egne totaler tar også med funn besluttet utbygd uten godkjent
PUD (om lag 9 % mer i 2003). NCS → Replacement og øvrige visninger bruker bare
lag 7113. `norskpetroleum-original-reserves-per-field.xlsx`
i samme mappe er siste anslag (identisk med årgang 2025) og brukes ikke.

**Format:** ArcGIS REST JSON (`f=json`). Svar har formen
`{"features":[{"attributes":{...}}, ...]}`. `maxRecordCount` er 2000 på alle fire
lag — derfor er sidestørrelsen satt til nøyaktig 2000 (`fetch_sodir.py:45`).

**Oppdateringsfrekvens:** Sodir publiserer produksjonstall **månedlig**.
Innsamlingsjobben kjører likevel daglig (se §4). Verifisert: datafilene i repoet
var uendret fra 2026-08-31 til 2026-09-14 — en ny kjøring 2026-09-14 ga
byte-identisk resultat for samtlige datasett.

**Hvordan endringer oppdages:** Løsningen henter **alt** på nytt hver gang og
sammenligner den serialiserte JSON-teksten mot fila på disk
(`fetch_sodir.py:522-537`). Det finnes ingen inkrementell henting.

> **Merk for reimplementasjon:** Kilden *har* tidsstempler for endring som denne
> løsningen ikke bruker: `fldDateUpdated` og `fldDateUpdatedMax` (lag 7100),
> `fldLicenseeDateUpdated` (lag 7108), `cmpDateOffResEstDisplay` (lag 7114),
> `fldDateOffResEstDisplay` (lag 7113).
> En inkrementell strategi er mulig, men er altså ikke implementert her.

### Stabilitet i kilden

- **Kolonnenavn er stabile, men stygge.** Sodir har en egen skrivefeil i
  skjemaet: `fldCurrentActivitySatus` (mangler «t» i «Status»), lag 7100. Den har
  ligget der lenge og bør antas å forbli.
- **Etatsnavn har endret seg** (Oljedirektoratet/NPD → Sokkeldirektoratet/Sodir).
  Prefiksen `npd` lever videre i kolonnenavn som `fldNpdidField`,
  `prfNpdidInformationCarrier`, `cmpNpdidCompany`. Gamle domener som
  `factpages.npd.no` er faset ut.
- **Selskapsnavn endres ved fusjoner/omorganiseringer.** Siden løsningen
  identifiserer selskaper på *navnestreng* (se §5), gir dette reell risiko.
- **USIKKER:** Jeg har ikke kunnet fastslå Sodirs formelle SLA, versjonerings-
  eller varslingspraksis for skjemaendringer. Lagnumrene (7100/7300/…) er
  interne ArcGIS-indekser og har ingen dokumentert garanti for stabilitet.

---

## 4. Innsamlingsprosess

### Trigger

`.github/workflows/update-sodir-data.yml`:

- **Schedule:** `cron: '15 4 * * *'` — 04:15 UTC daglig (linje 7)
- **Manuelt:** `workflow_dispatch` (linje 8)
- `permissions: contents: write` (linje 11-12) — nødvendig for å pushe
- `concurrency: group: sodir-data, cancel-in-progress: false` (linje 14-16)
- `timeout-minutes: 30` (linje 21)

> GitHubs cron-scheduler er «best effort» og kan forsinkes betydelig ved høy
> last. Siden dataene endres månedlig, er det uproblematisk her.

### Stegene

1. **Checkout + Python 3.12 + `pip install requests`** (workflow linje 24-31).
2. **`python fetch_sodir.py`** (linje 34). For hvert av de 16 datasettene
   (`fetch_sodir.py:604-619`), i rekkefølge felt → produksjon → lisensiærer →
   reserver → reserver per felt → funn → funnressurser → funnbeskrivelser →
   funnomriss → lisensandeler → feltfakta → feltbeskrivelser → feltomriss →
   innretninger → utvinningstillatelser → selskaper:
   - **Tell rader:** `returnCountOnly=true` (`fetch_sodir.py:86-90`).
   - **Finn sorteringsnøkkel:** hent lagets `objectIdField` (`fetch_sodir.py:72-83`).
     Dette er viktig — uten stabil sortering kan offset-basert paginering hoppe
     over eller duplisere rader. Feiler dette, fortsetter jobben *usortert* med
     en advarsel (linje 70-72).
   - **Paginer sekvensielt** i sider à 2000 med `resultOffset` og
     `orderByFields=<oid> ASC`, `returnGeometry=false` (`fetch_sodir.py:99-119`).
   - **Transformér** til kompakt form (`build_*`-funksjonene, se §5).
   - **Skriv kun ved endring** (`fetch_sodir.py:522-537`).
3. **Commit kun ved endring** (workflow linje 41-45): `git diff --staged --quiet`
   avgjør om det lages en commit. De fleste dagene blir dette en no-op.
4. **`meta.json` skrives bare hvis minst ett annet datasett endret seg**
   (`fetch_sodir.py:571-575`). Dette er bevisst: `meta.json` inneholder dagens
   dato, og ville ellers tvunget fram en commit hver eneste dag og dermed
   ødelagt no-op-egenskapen.

### Idempotens

**Ja, verifisert.** To kjøringer etter hverandre mot live kilde:
kjøring 1 skrev alle filer, kjøring 2 rapporterte «uendret» for alle og
skrev ingenting. Utdata er deterministisk fordi:

- radene sorteres eksplisitt før serialisering — hver `build_*` avslutter med
  en `out.sort` eller `sorted()` (`fetch_sodir.py:152`, `202`, `214`, `285`,
  `306`, `330`, `354`, `394`, `412`, `482`, `518`)
- JSON skrives med `sort_keys=True` og faste separatorer (`fetch_sodir.py:220`)
- flyttall rundes til 6 desimaler (`fetch_sodir.py:128`)

Sorteringen av lisensiærer må håndtere `None` eksplisitt, siden `None` ikke kan
sammenlignes med `int` i Python 3 (`fetch_sodir.py:201`).

### Feilhåndtering

- **HTTP-nivå:** 4 forsøk med eksponentiell backoff 2/4/8 s, timeout 120 s per
  request (`fetch_sodir.py:44-46`, `41-58`). ArcGIS returnerer feil som HTTP 200
  med `{"error": ...}` i kroppen — dette fanges eksplisitt (linje 49-50).
- **Datasettnivå:** Feiler ett datasett etter alle retries, **avbrytes hele
  jobben med exit 1 uten å skrive noe** (`fetch_sodir.py:563-568`). Repoet
  beholder da forrige gyldige datasett, og appen fortsetter på gamle tall.
  Konsekvensen er at datasettene alltid er innbyrdes konsistente — men også at
  én vedvarende feil fryser *alle* datasett.
- **Frontend:** Feiler henting av en `data/*.json`, returnerer `fetchBundle`
  `null` (`index.html:400-406`), og hver lastefunksjon faller gjennom til
  live-API-kall mot Sodir.

### Historiske korreksjoner

Sodir retter historiske tall i ettertid (vanlig i produksjonsstatistikk).
Løsningen håndterer dette **implisitt og korrekt**: siden hele datasettet hentes
på nytt hver dag og erstattes i sin helhet, plukkes enhver retting opp
automatisk ved neste kjøring. Det finnes ingen append-only-logikk, ingen
versjonering av tidligere verdier, og ingen sporing av *hva* som ble rettet —
git-historikken på `data/`-filene er det eneste revisjonssporet.

---

## 5. Datamodell

Fem filer under `data/`. Alle skrives som minifisert JSON med sorterte nøkler.
Alle bruker **kolonneorienterte array-rader**, ikke objekter per rad, for å
spare plass.

### `data/fields.json` — feltkatalog

```json
{"columns":["id","name"],"rows":[[23395946,"AASTA HANSTEEN"],[43437,"ALBUSKJELL"]]}
```

| Kolonne | Type | Kilde | Beskrivelse |
|---|---|---|---|
| `id` | int | `fldNpdidField` | Sodirs permanente felt-ID |
| `name` | string | `fldName` | Feltnavn, versalt |

142 rader. Sortert på navn (`fetch_sodir.py:151`).
Bygges av `fetch_sodir.py:143-152`.

### `data/production.json` — produksjonstall

```json
{"columns":["year","month","oil","gas","oe","water"],
 "fields":{"26376286":[[2026,5,3.16927,0.109115,3.33904,1.6872], ...]}}
```

Nøkkelen i `fields` er carrier-ID som **streng** (`fetch_sodir.py:167`).
Hver rad er et array i rekkefølgen gitt av `columns`:

| Pos | Kolonne | Type | Kilde | Enhet |
|---|---|---|---|---|
| 0 | `year` | int | `prfYear` | — |
| 1 | `month` | int | `prfMonth` | 1–12, **eller 0 for årssum** |
| 2 | `oil` | float | `prfPrdOilNetMillSm3` | mill Sm³ |
| 3 | `gas` | float | `prfPrdGasNetBillSm3` | mrd Sm³ |
| 4 | `oe` | float | `prfPrdOeNetMillSm3` | mill Sm³ o.e. |
| 5 | `water` | float | `prfPrdProducedWaterInFieldMillS` | mill Sm³ |

Radene sorteres på `(year, month)` per carrier (`fetch_sodir.py:176`).
Bygges av `fetch_sodir.py:155-180`.

**Produsert vann:** FactMaps-APIet (lag 7300) har siden høsten 2026 levert
null i `prfPrdProducedWaterInFieldMillS` for alle rader, mens FactPages har
tallene. Når ingen rad har vann, henter `water_from_factpages()` kolonnen fra
FactPages-tabellen `field_production_monthly` (CSV, `prfPrdProducedWaterInFieldMillSm3`,
5 desimaler). Månedsverdier byttes bare der forrige `production.json` mangler
verdien eller avviker mer enn avrundingen (1e-5); årsraden regnes da som summen
av månedene, ellers beholdes forrige årsverdi. Kan tabellen ikke hentes, beholdes
forrige vannkolonne (`keep_previous_water()`), som før.

> **`month = 0` er ikke en måned — det er årssummen.** Kilden leverer både
> månedsrader og en aggregert årsrad per år i samme tabell. Koden skiller dem i
> `isValidRow` (`index.html:791-793`). Blander man dem, dobbelttelles alt.

### `data/shipping.json` — tankskip som laster på felt (Field / Hub → Shipping)

Bygges av `fetch_shipping.py` for feltene i `data/shipping_fields.json`
(`{"fields": [{"name": "SKARV", "radiusKm": 3}]}`, feltnavn som i Sodir;
foreløpig FPSO- og lastefeltene Skarv, Alvheim, Norne, Åsgard, Balder (med
Jotun FPSO), Goliat, Johan Castberg, Njord og Heidrun; Kristin er tatt ut, det hadde ingen egne anløp og ligger i Åsgard-huben). Bare tankskip
(skytteltankere) er med; andre skip hentes i boksen, men lagres ikke.
Kilde: Kystverkets Kystdatahuset, åpne endepunkter uten innlogging:
`ais/positions/within-bbox-time` (alle posisjoner i en boks som dekker
feltets innretninger med radius + 1 km, `minSpeed: -1` så skip som ligger
stille er med; foreløpig bare data fra 2026-01-01; API-et kan ikke filtrere
på skipstype), `ais/positions/for-mmsis-time` (skipets spor sju dager før og
etter anløpet) og `ais/static-messages` (navn, type, lengde; går bare til
starten av inneværende måned). `martraf-tracks/*` krever innlogging og brukes
ikke.

- **Innretninger:** feltets innretninger i drift med lastefunksjon i Sodirs data (`OFFLOADING` i funksjonene, eller typen LOADING SYSTEM), ellers innretningene på overflaten. Havbunnsrammer er ikke med: tankskip som venter i området, ligger ofte nær dem (Maran Wind ved Alvheim). Ilandføringer og anlegg på land (LAND/ONSHORE, f.eks. Goliats Hyggevannet) er aldri med. Jotun FPSO hører til feltet Balder i Sodirs data. Endres innretningene eller radiusen, hentes feltet på nytt (`sig` i loggen).
- **LNG fra Snøhvit (Melkøya):** Snøhvit-gassen går i rør til Hammerfest LNG på Melkøya og skipes som LNG derfra. Melkøya er ikke en innretning på feltet i Sodirs data (`fclBelongsToKind='TUF'`), så feltet har egne lastepunkter i `shipping_fields.json`: `loadPoints: [{name, lon, lat}]` erstatter innretningene (LNG-kaia, 70,6843°N 23,6012°E, der LNG-skipene ligger i AIS-sporene; radius 1,5 km, så Hammerfest havn ~3 km østover er utenfor). `minLenM` (250) tar bare med skip så lange: LNG-skipene er 285–300 m, mens tankskipene som henter LPG og kondensat på Melkøya og bunkerskip i Hammerfest er mindre. `followed_tankers` følger (spor, dypgang) bare tankskip som er lange nok for minst ett felt de er sett på. Boksen gir nesten ingen anløp her: LNG-skipene sender knapt posisjoner mens de ligger ved kaia, og går fort inn og ut av radiusen (første kjøring: 2 anløp jan–okt 2026, mot om lag 70 laster i året). Med `trackAll: true` lagres derfor alle skip som har vært innenfor radiusen i `log.fields[felt].seen` (`{mmsi: siste min}`, bare tankskip beholdes), de slås opp i skipsregisteret rett etter steg 1, og de lange nok følges i steg 1b, så anløpene finnes fra hullene i sporene (`gap_calls`). `product: "LNG"` gir `product` i `shipping.json`, kapasitet i m³ LNG (`capM3`, `capSrc`: `m3` i `tanker_specs.json`, ellers `LNG_K` (0,97) × lengde × bredde × største dypgang, kalibrert mot de åtte skipene med oppgitt kapasitet, grovt ±10 %) og ingen last fra dypgangen (`cargoBbl` er null: LNG er lett, og skipene lastes normalt fulle). Lager: to LNG-tanker à 125 000 m³ (`storage[].m3`). Frontend (`drawShipping` med `lng`): tusen m³ LNG per anløp = `capM3` × `LNG_FILL` (0,985) × fyllingsgraden, høyst lageret; linjen er Sodirs netto gass for feltet / `LNG_SM3_PER_M3` (600 Sm³ per m³ LNG, grovt). Fyllingsgraden regnes som for olje, mot gassen. LPG og kondensat er ikke med.
- **Hull i API-ets data** (`no_data_until`, `fill_box_hole`, `fill_track_hole`): de nyeste posisjonene er et rullerende vindu på om lag 30 dager, og eldre ligger i et arkiv som fylles på omtrent månedlig og kan ligge bak vinduet (14.12.2026: arkivet til 31. oktober, vinduet fra 14. november). Feltene som leses daglig, holder seg i vinduet og merker det ikke, men et felt eller spor som leses fra arkivet (nytt felt; Snøhvit), ville bli stående ved hullet og hele tiden ligge en måned bak. Når API-et svarer «no position data between A and B», hopper boksen derfor til B (rundet opp til hel time) og lagrer hullet i `log.fields[felt].holes`, og sporet (steg 1b) gjør det samme i `log.trackHoles[mmsi]` og glemmer siste posisjon før hullet, så hullet ikke blir et anløp. Hver kjøring prøver hullene på nytt. Boksen bygger oppholdene i hullet for seg og legger dem til besøkene (et opphold over kanten av hullet blir to og slås sammen som andre anløp av samme skip), og leses det bare delvis, lagres resten som hull. Sporet leses med et døgn på hver side: `gap_calls` gir anløpene i hullet (de som alt er funnet, er like og legges ikke inn igjen), og seilingsruten i `tanker_tracks.json` fylles inn mellom veipunktene før og etter hullet. Anløp ved kanten av hullet kan mangle ankomst, avgang og fra/til til arkivet har dataene (slås opp igjen hver kjøring). NB: vinduet har langt flere posisjoner enn arkivet (Melkøya: om lag 150 000 mot 3 000 per tredagersbit).
- **Lager:** `storage` per felt i `shipping_fields.json` (`[{facility, bbl, m3?, source, note?}]`) er oljelageret på lasteinnretningene, fra kilder lest 23.11.2026: Skarv FPSO 875 000, Alvheim FPSO 560 000, Åsgard A 907 000 (920 000 hos Norsk Oljemuseum), Åsgard C 868 000 (kondensat), Balder FPU 380 000, Jotun FPSO 580 000, Goliat FPSO 950 000, Johan Castberg FPSO 1,1 mill., Njord Bravo 110 000 m³ (≈ 692 000; Equinor sier 700 000), Heidrun FSU 850 000 fat. Norne FPSO 719 000 fat / 114 000 m³ (Norsk Oljemuseums feltoversikt; Equinors historieside skriver «717 000 tonnes», trolig fat). Et løft kan ikke være større enn lageret. Kontroll jan–sep 2026: med løft = min(tankskipets kapasitet, lageret) er løftene 1,1–1,3 × væskeproduksjonen i området for Alvheim, Balder, Njord og Johan Castberg, Norne 1,4 (beregnet før Norne-lageret var kjent), Goliat og Heidrun 0,8, Skarv og Åsgard 0,6. Vises i infoboksen.
- **Unntak:** `excludeShips` i `shipping_fields.json` (MMSI → grunn) tar ut lagerskip som ligger fast på feltet (Åsgard C, Njord Bravo, Heidrun FSU), som ellers ser ut som mange korte anløp når AIS-signalet faller ut, og feilklassifiserte fartøy.
- **Anløp:** et skip som har vært minst 30 minutter innenfor radiusen (standard 3 km) rundt en av innretningene, og som enten stoppet der (< 3 knop) eller var der minst 2 timer. Opphold med under 6 timers hull er ett opphold, og anløp av samme skip på samme felt med under 72 timer imellom er ett anløp (`SAME_SHIP_HOURS`): tankskipet går til side og venter, og kommer tilbake for å laste. Et skytteltankskip kan ikke laste to ganger uten å losse imellom. Anløp av samme skip på samme felt med under sju dager imellom er også ett anløp når skipet ventet til sjøs under 40 km unna (`WAIT_NEAR_KM`), eller når sporet mellom dem viser at det aldri var over 120 km fra feltet (`WAIT_FAR_KM`; det losset ikke, lastingen ble trolig avbrutt og skipet lå i le: Aurora Spirit på Norne 2.–6. januar 95 km unna inne ved kysten, Bodil Knutsen på Norne 13.–17. oktober). Sammenslåtte par lagres i `joins`, par som er sjekket og holdt adskilt i `apart`, så sporet bare slås opp én gang. Sindre Knutsen på Balder 20.–25. januar lå 149 km unna utenfor Bergen og holdes adskilt. Har sporet mellom anløpene et hull på over 12 timer der skipet var i fart før hullet (utseiling av dekningen, f.eks. vestover mot britisk sektor), vet vi ikke hvor langt det gikk, og anløpene holdes adskilt. `open` = 1 når skipet var der ved siste henting.
- **Anløp fra hull i sporene** (`gap_calls`, steg 1b): boksen gir i perioder nesten ingen posisjoner på Haltenbanken (februar 2026: Åsgard C, som ligger fast og sender hele tiden, sees bare enkelte dager; Åsgard hadde 25 anløp jan–okt mot om lag 35 som produksjonen tilsier). Sporene (`for-mmsis-time`) til alle kjente tankskip (kategori tanker i loggens skipsregister, unntatt `excludeShips`) leses fra 2026-01-01 og videre fra `log.tracks[mmsi]` (`until`, `last`), med høyst halve tidsbudsjettet. Et hull på minst `MIN_LOAD_HOURS` der posisjonen på den ene siden er under `GAP_NEAR_KM` (6 km) fra lasteinnretningene i høyst `GAP_SLOW_KNOTS` (6 knop), og den andre siden ikke er ved et annet felt, er et anløp når skipet etter gangtiden inn og ut (avstand til radiusen / farten, minst 2 knop) var der minst `MIN_LOAD_HOURS`. Lagres i `log.trackCalls[felt]` som `[mmsi, start, slutt, km, innretning]` og slås sammen med boksens anløp som vanlig (samme skip under 72 timer imellom). Eksempel: Maran Tide ved Åsgard 12.–14. februar (sporet slutter 4,6 km unna i 4 knop, kommer tilbake 44 timer senere på vei sørover). Endres et felts innretninger, leses alle sporene på nytt.
- **Ankomst / avgang** (`arrival_departure`, steg 5b, kolonnene `arrived` og `left`): boksen gir ofte bare noen få posisjoner av et opphold, så første og siste posisjon i radiusen ga anløp på 30 minutter (Torill Knutsen ved Åsgard 26. august; sporet viser at hun lå der fra 24. august). Ankomsten er siste posisjon i skipets spor utenfor radiusen før anløpet pluss gangtiden inn (eller neste posisjon i sporet om den kommer før), avgangen tilsvarende etter; fire døgn hver vei (`TIMES_DAYS`), aldri over forrige eller neste anløp av samme skip. `null` når sporet ikke er lest ennå; `start`/`end` er fortsatt boksens tider og nøkkelen for gjenbruk. `timesVersion` (1) gjør at alle slås opp på nytt når regelen endres. Frontend bruker `arrived`/`left` der de finnes.
- **Tankskip:** AIS-type 80–89, eller ukjent type (0/90) over 220 m (skytteltankerne er 250–280 m). Skip uten registrering ennå (nye denne måneden) holdes i loggen til de kan slås opp.
- **From / To:** første stopp på minst en time (< 3 knop) utenfor feltet før og etter anløpet, navngitt som havn (Kystverkets havner, kaier og ankerplasser innen 3 km; kaier får navnet på havnen de hører til), felt (Sodirs innretninger innen 3 km) eller posisjon. Bare norske havner har navn. Tomt navn = ingen stopp funnet innen sju dager (`routeDays`; før 23. november fire dager, og tomme fra den tiden slås opp på nytt); `null` = ikke slått opp ennå. Lengre vinduer hentes i biter på tre dager. «To» letes etter i ti dager etter avgang (`TO_DAYS`). Kystverkets AIS dekker bare norske farvann, så tankskip til utenlandske terminaler forlater dekningen før de stopper (Eagle Blane fra Johan Castberg: sporet slutter ved 57,4°N 4,1°E på vei sørover). Posisjonene kommer fra AIS-sporene, og et skip som ligger stille gir ingen spor, så et hull på over 12 timer er et stopp når skipet er under 5 km unna etterpå, og en utseiling av dekningen når det er langt unna eller sporet slutter i fart. Da blir «to» `['exit', posisjon, retning, farvann]` (`next_stop_or_exit`, `sea_area`: Skagerrak, North Sea, Norwegian Sea, Barents Sea), der retningen er kompassretningen de siste to timene. Et stopp etter en utseiling regnes ikke, siden det trolig er på returen. Feiler havnelista, slås ikke fra/til opp den kjøringen. `toVersion` (3) gjør at alle «to» slås opp på nytt når regelen endres.
- **Loggen** (`data/shipping_log.json`) holder ikke posisjoner, bare oppholdene per felt: `open` (`[start, slutt, nærmeste km, stoppet]`, minutter siden 1970) og `visits` (avsluttede anløp av tankskip og skip som ikke er slått opp: `[mmsi, start, slutt, km]`), `until`, og skipsregisteret for alle skip som har hatt et opphold (`ships`). Endres anløpsregelen, må feltet hentes på nytt (slett det i loggen). `--rebuild` bygger `shipping.json` fra loggen uten nett, `--reroute` slår opp From/To på nytt. Tre felt hentes samtidig (`WORKERS`), og rute-oppslagene går også tre om gangen.

- **Kapasitet** (`tanker_spec`): oppgitt dødvekt fra `data/tanker_specs.json` (IMO → `dwt`, valgfritt `m3` eller `bbl`, `source`; redigeres for hånd, foreløpig AET (Eagle Balder, Blane, Bergen), Knutsen OAS (knutsenoas.com/ship/…: Ingrid, Torill, Sindre, Hilda, Frida og Bodil Knutsen) , scheepvaartwest.be (Eagle Bergen, Maran Nansen) og Alteras «Shuttle Contract Backlog» (de sju Maran-skipene under tidligere navn, Rainbow og Aurora Spirit); alle 19 skip som er sett, har nå oppgitt dødvekt), ellers anslått som `DWT_K` (0,648) × lengde × bredde × største dypgang i AIS-registeret, kalibrert mot de ti oppgitte tallene (0,62–0,67, snitt 0,647). Kapasitet i fat = 95 % av dødvekten / 0,87 t/m³ × 6,2898. `ships[mmsi]` får `dwt`, `dwtSrc` (`stated`/`estimated`), `cap`, `beam` og `draught`. Knutsens og Marans flåtesider kunne ikke leses herfra (nettverk / 503).
- **Anslått last** (`cargo_bbl`): Kystverkets skipsregister har bare skipets største dypgang, ikke dypgangen per tur, men sanntids-AIS har den. `update-tankers.yml` kjører `fetch_shipping.py --realtime` hver tredje time og lagrer dypgang og destinasjon for de kjente tankskipene i `data/tanker_obs.json` når de endres (120 dager). Per anløp tas største dypgang av den som gjaldt ved avgang (meldt etter ankomst) og den som ble meldt innen `LADEN_HOURS` (24) etter avgang og før neste anløp; ankomst og avgang er `arrived`/`left` der de finnes. Senere meldinger brukes ikke (fra Alvheim er skipet ved Mongstad etter om lag ti timer, og dypgangen etter lossing ble før lest som en liten last: Maran Peary, Maran Tide, Maran Wind og Ingrid Knutsen i november), og heller ikke meldinger med et felt som destinasjon (`loading_dest`: Sodirs feltnavn som ord med æ/ø/å skrevet om, så NO AASGARD treffer; utenlandske lastefelt som MARINER og PENGUINS; ordene FPSO, FSO, FPU, FSU, FIELD, OF; koder som begynner på XZ, f.eks. XZBAL); lasten = 95 % av dødvekten − (største dypgang − observert dypgang) × 0,88 × lengde × bredde × 1,025, i fat. Grovt, om lag ±15 %. Finnes fra 23. november 2026. Første AIS-destinasjon etter avgang lagres som `dest`.

- **Seilingsruter** (`data/tanker_tracks.json`): sporene som leses i steg 1b lagres også forenklet per tankskip: `ships[mmsi] = {until, wp: [[min, lon, lat], …], gaps: [[fra, til], …]}`. Douglas-Peucker med `TRACK_TOL` (0,01°, lengdegrad skalert med cos(breddegrad)), posisjoner som krever over `TRACK_MAX_KNOTS` (35 kn) fra forrige tas ut, og hull på over `TRACK_GAP_MIN` (3 timer) lagres i `gaps` med endepunktene på begge sider beholdt. Ligger fila bak loggens `tracks[mmsi].until` (nytt skip, ny fil), leses den først fram dit (`read_track_file`), så fortsetter begge sammen. `--tracks` leser bare fila fram til loggen, med hele tidsbudsjettet (`SHIPPING_SECONDS`), til å fylle den første gang. Om lag 1 MB for 19 skip og ett år; lastes først når et tankskipsark åpnes.

Frontend (`drawShipping`, brukt av `drawFieldShipping` og `drawHubShipping`):
anslått løftet volum (mill. fat) per måned, én grå blokk (`SHIP_FILL`) med
hvit kant per anløp i måneden skipet dro (et skip som ligger der nå, i
inneværende måned), med Sodirs rapporterte olje for huben som magenta linje
(`SHIP_OIL`); verktøytipset viser skip, avgangsdato og om lasten er målt
fra dypgang eller anslått. Fyllingsgraden regnes også per avgangsmåned.
Tabell per tankskip og tabell over anløpene, nyeste først; «Est. cargo»
viser grafens anslag merket * der dypgang mangler. Huben samler medlemsfeltene som har data; et skip som
går fra ett medlemsfelt til et annet med under 6 timer imellom
(`SHIP_GAP_H`), er ett anløp til huben.

Tankskipsark (`openTankerSheet`): skipsnavnet i begge tabellene er en lenke
til et ark i brønnpanelet (`wdOverlay`), med skipets nøkkeltall, seilingsruter
på kart (`rigProject` / `rigBaseLayers` som riggsporet, stiplet over hull i
sporet) og turene i perioden (30 dager / 3 / 6 måneder / alt). En tur er fra
ankomsten til et lastefelt til ankomsten til neste; anløpene samles fra alle
feltene i `shipping.json` og slås sammen som i huben (`SHIP_GAP_H`). Klikk på
en tur viser den alene, zoomet inn. Avspilling som for riggene (`tkToggle`, `tkRender`, `rigPosAt`): markøren går langs turen eller hele perioden, med 6 timer – 1 uke per sekund og en tidslinje; strekningen som er seilt tegnes mørk, og markøren er blekere over hull i sporet.

Turer ut av dekningen (`tankerAway`, `awayHtml`, i «To» i begge tabellene):
når «to» er en utseiling, er turen det første hullet i skipets spor på minst
`AWAY_MIN_H` (12) timer etter avgang, slått sammen med senere hull når skipet
var under `VISIBLE_H` (36) timer innom dekningen imellom, og aldri forbi neste
anløp. Losset: dypgangen da skipet kom tilbake (siste melding i
`tanker_obs.json` innen et døgn) minst `DISCHARGE_M` (1,5 m) under dypgangen
ved avgang, ellers fordi skipet lastet igjen etterpå (et skytteltankskip kan
ikke laste to ganger uten å losse); «draught unchanged» når dypgangen er målt
og ikke endret. Hull som (nesten) alle skipene har samtidig (`tankerHoles`,
≥ 95 % av skipene, f.eks. 31. okt – 9. nov 2026), er hull i Kystverkets data:
turen vises da som «away ≤ n days». Har skipet meldt en kjent havn som
AIS-destinasjon (`PORT_XY`, koordinater for havnene i `AIS_PORT`), legges
havnen inn som et anslått veipunkt midt i det lengste hullet på turen, så
kartet og avspillingen går stiplet via havnen (blå sirkel). Adressen: `xt` = MMSI, `xv` = turens
ankomst (minutter siden 1970).

### `data/licensees.json` — eierandeler over tid

```json
{"columns":["fieldId","company","share","from","to"],
 "rows":[[43437,"Aquitaine Norge A/S",2.698,167616000000,236476800000]]}
```

| Pos | Kolonne | Type | Kilde | Beskrivelse |
|---|---|---|---|---|
| 0 | `fieldId` | int | `fldNpdidField` | Felt-ID |
| 1 | `company` | string | `cmpLongName` | Selskapsnavn (**er nøkkelen**) |
| 2 | `share` | float | `fldCompanyShare` | Eierandel i prosent |
| 3 | `from` | int\|null | `fldLicenseeFrom` | Epoch **millisekunder**, UTC |
| 4 | `to` | int\|null | `fldLicenseeTo` | Epoch millisekunder, `null` = fortsatt aktiv |

10 090 rader, 263 unike selskaper, 142 felt. 436 rader er aktive (`to = null`).
Bygges av `fetch_sodir.py:183-202`.

### `data/reserves.json` — reserver aggregert per selskap

```json
{"companies":{"Equinor Energy AS":3462.051955,"Petoro AS":2691.322247}}
```

22 selskaper. Verdien er **opprinnelig utvinnbar** oljeekvivalent i mill Sm³ o.e.,
summert over alle felt selskapet har andel i (`fetch_sodir.py:206-214`).
Brukes **kun til å sortere selskapslisten** (`index.html:1046-1055`) — aldri vist.

### `data/reserves_field.json` — reserver per felt per år

```json
{"columns":["year","fldRecoverableOil","fldRecoverableGas","fldRecoverableNGL",
            "fldRecoverableCondensate","fldRecoverableOE","fldRemainingOil",
            "fldRemainingGas","fldRemainingNGL","fldRemainingCondensate",
            "fldRemainingOE","fldInplaceOil","fldInplaceAssLiquid",
            "fldInplaceAssGas","fldInplaceFreeGas"],
 "fields":{"26376286":[[2015, ...], [2016, ...], ...]}}
```

Nøkkelen er `fldNpdidField` som streng — samme identifikator som i
`production.json`. Radene er sortert stigende på år (`fetch_sodir.py:233-254`).

**Ekte rad, Johan Sverdrup 2025:**

```json
[2025, 402.403, 11.951, 4.033, 0.0, 422.017,
       192.901,  4.893, 1.475, 0.0, 200.597,
       601.7, 0.0, 24.477, 0.0]
```

Altså: opprinnelig utvinnbart 402,403 mill Sm³ olje + 11,951 bill Sm³ gass +
4,033 mill **tonn** NGL = 422,017 mill Sm³ o.e., hvorav 200,597 gjenstår.

**Enhetene er ikke ensartede i denne tabellen.** Olje og kondensat er mill Sm³,
gass er bill Sm³, men **NGL er mill tonn — masse, ikke volum**. De fem
kolonnene i en familie kan derfor ikke summeres. `fldRecoverableOE` og
`fldRemainingOE` er Sodirs egne o.e.-summer og er den eneste trygge veien til
et sammenlignbart tall. Dette er dokumentert i koden
(`fetch_sodir.py:217-223`).

**144 felt, 2 333 rader, 187 KB.** Kun `fldRecoverableOE` og `fldRemainingOE`
brukes av frontenden i dag; de tolv andre kolonnene hentes, men vises ikke.

### `data/discoveries.json` — funn

```json
{"columns":["id","name","status","ownerKind","owner","hc","year","field",
            "operator","wellbore","area","inclIn"],
 "rows":[[43814,"1/2-1 Blane","Producing","BUSINESS ARRANGEMENT AREA",
          "BLANE UNIT","OIL",1989,"BLANE",
          "Repsol Norge AS","1/2-1","North sea",""]]}
```

Alle 649 funn, ikke bare de med ressursanslag — statusfordelingen og funnårene
er nyttige i seg selv, og fila er liten (96 KB rå / 16 KB gzip).
`owner` er navnet på utvinningstillatelsen eller forretningsavtaleområdet som
eier funnet, og `ownerKind` sier hvilken av de to.

De fire siste kolonnene kom til med funnprofilen: `operator` (`cmpLongName`),
`wellbore` (`wlbName`, funnbrønnen), `area` (`nmaName`, havområdet) og
`inclIn` (`dscResInclInDiscoveryName`, funnet ressursene eventuelt er bokført
under). De ligger sist, så eldre posisjonsbasert lesing er upåvirket.

### `data/discovery_descriptions.json` — Sodirs funnbeskrivelser

```json
{"columns":["id","heading","text"],
 "rows":[[45002,"Discovery description","7120/12-2 (Alke Sør) is a discovery in the southern Barents Sea, …"]]}
```

Lag 7001, engelsk utgave. **Bare 9 funn har tekst** (18 rader med begge
språk), mot 142 felt i lag 7102. Brukes kun av funnprofilen, som utelater
kortet når funnet mangler beskrivelse.

### `data/discovery_outlines.json` — funnomriss

```json
{"discoveries":{"105682":[[[6.3563,64.733],[6.3489,64.7332],[6.3494,64.7344]]]}}
```

Polygonene fra lag 7000, forenklet som feltomrissene (Douglas-Peucker,
0,001° ≈ 110 m, fire desimaler). **Kun de funnene som har en rad i lag 7008** —
87 av 95 — siden resten ikke vises noe sted i appen. Hele laget ville vært
324 KB mot 53 KB.

De 8 som mangler er alle fra 2024–2025: Sodir publiserer ressursanslaget før
polygonet. Funnprofilen utelater kartkortet for dem.

### `data/discovery_resources.json` — ressursanslag per funn

```json
{"columns":["id","rc","oil","gas","ngl","cond","oe"],
 "rows":[[43886,"5F",0.775,0.489,0.0,0.0,1.264]]}
```

105 rader, 95 funn — et funn kan ha én rad per ressursklasse. Alle er datert
**31.12.2025**; i motsetning til feltreservene (lag 7113, 2004→) finnes ingen
historikk, så funnvisningene er tverrsnitt og ikke tidsserier.

**Ressursklassen er Sodirs egen.** Verifisert mot
[Sodirs ressursklassifiseringssystem](https://www.sodir.no/globalassets/1-sodir/regelverk/tematiske-veiledninger/ressursklassifisering_e.pdf)
(publisert 2001, oppdatert 2016, 2018 og 2024), tabell 2 og 4:

| Kode | Klasse | Gruppe |
|---|---|---|
| RC0 / RC1 / RC2 / RC3 | Produced / In production / Approved for production / Decided for production | Reserver |
| **RC4** | Production in clarification phase | Betingede ressurser |
| **RC5** | Production likely, but not clarified | Betingede ressurser |
| RC6 | Production unlikely | Betingede ressurser |
| **RC7** | Production not evaluated | Betingede ressurser |
| RC8 / RC9 | Prospects / Unmapped resources | Uoppdagede |

Suffikset **F = «First»**, første utbyggingsprosjekt for én eller flere
forekomster; brukes for RC 2, 3, 4, 5 og 7. **A = «Additional»**, tiltak for
økt utvinning. RC6 publiseres uten anslag, noe som forklarer hvorfor ingen av
de 185 «Production is unlikely»-funnene har rader her.

Frontenden bruker **kun 4F, 5F og 7F** (`CONTINGENT_RC`, `index.html:1404`).
De øvrige fem radene i datasettet er klasse `0` (3 stk, produserte volumer i
nedstengte funn), `0+1` (1) og `2F` (1) — produserte eller besluttede volumer
som ikke hører hjemme i en ressursportefølje.

**92 funn har en 4F/5F/7F-rad, men bare 89 vises:** Gjøa Nord, Rhombi og
35/11-30 A står med ressursklasse og null volum i alle kolonner. Summen for de
89 er **3 303,3 mill fat o.e.**

### `data/licence_licensees.json` — eierandeler i lisenser

```json
{"columns":["owner","ownerKind","company","share"],
 "rows":[["BLANE UNIT","BUSINESS ARRANGEMENT AREA","DNO North Sea (UK) Limited",43.49321]]}
```

Lag 3007 og 3304 slått sammen til én tabell, siden et funn peker på ett av dem
via navn + type. **Kun gjeldende rader** (til-dato er null): 1 560 fra 3007 og
191 fra 3304, mot 33 321 + 5 609 med full historikk. Uten historikk i
ressursanslagene har de eldre radene ingen nytte her.

Verifisert: alle 540 gjeldende utvinningstillatelser og alle 55
forretningsavtaleområder har andeler som summerer til nøyaktig 100,00 %.

> Av de 89 funnene som vises mangler **ett** — `6407/8-8 S (Calypso)` — eier i
> kilden helt. Det havner på `Unallocated`-raden, som i reservetabellene.

### `data/facilities.json` — innretninger

```json
{"columns":["id","name","fieldId","kind","functions","phase","startup",
            "waterDepth","operator","surface","lon","lat"],
 "rows":[[271245,"OSEBERG A",43625,"CONDEEP 4 SHAFTS",
          "DRILLING - PROCESSING - QUARTER","IN SERVICE",596937600000,109.0,
          "Equinor Energy AS",1,2.8256,60.4913]]}
```

Lag 6000, **kun anlegg som henger på et felt** (`fclBelongsToKind='FIELD'`):
798 rader, hvorav 796 beholdes. Det er `fclNpdidBelongsTo` som gjør datasettet
hub-relevant — den knytter anlegget til feltet, og dermed til huben.

`surface` er 1 for anlegg over vann (172 stk) og 0 for undervannsrammer og
-strukturer. `functions` er Sodirs egen strengliste, der `PROCESSING` er det
som avgjør om anlegget er et prosessanlegg.

**Landanleggene er ikke med.** Nyhamna, Melkøya, Kårstø og de øvrige har
`fclBelongsToKind='TUF'` — de henger på et transportsystem, ikke på et felt,
og lar seg ikke plassere i en hub uten å gå veien om lag 6100/6200. Det er
derfor seks huber (Brynhild, Gudrun, Ormen Lange, Snøhvit, Trym, Tyrihans)
ikke har noe prosessanlegg i datasettet i det hele tatt, mens seks andre
(Glitne, Heimdal, Knarr, Old Frigg, Varg, Veslefrikk) har ett som er fjernet.

**To rader forkastes:** `16/1-CA TROLDHAUGEN` og `16/1-CB TROLDHAUGEN` har
`fclBelongsToKind='FIELD'`, men `fclNpdidBelongsTo` er null. Uten felt-ID kan
de ikke plasseres. **22 rader mangler koordinat** — stort sett undervanns-
strukturer og anlegg i fase `FUTURE`; de blir med i tabellen, men ikke på
kartet.

### `data/licences.json` — utvinningstillatelser

```json
{"columns":["id","name","area","phase","granted","validTo","operator"],
 "rows":[[20756,"001","North sea","PRODUCTION EXTENDED",-136771200000,
          1898553600000,"Vår Energi ASA"]]}
```

Lag 3000, **kun de aktive**. De 540 aktive lisensene er nøyaktig de som har
gjeldende rettighetshavere i `licence_licensees.json` — kontrollert, differansen
begge veier er tom — så de 1 273 inaktive ville aldri blitt vist.
`cmpLongName` er lisensens operatør.

Koblingen **lisens → felt** ligger ikke her, men i `field_profile.json`, som
fikk to nye kolonner: `ownerKind` og `owner` — utvinningstillatelsen eller
forretningsavtaleområdet som eier feltet, fra de gjeldende radene i lag 7108.
128 av 142 felt har en slik eier; resten er nedstengte uten gjeldende
lisensrader. Koblingen **lisens → funn** finnes allerede i
`discoveries.json` (`ownerKind`/`owner`).

`licences.json` har fire kolonner på slutten som ble lagt til for Licences-modusen:
`round` (lisensieringsrunde, `prlLicensingActivityName`), `areaKm2` (`prlCurrentArea`,
dagens areal), `origKm2` (`prlOriginalArea`) og `partitionFrom`. **Brutto areal** er
lisensens hele `areaKm2`; **netto areal** er den multiplisert med selskapets andel.

### `data/licence_outlines.json` og `data/licence_baa.json` — Licences-modusen

`licence_outlines.json` er `{"licences": {lisensnavn: ringer}}`, forenklet til ~330 m
(lag 3000, kun aktive). `licence_baa.json` er `[lisens, BAA, type]` fra lag 3301
(gjeldende rader). Et felt eller funn som eies av en BAA knyttes til lisensene i den,
slik at en lisens i en unit viser feltet unitet driver. Begge filene lastes lazy av
`loadLicences()`. Modusen har fanene Overview, Company, Transactions, Rounds, Overlap og Map.

### Lisenshistorikk — Transactions, Rounds, Overlap og Map

Fire filer lastes lazy av Licences-fanene. **Alle datoer er dager siden 1970-01-01**
(heltall); appen regner om med `DAY_MS`. Lisenser identifiseres med NPDID.

| Fil | Innhold |
|---|---|
| `licence_all.json` | Kolonnene `id,name,area,round,granted,validTo,active,origKm2,areaKm2,operator` for alle 1 813 lisenser (lag 3000 uten aktiv-filter) |
| `licence_history.json` | `companies` + `shares` `[lisens,selskapsindeks,fra,til,andel]` (lag 3007, 33 321 rader) + `oper` `[lisens,selskapsindeks,fra,til]` (lag 3008) |
| `licence_transfers.json` | `rows` `[dag,lisens,selger,kjøper,andel,type]` — selger/kjøper er indeks i `companies` (−1 = mangler), type indeks i `kinds` |
| `licence_areas.json` | `{lisens-id: [[fra,til,areal km2,ringer]]}` fra lag 3002, forenklet til ~440 m |

**Overdragelser.** Lag 3003 har to rader per overføring (FROM og TO) på samme lisens,
dato og type. `build_licence_transfers` pares dem, størst mot størst, så appen får én
rad per overføring. Typene er Sodirs `prlTransferKind`: `TRANSFER`, `SDFI`,
`WITHDRAWAL FROM THE JOINT VENTURE`, `MERGER/TAKEOVER`, `CHANGE OF COMPANY NAME` og
`UNKNOWN`. Navnebytter er en selskapsendring og ikke handel, så de er av som standard i
Transactions. Forretningsavtaleområdenes overdragelser ligger i `baa.json` (under).

### `data/baa.json` — forretningsavtaleområder (units m.m.)

Et felt eller funn som eies av en BAA (49 felt og 146 funn per 2026-11-26) har sine
eierandeler i BAA-en, og de er som regel ulike andelene i lisensene under: Aker BPs
salg til Japex 1. januar 2025 var 25 % av PL 127 og 44 % av PL 127 DS, men 3,5 % av
Verdande Unit. `build_baa` samler fire lag:

| Nøkkel | Innhold |
|---|---|
| `baas` | `[id, navn, type, godkjent, fra, til, aktiv, operatør]` fra lag 3300 (kolonner i `baaColumns`). Typene er `UNITIZED`, `SLIDING SCALE`, `PARCELL`, `EXPLORATION LICENCE` (CO₂-lagring) og `EXPLOITATION LICENCE` |
| `shares` | `[id, selskap, fra, til, andel]` — hele historikken fra lag 3304 |
| `oper` | `[id, selskap, fra, til]` fra lag 3302 |
| `transfers` | `[dag, id, selger, kjøper, andel, type]` fra lag 3305, parret med samme `_pair_transfers` som lisensoverdragelsene |

Selskaper er indekser i `companies`, typer i `kinds`, datoer dager siden 1970 som i
lisensfilene. Hvilke lisenser BAA-en består av, står i `licence_baa.json`.

I appen lastes fila sammen med `licence_transfers.json` (`baaBuild`). BAA-navnet er
klikkbart overalt det vises (felt- og funnprofil, lisensprofil, lisenstabellene) og
åpner et faktaark i Licences → Factsheet (`licRenderBaa`, samme `ll`-parameter som
lisensene; navnene kolliderer ikke). Faktaarket viser type, lisensene, felt og funn,
eierkake, overdragelser, eierskap over tid og overdragelsene i de underliggende
lisensene siden første unit-handel. CO₂-lagringslisensene (`EXPLORATION LICENCE` og
`EXPLOITATION LICENCE`, dvs. EXL002 osv. og EL001) er BAA-er hos Sodir og har faktaark,
men holdes utenfor Units (`BAA_CO2_KINDS`; `baaTransfers` er uten dem,
`baaTransfersAll` med). Licences → Transactions har valget
*Licences / Units / Both* (`ta`, standard *Licences*); *Both* teller samme handel to
ganger når den står på begge nivåer. Selskapenes «Recent transactions» tar med
unit-andelene i samme pakke som lisensandelene fra samme dag og parter, med grå
type-brikke.

**Konsern.** Juridiske enheter skifter navn og slås sammen, så Transactions og Map
følger konsern (`group` i `companies.json`) som standard, med `LIC_GROUP_ALIAS` for
etterfølgere Sodir har som egne grupper (Statoil → Equinor, Det norske → Aker BP). Det
gir et riktig bilde av Aker BP før 2016, men gruppene er ikke perfekte; «Legal entities»
viser rådataene. Overføringer innad i ett konsern er skjult i konsernvisningen.

**Runder.** `prlLicensingActivityName`. «Awarded additionally to round X» regnes med
i X. `TFO<år>` vises som «APA <år>», tall som «N. round». Eierne ved tildeling er
eierradene med tidligst fra-dato; operatøren er første rad i `oper`.

**Arealhistorikk.** Arealet for en periode er summen av delpolygonenes areal. Det
stemmer med `prlCurrentArea` for 527 av 536 aktive; de resterende har overlappende
polygoner for ulike stratigrafiske nivåer. Tidslinjekartet viser en lisens med den
arealversjonen som gjaldt på datoen; før første versjon brukes den første.

### `data/companies.json` — selskapsfakta

```json
{"columns":["id","name","group","orgNumber","nation","activeNcs","licenceOper",
            "licensee","baaOper","baaPartner","tufOper","tufPartner","facilityOper"],
 "rows":[[28544099,"Aker BP ASA","AKER BP","989795848","NO",1,1,1,1,1,1,1,1]]}
```

Hele lag 1200, 1 039 rader. Å filtrere til de 263 selskapene appen kjenner
ville spart 16 KB gzip, men koblet byggeren til lisensiærlaget; her er
enkelhet verdt mer enn byten.

`group` er konsernet selskapet tilhører, og forklarer sammenhenger appen ellers
ikke kan vise — `DONG E&P Norge AS` står som **INEOS**. Rolleflaggene er Sodirs
egne Y/N-kolonner lagret som 0/1. Av de 263: 34 er aktive på sokkelen i dag,
16 er lisensoperatører, 12 opererer faste innretninger. **48 mangler
organisasjonsnummer** (utenlandske enheter) og fire mangler konsern
(Talisman/Repsol-selskaper). Nasjonalitet er `NO` (194) eller `GB` (69).

### `data/hubs.json` — hub-tilhørighet (brukerstyrt masterdata)

```json
{
  "version": 1,
  "updated": "2026-09-24",
  "assignments": {
    "3392471": {"hub": "ALVHEIM", "auto": true, "via": "field"}
  }
}
```

| Nøkkel | Type | Beskrivelse |
|---|---|---|
| nøkkel i `assignments` | string | `fldNpdidField` som streng |
| `hub` | string | Hubens navn — konvensjonelt navnet på vertsfeltet |
| `auto` | bool | `true` = maskinelt forslag som bør kvalitetssikres, `false` = bekreftet av et menneske |
| `via` | string | Hvordan forslaget ble utledet: `facility` eller `field` |

**Et felt som ikke står i fila er sin egen hub.** Det betyr at nye felt fra
Sodir automatisk dukker opp som egne huber, og at fila bare inneholder avvik
(79 av 142 felt per 2026-09-24).

> **Dette er det eneste datasettet som ikke kommer fra Sodir.** Hub-begrepet
> finnes ikke i API-et — verifisert: `facility_belongs_to_rel_hst` (lag 6003)
> peker tilbake til feltets *eget* felt, ikke til verten. Fila er derfor
> lokalt eid masterdata, og `fetch_sodir.py` rører den aldri.
>
> For sammenslåingen betyr det at søsterløsningene trenger sin egen
> ekvivalent. Merk også at dette bryter med «ingen ID-er er laget lokalt»
> under: hubene identifiseres av et *navn* vi selv velger, ikke av en
> kilde-ID.

### `data/hub_connections.json` — fysiske koblinger per hub (håndlaget)

```json
{"hubs":{"Sleipner area":{
  "nodes":{"Loke":{"facility":"SLEIPNER C","short":"Loke","label":"Loke template (Sleipner C)"}},
  "links":[{"from":"GUDRUN","to":"SLEIPNER A","kind":"pipeline","count":2,"group":"Tie-ins",
            "label":"Gudrun to Sleipner A, separate oil and wet-gas pipelines"}]}}}
```

Sodir publiserer bare transportrørledningene, så hubkartet (Hub →
Installations) og feltkartet (Field → Map) gjetter vanligvis infield-koblingene
ut fra feltbeskrivelsene (`satelliteRoute`, `hubNetwork`). Står huben i denne
filen (nøkkelen er hubnavnet i `hubs.json`), brukes koblingene herfra i stedet
(`hubModel`, `modelLinks`):

- **from/to:** innretningsnavn fra `facilities.json`, et navn under `nodes`
  (alias for en innretning, med `short` på kartet og `label` i tabellen), eller
  `field:FELTNAVN` (midten av feltets omriss — for felt uten innretning i
  bruk, som Volve). `from` er den tilknyttede siden, `to` verten; feltkartet
  følger koblingene i den retningen.
- **kind:** `pipeline` (heltrukket; `count: 2` gir to parallelle linjer),
  `bridge` (tykk strek), `wells` (brønner boret fra plattformen — ingen linje,
  bare i tabellen), `historical` (stiplet grå), `export` (eksport fra huben,
  f.eks. rikgass til SAGE eller olje med skytteltankere — ingen linje, bare i
  tabellen; `to` er fritekst).
- **basis:** `confirmed` (standard: koblingen og endepunktene er kjent fra
  Sodir eller operatørens dokumentasjon) eller `schematic` (koblingen finnes,
  men ruten er ikke verifisert — tegnes prikket). Står som egen kolonne i
  tabellen. Ingen rørtraseer er tegnet: linjene er rette mellom Sodirs
  posisjoner for innretningene.
- Endepunkter som ikke finnes (fjernet innretning, felt uten omriss) hoppes
  over med en advarsel i konsollen.
- Kartet blir høyere (560 px) og får navn på innretningene; navn som er lik
  feltnavnet hoppes over i hubkartet, og innretninger som nesten ligger oppå
  hverandre slås sammen («Sleipner A/T/R»). Navnene plasseres etter
  feltnavnene og unngår dem (`overlayLabels` i `outlineMap`).
- Under kartet i Hub → Installations står tabellen Connections med alle
  koblingene.

**Alvheim area:** Alvheim FPSO er vert. Bekreftet: Kneler A → FPSO, Vilje →
FPSO (om lag 19 km), Skogul → Skogul PLEM (ved Vilje) → Vilje (ingen egen
ledning til FPSO), Volund → FPSO (om lag 8 km), Bøyla → Kneler A (26 km
pipe-in-pipe). Skjematisk: Alvheims egne templater og manifolder (Kneler B,
Boa, East Kameleon, Viper/Kobra, Gekko Nord, Gekko Sør/Kobra East,
vanninjeksjon) → FPSO, Frosk → Bøyla, og Tyrving (Trell/Trell Nord, Trine) →
FPSO, der ruten via havbunnen ikke er verifisert. Eksport: rikgass til SAGE
(UK) og olje med skytteltankere, bare i tabellen. Enkeltbrønnrammer som ligger
inntil en template (Boa, Kneler B, East Kameleon, Volund osv.), er ikke
koblet hver for seg; de vises som punkter ved templaten.

**Sleipner area:** Sodir skiller ikke på hvilken av Sleipner Østs to
templater som er Loke; Loke er satt til SLEIPNER C (gassproduserende, nord-øst)
og den andre, SLEIPNER D, er tatt med som «Sleipner Øst north». Byttes ved å
endre `facility` under `nodes`. Eirin → Gina Krog er tatt med fra Sodirs
feltbeskrivelse.

### Companies → News og selskapenes RSS-feeder

Fanen samler alt rundt ett konsern i én tidslinje, med Havtil-kortet (som før
lå i profilen) under:

| Kilde | Fil | Kobling til selskapet |
|---|---|---|
| Sodirs RSS: `drilling-permits`, `exploration-drilling-results`, `general-news` | `data/sodir_press.json` (arkiv, `fetch_company_news.py`) | Konsernet er operatør eller partner i en brønn nevnt i meldingen (Exploration-dataene), har andel i et nevnt felt, eller er nevnt ved navn |
| Endringsloggen | `data/changes.json` | Brønnhendelser der konsernet er operatør eller partner |
| Selskapenes egne feeder | `data/company_feeds.json` → `data/company_news.json` | Feeden er lagt inn på et selskap i konsernet (`concernKey`) |

De andre adressene under Sodirs `/rss/` svarte 403 (Cloudflare) 2026-11-01.

**RSS-prosessen.** Appen har ingen backend, og de fleste nettsteder tillater
ikke at nettleseren leser feedene deres (CORS). Derfor:

1. Tannhjulet (i topplinjen og på kortet) åpner en liste over konsernets
   feeder. «Add» prøver en rask sjekk fra nettleseren og godtar adressen
   uansett. «Save» leser `data/company_feeds.json` fra GitHub, bytter ut bare
   dette konsernets oppføringer og skriver fila tilbake med Contents API og
   samme token som hub-innstillingene (sha som optimistisk lås).
2. Pushen starter `.github/workflows/update-company-news.yml`, som kjører
   `fetch_company_news.py --companies --new` (bare feeder som ikke er hentet
   før; fjernede feeder tas ut samtidig) og committer `data/company_news.json`,
   vanligvis innen et minutt. Appen leser fila rett fra repoet (Contents API,
   rå form) hvert 5.–10. sekund til konsernets feeder i fila stemmer med
   lista, og viser status og saker uten å vente på at energy.kbak.no henter commiten. Samme
   workflow henter alle feedene daglig kl. 04:47 UTC. Den har egen
   samtidighetsgruppe, så den ikke venter bak Sodir-jobben; Sodir-jobben kjører
   bare `--sodir`, så de to skriver ulike filer, og begge rebaser før push.
3. Skriptet godtar en nyhetsside i stedet for feedadressen og finner feeden
   via `<link rel="alternate" type="application/rss+xml">`. RSS 2.0, RSS 1.0
   og Atom leses; HTML fjernes, lenker må være http(s), svar over 4 MB og
   DOCTYPE med entiteter avvises.
4. Per feed lagres inntil 100 saker, og saker som faller ut av feeden
   beholdes. Status per feed (`title`, `n`, `feed` hvis adressen ble slått
   opp, `error` og `since` ved feil) endres bare når noe faktisk endres, så en
   frisk feed gir ingen daglig commit. Statusen vises i innstillingslisten.

```json
// data/company_feeds.json
{"version": 1, "feeds": [{"company": "Aker BP ASA", "url": "https://akerbp.com/en/news/",
  "label": "Aker BP news", "added": "2026-11-01"}]}
// data/company_news.json
{"feeds": {"https://akerbp.com/en/news/": {"company": "Aker BP ASA", "title": "Aker BP",
   "feed": "https://akerbp.com/en/feed/", "n": 10}},
 "items": [{"f": "https://akerbp.com/en/news/", "t": "…", "u": "https://…", "d": "2026-10-20", "s": "…"}]}
```

### `data/gassco_downtime.json` — nedetid per felt fra Gassco

```json
{"generated":"2026-11-05T17:51:21Z","from":"2025-01","to":"2030-05","lastProductionMonth":"2026-08",
 "columns":["year","month","days","planned","unplanned","volume","volumePlanned","volumeUnplanned"],
 "volumeUnit":"MSm3 per month (gas)",
 "fields":{"43625":{"asset":"Oseberg","rows":[[2026,5,31.0,31.0,0.0,824.6,824.6,0.0]]},
           "43457":{"asset":"Sleipner","share":0.957,"rows":[...]}},"unmatched":[]}
```

Bygges av `fetch_gassco.py` (daglig, i `update-sodir-data.yml` etter Sodir)
fra arkivet `data/gassco_events.json`, og skrives på nytt hver kjøring.

- **Arkiv og historikk:** Gassco holder bare om lag to år i `/archive`
  (eldste var november 2024 i november 2026). Hendelsene lagres derfor i
  `data/gassco_events.json` (`events`: ID → `rev`, `asset`, `status`, `type`,
  `unit`, `start`, `stop` (ISO med sone), `tech`, `unavail`), siste revisjon
  per hendelse. Arkivet bare vokser; en høyere eller lik revisjon erstatter
  den lagrede, også når den er `Dismissed`. Hendelser som sluttet før
  1. januar 2025 (`HISTORY_START`) fjernes. Den daglige kjøringen leser
  Gasscos arkiv 120 dager bakover (ca. 13 sider); `--backfill`, eller et tomt
  arkiv, leser alt fra 2025 (ca. 47 sider, rundt ett minutt).

- **Kilde:** umm.gassco.no. Alle sider krever at vilkårene godtas
  (`/disclaimer/acceptDisclaimer` gir sesjonscookien). Forsiden har pågående og
  kommende hendelser i tre tabeller (Fields and Processing Plants, Exit
  terminals, Other — Melkøya står i Other). `/archive` har avsluttede hendelser,
  20 per side, filtrert med `eventEndFromDate`. Begge viser siste revisjon.
  Hendelses-ID er Message ID uten revisjonsnummeret (`2026-358-E____004` →
  `2026-358-E`, rev. 4); høyeste revisjon vinner. `Dismissed` tas ikke med.
  Atom-feeden (`/atom.xml`) har bare siste melding og brukes ikke.
- **Periode:** fra januar 2025 og fram til siste måned med nedetid.
  `lastProductionMonth` er siste måned med produksjonstall i `production.json`.
- **Beregning:** per node deles tiden der hendelser starter eller slutter. Tapt
  andel = (største tekniske kapasitet − laveste tilgjengelige kapasitet) /
  største tekniske kapasitet. Overlappende hendelser summeres **ikke**: Gassco
  melder dem enten trinnvis (ny hendelses tekniske kapasitet = forriges
  tilgjengelige, f.eks. Troll 18,2/132,2 så 39,4/114,2) eller erstattende (ny
  hendelse oppgir hele bortfallet, f.eks. Åsgard 5,2/29,2 og 7,2/29,2), og
  laveste tilgjengelige kapasitet gir riktig svar i begge. Hendelser med
  utilgjengelig ≤ 0 eller teknisk 0 (økt kapasitet) hoppes over. Dager = andel
  × timer / 24, ført på gassdøgnet (06:00–06:00 norsk tid) og dets måned.
  `planned`/`unplanned`: trinnene fra teknisk ned til laveste tilgjengelige
  føres på typen til hendelsen som gir trinnet.
- **Ingen fordeling av prosessanlegg:** Gassco melder virkningen av et
  anleggsstopp også på feltnodene (Nyhamna helt stengt mai 2027 står som 100 %
  på Ormen Lange og Aasta Hansteen; Kollsnes 156/156 sept. 2027 som 100 % på
  Troll). Å fordele anleggene på felt ville telle det samme to ganger.
- **Volum:** tapt kapasitet (MSm³/d, høyst teknisk) × dager = tapt gassvolum i
  MSm³ per måned (`volume`), delt på planlagt/uplanlagt som dagene. Er en node
  koblet til flere felt, får hvert felt samme dager, men volumet ganges med
  feltets andel av gassproduksjonen de siste 12 månedene (`share`), så summen
  i en hub ikke teller noden flere ganger.
- **Kobling:** `data/gassco_aliases.json` (`fields`: node → ett eller flere
  Sodir-felt, f.eks. Sleipner → Sleipner Øst og Vest, Hammerfest LNG → Snøhvit;
  `ignore`: prosessanlegg og terminaler), ellers samme navn som i `fields.json`.
  Noder uten treff står i `unmatched`.
- **Begrensninger:** Gassco melder bare gassbortfall over 5 MSm³/d. En node kan
  dekke satellitter som leverer gjennom den; tallet føres bare på feltet med
  samme navn.

Vises i Field → Gas outage og Hub → Gas outage som volumeffekt: Sodirs
gassproduksjon (netto salgsgass, månedssnitt = mrd Sm³ × 1000 / dager) som
stolpe over null og tapt volum (`volume` / dager i måneden) som stolper under
null, i samme stabel — for feltet delt i planlagt/uplanlagt, for huben ett
segment per felt (produksjonen summert over alle hubens felt). Veksler
boe/day (standard; 1 000 Sm³ gass = 1 Sm³ o.e. = `BBL_PER_SM3` fat) og
million Sm³/day (`gsUnit`). Tabellen under har dagene i tillegg. Tapt volum
kan bli større enn produksjonen, fordi teknisk kapasitet ofte ligger over
faktisk rate (Oseberg mai 2026: 26,6 MSm³/d tapt mot om lag 22 i normal
produksjon). Merk også at produksjonen gjelder feltet, mens nedetiden gjelder
Gassco-noden — `drawFieldDowntime`,
`drawHubDowntime`, `gasscoChart` i `index.html`. Lastes først når fanen åpnes.
Fanene heter «Gas outage», men har id `downtime` i lenkene, så eldre lenker
virker.

**NCS → Gas exports → Outages** (`drawNcsOutages`, fane-id `outage`, `nx=outages`): hele sokkelen — Sodirs
gassproduksjon for alle felt over null, tapt volum under null, stablet med
ett segment per hub (`hubOfField`; felt uten hub er sin egen). Hubene
sorteres etter samlet tap i perioden, og de som ikke får farge i paletten,
får grå toner. Tabellen har tapt volum per hub, totalt og som andel av
produksjonen.

**Companies → Gas outage** (`drawCompanyOutage`, id `downtime`): samme graf
for ett selskap, egenandel. Tapt volum og gassproduksjon per felt ganges med
selskapets eierandel midt i måneden (`getShare`; framtidige måneder får
dagens andel) og stables per hub. Produksjonen over null er netto gass for
alle selskapets felt, også dem Gassco ikke melder om.

### `data/dcs.json` og `data/dcs_outlines.json` — dansk sokkel (DCS)

Bygges av `fetch_ens.py`, som kjøres i den daglige workflowen etter Sodir
(`continue-on-error`, så en feil her stopper ikke resten). Skriptet henter
ingenting fra ens.dk selv: det leser de publiserte filene i ENS-løsningen
(`sheffielddivided/ens`, `main`) — `data/combined.json`, `data/fields.json`,
`data/ownership.json`, `data/reserves.json`, `docs/data/gis/fields.geojson` og
`docs/data/gis/wells.geojson` — og gjør dem om til appens format. ENS-løsningen eier innsamlingen og lever
videre uendret.

```json
{"fields":[{"slug":"tyra","name":"Tyra","operator":"TotalEnergies","owners":[["TotalEnergies",43.2],...],...}],
 "production":{"columns":["period","oil","gas","water","prelim"],
   "yearly":{"tyra":[["1990",1.079514,3.47663,0.24509,0],...]},"monthly":{"tyra":[["2018-01",0.0332,0.069835,0.0945,1],...]}},
 "reserves":{"columns":["year","oil","gas"],"fields":{"tyra":[[2018,9.0,16.878638],...]},
   "reportedTotal":[...],"flags":{"dan":[[2020,"gas","reconstructed"]]},"includedIn":{"tyra_se":"tyra"}},
 "updated":"2026-10-18T10:27:01Z","ownershipUpdated":"...","source":{...},"units":{...}}
```

- **Enheter:** olje mill Sm³, gass mrd Sm³, vann mill m³. ENS oppgir gass i
  Nm³ (0 °C); den ganges med 288,15 / 273,15 ≈ 1,0549 til Sm³ (15 °C), så
  danske fat o.e. regnes likt med norske (1000 Sm³ gass = 1 Sm³ o.e.). ENS'
  egne visninger regner 1000 Nm³ = 1 m³ o.e. og ligger derfor om lag 5,5 %
  lavere for gass.
- **Produksjon:** årstall til og med siste år i ENS' årsfil er endelige
  (`prelim` 0). Senere år er summen av de foreløpige månedsrapportene og vises
  lysere i årsvisningen. Månedstall finnes fra januar 2018 og er alltid
  foreløpige. Felt uten rad en måned produserte ingenting.
- **Eierskap:** gjeldende andeler per felt (`fields[].owners`), og eierskap
  over tid i `ownershipHistory` fra ENS-løsningens `data/ownership_history.json`
  (kuratert fra ENS' endringslister 1999 → og kontrollert mot dem der):
  `{"licences": {id: {"name", "relinquished", "periods": [{"from", "to",
  "basis", "groups": [[konsern, %]] | null, "owners": [[navn, konsern,
  konsern i dag, % | null]], "note"}]}}, "fields": {slug: id}}`. `basis` er
  `stated` / `derived` / `unknown` (eiere kjent, andeler ikke → `groups` null).
  DUC før 9. juli 2012 er utledet forholdsmessig (39/46/15).
- **Reserver:** gjenværende per 1. januar (felt i drift og besluttet
  utbygging), avrundet av ENS til hele mill m³ / mrd Nm³. `flags` er verdier
  ENS-løsningen har rekonstruert eller ikke kunnet avklare; de merkes med * i
  tabellen.
- **Brønner:** `wells` = `{"columns": ["name","number","spud","completed",
  "category","field","fieldName","operator","classification","lon","lat",
  "wellType","licence","rig","released","source"], "rows": [...]}`,
  én rad per brønn til havs (ENS-løsningen tar ut landbrønnene), sortert på
  startdato. `category` er `exploration`, `production`, `injection` eller
  `other` (observasjon); blandingsklasser som «APPRAISAL AND PRODUCTION» følger
  det brønnen ble. `field` er feltet som har brønnens startposisjon innenfor
  sin avgrensning, ellers `null`. Datoer er ISO eller `null`. `lon`/`lat` er
  startposisjonen i WGS84 (5 desimaler) og må ligge innenfor dansk sokkel.
  `released` er `true`/`false`/`null`, `source` er `xlsx` (ENS' brønnliste)
  eller `shapefile` (ENS' brønn-shapefil fra 2019).
- **Formatkontroll:** `schema_version` må være 1, enhetene må være de kjente,
  og felt-slugs må stemme mellom filene. Brønnene må være til havs, ha kjent
  kategori og ISO-datoer. Ellers `SourceFormatError`, exit 1, og ingenting
  skrives.

DCS er helt adskilt fra de norske dataene: ingen kobling mellom norske og
danske selskaper eller felt. Frontend: `DCS_TABS`, `loadDcs`, `drawDcs*` i
`index.html`. Fanene er Production (olje/gass/vann eller per felt, for alle
felt eller ett), Fields (rangering etter produksjon siste 12 måneder eller
gjenværende reserver, med operatør og eiere), Companies (netto produksjon per
selskap eller per felt for ett selskap), Reserves (per felt og år), Drilling
og Map.
Production og Companies følger periodevelgeren; som NCS starter DCS i
årsoppløsning fra 1970 og gir tilbake perioden man hadde når man går ut.
Lenkeparametre: `dp`, `df`, `dc`, `dr`, `dl`, `ds`, `dy`, `dw`, `dn`, `dt`, `dg`, `do`.

DCS → Companies regner som standard med **eierne da** (`dcsF.own = 'hist'`;
`do=now` gir dagens eiere for hele perioden, som før). `dcsHistSplit(slug,
periode)` gir andelen per konsern som snittet av andelene midt i hver måned i
perioden (et år = tolv måneder); måneder uten kjente andeler — før 1999, eller
`unknown` — går i serien «Ownership not known», så ingenting fordeles på
gjetning og totalen er den samme i begge modusene. Rene navnebytter i
konsernet vises under dagens navn (`DCS_GROUP_ALIAS`: Total → TotalEnergies,
Noreco → BlueNord, Texaco → Chevron). De ni største konsernene får egne
farger, resten «Other companies». Med ett selskap valgt viser tabellen dets
eierperioder per lisens (felt på samme lisens samlet), med andel, `basis` og
juridisk navn.

DCS → Drilling (`drawDcsDrilling`, `renderDcsWellTable`) viser brønnene til
havs per startår, stablet etter `DCS_WELL_CAT` (leting/avgrensning grønn,
produksjon magenta, injeksjon oransje, observasjon grå; validert for
fargeblindhet mot hvit bakgrunn). Grafen bruker samme `explYearChart` som
NCS → Exploration, uten funnratelinjen (`rate: null`). Klikk på et år lister
brønnene under grafen; året står i adressen som `dy`, og et år uten brønner
rettes til siste år med brønner. Feltnavn i tabellen åpner feltfaktaarket.
Over grafen velges brønntype (`DCS_WELL_TYPES`, `dcsF.wt`, lenkeparameter
`dt`): alle, leting/avgrensning, produksjon eller injeksjon; valget filtrerer
grafen og tabellen, mens x-aksen beholder hele brønnperioden. En bryter
(`dcsF.pl`, `dg=1`) legger inn total dansk olje- og gassproduksjon
(`dcsAnnualProduction`, tusen boe/dag, alle felt, inneværende år utelatt) som
en linje mot egen akse til høyre — `explYearChart` tar `right` for det, og
bruker den bare når funnraten ikke står på høyre akse.

Brønner utenfor felt har ikke noe feltark. I Drilling-tabellen er navnet
deres en lenke til en brønnside i samme panel (`dcsOpenWell`, navnet i
adressen som `dn`): alle opplysningene i ENS' brønnliste, posisjon i grader
og desimal, blokk (fra brønnnummeret), varighet, nærmeste danske felt med
avstand (`dcsNearestField`, «None within 50 km» lenger unna) og et kart på
~3 lengdegrader rundt brønnen med de andre brønnene som grå prikker. Ett ark
er åpent om gangen: et felt i kartet erstatter brønnen (`dcsF.fs` / `dcsF.wl`),
og tilbake viser brønnen igjen.

DCS → Map har et brønnvalg over kartet (`dcsF.mw`, lenkeparameter `dw`):
ingen (standard), leting/avgrensning, produksjon og injeksjon, eller alle.
Brønnene tegnes som prikker i Drilling-fargene via `outlineMap`s `overlay`.
Utbyggingsbrønner bores fra plattformen og deler startposisjon, så brønner av
samme type på samme sted (3 desimaler, ~100 m) slås sammen til én prikk som
vokser med antallet; tooltipen lister brønnene. Klikk åpner Drilling for
startåret (det siste, for en gruppe) via `dcsShowWellYear`. Utsnittet er
uendret, så de 8 brønnene i Skagerrak, Kattegat og Østersjøen faller utenfor
og telles i notatet under kartet.

Klikk på et felt i DCS → Fields (stolpene og tabellen) åpner et feltfaktaark
i brønnpanelet (`wdOverlay`): nøkkeltall, årlig produksjonsprofil, reserver per
1. januar, eierkake, brønnliste og kart (`dcsOpenSheet`, felles
`shelfFieldSheet`). Brønnlisten (`dcsFieldWellsHtml`, kortet `o.wells`) har
antall per type og en rullbar tabell over brønnene ENS-løsningen har koblet
til feltet, nyeste først. Et felt uten brønner der (Lulita, som bores fra
Harald) får en forklaring i stedet. UKCS sender ingen `wells`, så kortet
vises bare i DCS. Feltet
står i adressen som `ds`, så tilbake lukker arket og lenken kan deles.

### `data/ukcs.json`, `data/ukcs_outlines.json`, `data/ukcs_licences.json` — britisk sokkel (UKCS)

Bygges av `fetch_nsta.py` i den daglige workflowen (`continue-on-error`). Ny
løsning, uavhengig av det tidligere `sheffielddivided/ukcs`-repoet, men mot de
samme åpne NSTA-kildene. Tjeneste-URL-ene slås opp fra ArcGIS-element-ID-ene
hver gang:

| Kilde | Element-ID / URL | Brukes til |
|---|---|---|
| PPRS (punkt) | `dd38204275a04618ab7ddd00f87224e3` | Månedlig produksjon per felt |
| Field Partners | `datanstauthority.blob.core.windows.net/external/Documents/field_partners.xlsx` | Daterte eierandeler per juridisk enhet |
| Field determinations | `bef8788b07464a7f8a18a18eb638b9f5` | Feltomriss |
| Licence subareas by equity group | `40c65d96a1a14da8b066f2abbb345fed` | Lisenser, underområder, eiergrupper, og juridisk enhet → konsern |

- **Produksjon:** bare `LOCATION = Offshore`. Enheter med STORAGE/INJECTION i
  navnet (Rough Storage) utelates. Olje = `OILPRODM3` + `GCONDVOL` (m³), gass =
  `AGASPROKSM` + `DGASPROKSM` (1000 Sm³, britiske standardbetingelser = norske
  Sm³), vann = `WATPRODVOL`. Lagres per felt som `[første måned, [olje…],
  [gass…], [vann…]]` i 1000 Sm³ / mill Sm³ / 1000 m³ uten hull.
- **Eierskap:** `equity` per felt er `[konsern, andel %, fra, til|null,
  operatør 0/1, juridisk enhet]`. Konsernet kommer fra parene EQORG/EQORGGRP i
  lisensdataene; enheter som ikke finnes der får konsernet til andre enheter med
  samme første ord når det er entydig, ellers eget navn. Frontend bruker andelen
  midt i hver måned og skalerer ned hvis summen er over 100 %. `equityFrom`
  (2009) er første år der andelene dekker minst 95 % av produksjonen hvert år
  etter — selskapsgrafene starter der.
- **Feltomriss:** delfelt («CLAIR-RIDGE [PART OF CLAIR]») bruker hovedfeltets
  omriss (`outline` per felt).
- **Reserver:** NSTA publiserer ikke reserver per felt, så UKCS har ingen
  reservevisning.

Frontend: `UKCS_TABS`, `loadUk`, `drawUk*`, `ukOpenSheet` i `index.html`.
Fanene er Production (som DCS; per felt viser de 15 største og resten samlet),
Company (netto produksjon per felt for ett konsern med kart over felt- og
lisensportefølje, felttabell og sorterbar lisenstabell; «All companies» gir
netto produksjon per konsern), Fields (rangering etter produksjon siste 12
måneder eller produsert til nå; klikk åpner faktaarket) og Map.
Lenkeparametre: `up`, `uf`, `uc`, `ul`, `us`.

### `data/ukcs_companies.json` — selskapsfakta for UKCS → Company

Bygges av `fetch_uk_companies.py` (workflow `update-uk-companies.yml`,
tirsdag 04:23 UTC). Konsernnavnene lages med funksjonene i `fetch_nsta.py`
(importeres), så de treffer selskapsvelgeren.

| Kilde | Brukes til |
|---|---|
| NSTA licence subareas (`40c65d96…`), `LICORG`/`OPORG`/`ADMORG` | Dagens juridiske enheter med Companies House-nummer («NAVN (00140141)»), konsern og rolle |
| NSTA licence blocks history (`855237fb…`) | Lisenser der enheten står som (siste) lisensinnehaver, også tilbakeleverte; andre navn på samme nummer |
| NSTA offshore wellbores top holes (`b5752e9f…`) | Brønnbaner per ansvarlig operatør i dag (`RESWOP`): antall, ikke ferdig plugget, spuddet per år etter boremål |
| Companies House, via `companies-house-proxy` i `sheffielddivided/convert` | Status, stiftet, forretningsadresse, SIC, tidligere navn, siste regnskap, eiere (PSC) |
| GLEIF | LEI (søk på registreringsnummer) og øverste morselskap |

- `groups[konsern]`: `entities` (nummer), `licencesEver`, `ultimateParent`
  `[navn, land, LEI]` (vanligste blant enhetene), `wells`
  `{total, open, spud: {år: [E, A, D]}}`.
- `entities[nummer]`: `name`, `group`, `roles`, `licences` (i dag),
  `licencesEver`, `nstaNames`, `ch` {…}, `lei` {lei, leiStatus, parent}.
- Lisensens startdato brukes ikke som «første lisens»: den sier når lisensen
  ble tildelt (ofte 1964), ikke når selskapet kom inn.
- Brønnene telles hos den som er ansvarlig i dag, så brønner boret av
  tidligere eiere følger lisensen.
- Feiler Companies House eller GLEIF, beholdes forrige verdi per enhet; NSTA
  er påkrevd. Konsern uten enheter med registreringsnummer (for eksempel bare
  historiske feltandeler) får ikke kortet.

Frontend: `ukCorpCards` i `index.html` — kortene Corporate information,
Wellbores spudded per year og Legal entities i Company-fanen.

### `data/canada_nl.json`, `data/canada_nl_outlines.json`, `data/canada_nl_coast.json` — Canada, Newfoundland and Labrador (`canada.html`)

Egen side, ikke en seksjon i `index.html`. Lenkes fra menyen «Other regions»
i `index.html` (se under). Siden har `noindex`.

**Menyen «Other regions» (`index.html`).** Knappen `modeBtnRegions` i menylinjen
åpner nedtrekksmenyen `regionsMenu` ved mouseover (bare på enheter med hover;
lukkes 180 ms etter at pekeren forlater knapp og meny) og ved klikk/trykk. Den
inneholder DCS og UKCS (moduser på samme side, `modeBtnDcs`/`modeBtnUkcs`, som
`syncModeButtons` markerer; knappen markeres da også) og lenker til `gom.html`,
`canada.html`, `brazil.html` og `angola.html`. Menyen ligger utenfor
`.mode-switcher`, som scroller sideveis og har maske, og har `position:fixed`;
`regionsOpen()` plasserer den under knappen. Escape, klikk utenfor, scrolling
og endret vindusstørrelse lukker den.

Bygges av `fetch_cnloer.py` (workflow `update-cnloer.yml`, mandag og torsdag
05:41 UTC). Kilden er C-NLOER (tidligere C-NLOPB):

| Kilde | Brukes til |
|---|---|
| Statistikksiden: `{år}{kode}pro.pdf` (h, t, w, n, he) | Månedlig olje, gass og vann per felt og reservoar, 2002– |
| `{år}mpro.pdf` | Månedlige totaler for området — kontroll |
| `off_prod-1.pdf` | Årlig produksjon per felt og reservoar — fordeling og kontroll av brønntallene |
| `{brønnkode}_oil_{år}.pdf` (hib, na, …) | Produksjon per brønn; brukes bare for år uten feltfil (Hibernia 1997–2001, North Amethyst 2010, der `2010npro.pdf` mangler) |
| Ressurssiden: `estrr_{felt}.pdf`, `disc_rr*.pdf`, `dp_auth.pdf` | EUR, produsert, reserver og betingede ressurser per reservoar/pool; 2P EUR og 2C for felt og funn; godkjente utbyggingsplaner |
| `/offshore/` | Funnår per felt |
| ArcGIS (org `JZPISF0sj1UatnZ8`) | Brønnlagene (leting, avgrensning, utvikling, dobbeltklassifisert), `Installations_view`, `LicenceTable` + én tjeneste per lisens (omriss og `IntHold1…` med andeler), bassengene |

- **PDF-lesingen** (`pdftotext -layout`): månedsnavnet står midt i blokken
  når feltet har flere reservoarer, og noen filer har «Total» per måned, andre
  ikke. Radene samles derfor i blokker (ny blokk ved «Total» eller når et
  reservoar går igjen). Endringsdatoer i radene (`7/9/2026`, `July 14/2006`,
  `Jan. 29/08`) fjernes før tallene leses, og doble linjer (fet skrift) hoppes
  over. North Amethyst skriver årstotalen for første reservoar uten «Total»;
  en blokk uten måned etter desember er derfor årstotal. 2019npro har «FALSE»
  i en totalrad (regnearkfeil hos kilden); slike rader brukes ikke til kontroll.
- **Kontroller** (exit 1, ingenting skrives): hver måned skal ha seks tall der
  bbl ≈ m³ × 6,2898 og MMscf ≈ 10³ m³ × 0,0353; månedene skal summere til
  årstotalen per reservoar; feltene skal summere til mpro (største avvik i dag
  0,002 %); brønnsummene skal stemme med off_prod. Akkumulert produksjon fra
  månedstallene treffer C-NLOERs «Cumulative Oil Production» i reservetabellene.
- **Botvern:** C-NLOER svarer av og til med en side som laster seg selv på
  nytt i stedet for PDF-en eller siden. `get` og `get_page` kjenner den igjen
  og prøver på nytt med økende ventetid.
- **Reserver:** lagres metrisk (10⁶ m³, gass 10⁹ m³) og som publisert i fat/bcf
  (`eurI`, `remI`, `cumI`, `oilI`, `gasI`, …). Siden bruker kildens fat/bcf når
  enheten er fat, fordi C-NLOER regner gass om med en annen faktor (~35,5 bcf
  per mrd. m³) enn 35,31; ellers ville summene avvike fra kilden.
- **Eierskap:** bare dagens andeler (C-NLOER publiserer ingen historikk).
  Feltandelene er hovedlisensens (`FIELDS` i skriptet: Hibernia PL 1001, Terra
  Nova PL 1002, White Rose PL 1006, North Amethyst PL 1008, Hebron PL 1012).
  Company-fanen bruker dagens andeler for alle måneder og sier det tydelig.
- **Uendret innhold** gir ingen commit: skriptet beholder forrige `fetched`
  når alt annet er likt.

**Håndført tillegg (`data/canada_nl_manual.json`)**, lastet ved oppstart; siden
virker uten filen. Hver oppføring peker til en kilde i `sources`:
- `events`: stans for ombygging av produksjonsskip (Terra Nova 2020-01–2023-10,
  SeaRose/White Rose og North Amethyst 2024-01–2025-02, fra CERs Market
  Snapshot 26.08.2026 og kontrollert mot månedstallene). Tegnes som grå bånd
  bak søylene i Production og i faktaarket (`eventBands`, `bandPlugin`),
  med forklaring i infoboksen.
- `fieldLife`: forventet produksjon til 2033 (Terra Nova) og 2038 (White Rose).
- `reservoirProps`: dyp, netto pay, porøsitet, permeabilitet og API per
  formasjon, og vanndyp, fra provinsens faktaark (feb. 2023), lest av mot
  bildet av arket. Arket gir North Amethyst «Jeanne d'Arc, Beothuk Mbr.» med
  Terra Novas tall; kolonnen er utelatt. Hebrons formasjoner er merket «ikke i
  produksjon» i arket, men produserte; merket er ikke tatt med, det står i
  merknaden.
- `projects`: Bay du Nord (CER og provinsens orientering mars 2026), vist
  øverst i Resources med milepæler (hul prikk = forventet), C-NLOERs 2C for
  Bay du Nord + Cambriol og lisensene fra registeret. Registeret viser Equinor
  100 % i SDL 1055 og 1060, selv om bp er partner; kortet sier det.
- `regions`: navn på landområdene (LTR-kodene), fra provinsens Offshore Well
  Data Inventory. Brukes i Drilling (filter `rg` og kolonne) og i kartets
  brønn-tooltip. Lenkene til brønnregnearkene på den siden er døde (404).

Frontend (`canada.html`): fanene Production (felt eller reservoar, olje/gass/
vann, måned/år, fat/m³, nøkkeltall og felttabell), Fields (rangering og
tabell), Resources (produsert/gjenværende per felt, 2C per funn), Company
(netto produksjon per konsern eller per felt for ett konsern, lisensportefølje),
Drilling (brønner per spud-år, liste per år) og Map (SVG med zoom/panorering:
lisenser, bassenger, innretninger og valgfrie brønner). Faktaarket (`openSheet`)
har fakta, produksjon per reservoar, reserver og betingede ressurser, eierkake,
kart og utviklingsbrønner. Feltfargene er faste (`FIELD_COLORS`; Hebron og
Hibernia, som ofte står stablet sammen, får størst kontrast), reservoarfargene
faste per formasjon (`RES_COLORS`). Lenkeparametre: `v` (fane), `g`, `f`, `p`,
`per`, `u`, `rk`, `rp`, `c`, `wc`, `rg`, `dy`, `mw`, `mx`, `fs` (felt i faktaarket),
`sp`.

### `data/gom.json`, `data/gom_prod.json`, `data/gom_wells.json`, `data/gom_coast.json` — US Gulf of Mexico (`gom.html`)

Egen side som `canada.html`, med samme stil og hjelpefunksjoner (lenke i
menyen «Other regions», `noindex`). Bare føderalt område (BOEM «Gulf of
America OCS Region»); delstatsfarvann nær land er ikke med.

Bygges av `fetch_boem.py` (workflow `update-boem.yml`, lørdag 06:17 UTC, med
`actions/cache` for nedlastingene):

| Kilde (data.boem.gov) | Brukes til |
|---|---|
| OGOR-A (`/Main/OGOR-A.aspx`, én zip per år, eldre år samlet; inneværende år i `ogoradelimit.zip`) | Produksjon per komplettering summert per felt, operatør, lease, felt×operatør (siste år) og totalt |
| Field & Reserves → «Estimated Oil and Gas Reserves, December 31, YYYY» (siste utgave finnes fra lenkene) | Table 4 (felt: kallenavn, funnår, vanndyp, type, opprinnelige og gjenværende reserver P10/P50/P90/snitt, akkumulert), Table 9 (hele området per år), reservehistorikk per felt og år |
| Borehole (`5010delimit.zip`) | Brønntall per år/type/vanndyp, brønnliste fra 2015, feltposisjon (median bunnposisjon) |
| Platform masters/structures/locations (fixed width) | Stående innretninger med navn, type, vanndyp, installasjonsår, felt og posisjon |
| Company (All), Lease Owner (`lseowndelimit.zip`) | Selskapsnavn; dagens eierandeler per lease (status C) |

- **Siste måned:** operatørene rapporterer sent. Måneder på slutten med under
  85 % av medianen for de seks foregående kuttes (`last_complete`).
- **Et år i flere filer** telles bare fra filen med flest rader for året.
- **Vanndyp:** BOEMs klasser — sokkel < 1 000 fot, dypvann 1 000–4 999,
  ultradypvann ≥ 5 000 — fra feltets vanndyp i Table 4. Felt uten reservepost
  havner i «Depth not given».
- **Konsern** (`GROUPS`): juridiske navn samles under dagens morselskap der
  linjen er klar (Texaco, Unocal, Noble/Samedan og Hess → Chevron; Amoco,
  Arco og Stanolind → bp; Anadarko og Kerr-McGee → Oxy; Stone, EnVen, ILX og
  QuarterNorth → Talos; BOE Exploration → Beacon; MP Gulf of Mexico og Odeco
  → Murphy). Resten får navnet uten selskapsform.
- **Egenandel (equity), standard i Company:** produksjon per lease og måned ×
  eierandelene som gjaldt den måneden (`read_owners`, `shares_at`). Lease
  Owner-filen har ingen sluttdato; en eierfordeling gjelder fra virknings-
  datoen til neste. Rader med fortløpende løpenummer som summerer til 100 %
  er én overdragelse; ved flere med samme dato vinner den siste. Kontroll:
  siste eierfordeling skal gjenskape BOEMs gjeldende eiere (status C) for
  minst 90 % av lease-gruppene (i dag 1 816 av 1 853), og eierskapet skal
  dekke minst 90 % av produksjonen siste 12 måneder (99,8 %; 98–99,9 % hvert
  år fra 1985). Leaser med flere eiergrupper (dybde- eller arealdelt) får
  snitt av gruppene; unitisert produksjon krediteres leasen den rapporteres
  på. `equity` (serier per konsern fra 1985), `equityFields` (egenandel per
  felt per konsern siste 12 mnd, fra lease×felt-aggregatet) og `fieldEquity`
  (konsernenes andel av hvert felt, til eierkaken i faktaarket).
- **Opererte volumer** er historiske: hver måned krediteres operatøren som
  rapporterte den. Valgfritt grunnlag i Company («Operated»).
- **Operatør per felt:** konsernet med mest opererte volumer i feltet de
  siste 24 månedene.
- **Kontroller** (exit 1): minst 1 mill. produksjonsrader, ingen manglende år,
  rimelig oljeproduksjon siste hele år, og akkumulert produksjon per felt
  fra OGOR-A til og med reserveåret innenfor 3 % av BOEMs tall for minst 90 %
  av feltene over 50 MMboe (i dag 290 av 293). Felt-koden `WILD` (wildcat)
  er ikke et felt og utelates.
- **Filstørrelse:** feltseriene starter i 1990 (totalen i 1947), avsluttede
  felt lagres årlig, tall over 100 som heltall (`cn`). `gom_prod.json` og
  `gom_wells.json` lastes først ved behov.
- **Reservetabellen** kaller kolonnene P10/P50/P90 der P10 er lavest; siden sier
  det og bruker snitt (mean) ellers. BOEM publiserte ingen feltestimater for
  2020–2022.

Frontend (`gom.html`): Production (vanndyp/felt/total; olje, gass, boe,
vann; måned/år; fra 1947/1990/2010/5 år; fat eller m³), Fields (rangering og
søkbar tabell), Reserves (område per år, største gjenværende, per vanndyp),
Company (egenandel eller opererte volumer per konsern over tid, egenandel per felt og opererte felt for ett konsern), Drilling
(brønner per år etter type og vanndyp, liste fra 2015) og Map (felt som
sirkler etter produksjon, navngitte dypvannsinnretninger, brønner). Faktaark
med fakta, produksjon, reserver P10–snitt, reservehistorikk, kart,
innretninger (feltkode eller navn: Atlantis-plattformen står på en annen
feltkode) og brønner. Lenkeparametre: `v`, `g`, `p`, `per`, `u`, `from`, `rk`,
`dc`, `q`, `c`, `b` (eq/op), `rp`, `wt`, `wd`, `dy`, `mw`, `fs`, `sp`.

### `data/brazil*.json` — Brasil, hav og land (`brazil.html`)

Egen side som `gom.html`, med samme stil og hjelpefunksjoner (lenke i
menyen «Other regions», `noindex`). Dekker hele Brasil, til havs og på land.

Bygges av `fetch_anp.py` (workflow `update-anp.yml`, tirsdag og fredag 07:23
UTC, med `actions/cache` for nedlastingene, om lag 600 MB første gang).
gov.br bryter tilkoblinger fra GitHub Actions sine IP-adresser («Connection
reset by peer» allerede på første side, også med nettleserhoder). Workflowen
henter derfor via Cloudflare-Workeren i `cloudflare/anp-proxy/` når secrets
`ANP_PROXY` og `ANP_PROXY_TOKEN` er satt (`via()` i skriptet); uten dem hentes
det direkte, slik det virker fra andre steder. ANP
bytter filnavn fra år til år (`2021_01_producao.zip`, `producao-2022-01.zip`,
`producao_por_poco_2024.csv`), så alle lenker leses fra datasettsidene på
gov.br/anp. ANP svarer 403 på HEAD; med `--cache` gjenbrukes derfor bare filer
som ikke endres (produksjonsår til og med i forfjor, arkivet per brønn, PDF-er,
eldre BAR), resten lastes ned hver gang. Feiler en nedlasting, brukes forrige
kopi hvis den finnes.

| Kilde (gov.br/anp, «Dados abertos») | Brukes til |
|---|---|
| Fase de desenvolvimento e produção: `pm/producao-mar-*.csv` (1954–), `pt/…terra…csv` (1941–, kvartalsvis fra 2016) | Produksjon per brønn og måned med felt, basseng, delstat, innretning og injeksjon. Grunnlaget for alle produksjonstall |
| Produção por poço: zip per år (2005–2020) og måned (2021–2023) med Mar/Terra/PreSal | Pre-salt-brønnene, operatør og kontrakt per felt og år, installasjonstype, API-grad |
| Produção por estado e localização (`ppgn-el`) | Offisielle totaler per delstat og måned: kontroll og utfylling av hull |
| Relação de concessionários | Dagens rettighetshavere og andeler per kontrakt |
| Dados georreferenciados: `campos-producao.zip`, `blocos-exploratorios.zip`, `shapefile-de-pocos.zip` (august/september 2023) | Feltomriss med kontrakt, funndato, vanndyp og væske; blokkomriss; brønnregisteret (30 535 brønner med posisjon, type, status, rigg, «atingiu pré-sal») |
| Dados estatísticos: `tabela-dados-bar-YYYY.xlsx` (2020–) og `boletim-anual-reservas-YYYY.pdf` | VOIP, VGIP, akkumulert produksjon og utvinningsgrad per felt; 1P/2P/3P og betingede ressurser per basseng (tabell 1–6) og historikken 2016– fra grafene |
| Fase de exploração: `bsc`, `pocos-exploratorios`, `pads-andamento`, `pads-concluidos`, `dcfe` (månedlige øyeblikksbilder) | Blokker under kontrakt med andeler (og antall over tid), letebrønner 1998– med funnmelding, PAD-er, kommersialitetserklæringer |
| Rodadas de licitações: `blocos-ofertados-rodadas.csv`, `ofertas-vencedoras-rodadas.csv`, `processos-cessao-contratos.csv` | Runde 9–17 (tilbudt, tildelt, bonus), overdragelser 2001– med andeler før og etter |
| Participações governamentais: `pe_campo.csv` | Særskatt (participação especial) per felt og år |
| Incidentes de segurança operacional (`issm/incidentes*.csv`) | Hendelser 2013–: år, type, alvorlighet, innretning; liste siste to år |
| `previsao-producao.csv` | Operatørenes femårsprognose per basseng og hav/land |

- **CSV-variantene:** UTF-8 med BOM eller cp1252, komma eller semikolon,
  tall som «1.234,56», «22,3», «,878» eller «3070» (`num`). Havfilene for
  2019–2021 har hele linjen i anførselstegn med doble anførselstegn inni
  (`read_csv` pakker dem opp). Landfilen for 4. kvartal 2025 skriver måneden
  som «nov/2025» (`ym_of`). Arkivfilene før 2021 har fire linjer forord og en
  overskrift over to linjer (`read_archive_csv`).
- **Kontroll** (exit 1): summen per brønn mot ANPs totaler per delstat, hvert
  år fra 1997: til havs innenfor 1 %, på land innenfor 2 % (4 % før 2006).
  Paraná på land er tatt ut av totalene: der er skiferolje (SIX, fra 2024)
  med, og den kommer ikke fra brønner. I dag stemmer havet innenfor 0,1 % de
  fleste år. Andre kontroller: ingen måneder uten produksjon, minst 250 felt
  i produksjon, og dagens andeler skal dekke minst 90 % av produksjonen siste
  12 måneder (i dag 100 %). Akkumulert olje per felt mot BAR skrives ut som
  myk kontroll (65 av 72 store felt innenfor 5 %).
- **Hull i landfilene:** måneder der landproduksjonen per brønn er under 97 %
  av ANPs totaler (i dag sep. og okt. 2007, mai, nov. og des. 2021, mars, april
  og juli 2026; april og juli 2026 mangler helt i kvartalsfilene) får
  differansen lagt til totalen, land, pre-salt-fordelingen («onshore») og
  delstatene. Feltene og bassengene fylles ikke; differansen havner i «Other»
  i bassenggrafen. `onshoreGaps` lister månedene, og siden sier det.
- **Pre-salt:** en brønn er pre-salt når ANP har den i PreSal-filene i arkivet
  per brønn (2005–2023). PreSal-filene gjentar brønnene i Mar-filene. Brønner
  som ikke finnes i arkivet (boret etter 2023) følger feltets andel i arkivets
  siste år (minst 50 % gir pre-salt), og felt som ikke finnes i arkivet, regnes
  som pre-salt i Santos-bassenget. Kontroll mot ANP: september 2026 gir 82,2 %
  av o.e., ANP oppgir 83,3 %.
- **Feltnavn:** koden er navnet i produksjonsfilene. AnC-prefikset skrives
  forskjellig (`AnC_TUPI`, `ANC_TUPI`) og normaliseres (`norm_field`). ANP
  fører samme felt under flere navn: `BÚZIOS` og `BÚZIOS_ECO` (overskuddet fra
  cessão onerosa, under produksjonsdeling) og `AnC_…` (område utenfor kontrakt i
  samordnede felt, eid av staten via PPSA). `cx` (`complex_of`) samler dem.
  Siden slår dem sammen som standard (Fields: «Combine/Separate»); BAR-volumene
  er egne per område og summeres.
- **Kontrakt per felt:** fra feltomrisset (`NUM_CONTRA`), ellers arkivet per
  brønn, ellers navnet, ellers `data/brazil_aliases.json` (`fieldContracts`).
  En kontrakt kan stå én gang per fase og ha flere områder etter hverandre
  under samme navn (BM-S-9: Sapinhoá og Lapa, BM-S-11: Tupi og Berbigão-
  området); en ny gruppe begynner når andelene har nådd 100 %, og feltet får
  gruppen der operatøren er feltets operatør i arkivet.
- **Selskaper** (`GROUPS`): juridiske navn under dagens morselskap der linjen
  er klar (BG → Shell, Statoil → Equinor, Petrogal → Galp, 3R/Enauta/QGEP →
  Brava Energia, PetroRio → PRIO, Maersk → TotalEnergies, Petrochina → CNPC).
  Egenandel: feltets produksjon × dagens andeler, for alle måneder fra 2005
  (ANP publiserer ingen historikk for andelene; overdragelsene vises for seg).
  AnC-områdene krediteres «PPSA (Union)». Opererte volumer: operatøren i
  arkivet det året (2005–2023), deretter dagens operatør.
- **Innretninger:** navnet ANP fører per brønn (FPSO-er, «Petrobras 74»,
  plattformer, landstasjoner), fra 2010. Posisjon: median av brønnene som
  produserte til innretningen siste to år, fra brønnregisteret; nyere enheter
  (brønner etter 2023) får feltets posisjon. Antall hendelser kobles på navnet.
- **Reserver:** ANP publiserer ikke reserver per felt. Tabellene per basseng
  leses fra siste boletin (tabell 1–2 alle, 3–4 hav, 5–6 land, valgt etter
  tabellnummeret). Historikken leses fra grafene (tallene over søylene knyttes
  til nærmeste år etter tegnposisjon, segmentene nedenfra) og brukes bare når
  siste år stemmer med tabellen.
- **Filstørrelse:** `brazil.json` ~1 MB lastes ved start; resten ved behov
  (`brazil_incidents.json` ~3,5 MB bare i Safety og innretningsarkene).

Frontend (`brazil.html`): Production (pre-salt/post-salt/land, basseng,
delstat, felt, innretning, total; olje, gass, o.e., vann; måned/år; fat eller
m³, gass alltid i mill. m³/d som ANP), produserende brønner, gass produsert og
reinjisert, prognosen, største felt og mest produktive brønner; Fields
(rangering etter produksjon, akkumulert, VOIP eller utvinningsgrad); Platforms;
Reserves; Company (egenandel/opererte, ett selskap med felt, blokker og
letebrønner); Exploration; Licensing (blokker, runder, overdragelser); Safety;
Map (feltomriss, blokker, innretninger, brønner). Faktaark for felt
(`openSheet`) og innretninger (`openInst`). Lenkeparametre: `v`, `g`, `p`,
`per`, `u`, `from`, `rk`, `env`, `bs`, `q`, `cx`, `c`, `b`, `rp`, `ey`, `lt`,
`mw`, `ml`, `fs`, `is`, `sp`, `ip`.

### `data/angola.json` — Angola (`angola.html`)

Egen side som `brazil.html` (lenke i menyen «Other regions», `noindex`). Bygges
av `fetch_anpg.py` (workflow `update-anpg.yml`, mandag og torsdag 08:41 UTC).

Kilden er JSON-API-et bak ANPGs eget nettsted, `https://www.anpg.co.ao/api/`
(samlingene leses med `?limit=500&offset=…`). Det er ikke et formelt åpent
datasett med lisens; dataene er de samme som ANPG viser offentlig på sidene.

| Samling | Brukes til |
|---|---|
| `production-reports` | Månedsrapportene jan. 2020– (HTML). Tallene leses ut av teksten med regulære uttrykk (`parse_report`); ordlyden varierer fra år til år. Fra september 2024 har rapportene en HTML-tabell med olje og gass per blokk (`block_table`, celle for celle) |
| `production-monthly` | Strukturerte månedstall fra juni 2026: brukes foran teksten, til kontroll, og siste måned gir operatørenes andel, vanndyp og brønner per blokk (`snapshot`) |
| `production-historical` | Årlig olje 1955– |
| `blocks` | Blokkregisteret: status, operatør, konsortium (Python-literal som tekst, `lit`), basseng, vanndyp, areal, midtpunkt (54 av 211) |
| `exploration-seismic-campaigns`, `gas-map-*` | Seismikk (koordinatene står delvis som [bredde, lengde] og snus), gassinfrastruktur og rørledninger |

- **Ikke brukt:** samlingen `production` (per blokk og år 2018–2025). Tallene
  er runde og glatte, og summen per år er opptil det dobbelte av landets
  produksjon; de ser ut som plassholdere.
- **Kontroller** (exit 1): minst 60 lesbare månedsrapporter uten hull; olje
  fra teksten innenfor 0,5 % av de strukturerte tallene; blokktabellen innenfor
  1 % av TOTAL-raden og landets produksjon; årssnittet fra månedene innenfor
  2 % av ANPGs årstall.
- **Olje per dag** regnes som månedens fat delt på dager, ikke tallet i teksten
  (rekkefølgen på faktisk og prognose varierer i teksten).
- **Blokknavn** (`bkey`): «Bloco 3/05 A» = «Bloco 3/05A», «FS» = «FS
  Associações», «14K» = «14K & A-IMI», «NGC» = «NCG».
- **Egenandel:** olje per blokk × dagens andeler i registeret, alle måneder
  (ingen historikk). Sonangol E&P og SNL P&P samles som Sonangol, SSI-selskapene
  som SSI (Sonangol Sinopec). Dekker 98,7 % av oljen siste 12 måneder.

**Kartlag** (`data/angola_geo.json`, `build_geo` i `fetch_anpg.py`): ANPGs
«Interactive map of petroleum concessions» (Experience Builder på
`gis.anpg.co.ao/portal`) bruker offentlige Feature Services under
`gis.anpg.co.ao/hosting/rest/services/Hosted/`. Lagene leses som GeoJSON
(`f=geojson`, `outSR=4326`, sider à 1000, `maxAllowableOffset` for forenkling):
`AGO_Blocks_All`, `AGO_Fields_and_DAs_New`, `AGO_Prospects_NEW` (bare felt og
funn, ikke prospekter), `AGO_Wells`, `AGO_FPSO_FSO` (FPSO, plattformer,
terminaler) og `AGO_Pipelines` (fra 5 km). Brønnlagets egne felt `lat_dc` og
`long_dc` er byttet om; geometrien er riktig og brukes. Kartlagene tegner noen
blokker under den opprinnelige blokken (3/05 under Bloco 3, 18 finnes ikke), så
`geoBlocksFor` i siden faller tilbake til hovedblokken.

**Felt (Equinor)** (`build_angola_fields.py`, `data/angola_fields.json`):
Equinors regneark «Production per field and asset» har ett ark per kvartal med
Equinors egenandel per felt (1000 boe/d) og eierandelen; feltets produksjon er
egenandel / eierandel. Arkene har ulik layout og navn gjennom årene
(«Girassol/Jasmin», «Kiz. Sat. Phase 1», andel som tekst «23.33%»), og fra 2020
er Marimba regnet inn i Kizomba A og satellittene i Kizomba B. Summen per blokk
treffer ANPGs blokktall innenfor 1 % (Blokk 17, 31) og 4 % (Blokk 15).

**Historikk per blokk** (`build_angola_history.py`, `data/angola_history.json`):
tabellene leses med `pdftotext -layout`; raden «Bloco 17» med store tall er
ankeret, og radene nærmest den hører til tabellen. Kolonnene er splittet på to
eller flere mellomrom, fordi ANPG bruker mellomrom som tusenskille. Landets
totaler treffer ANPGs årstall innenfor 0,7 % alle år 2016–2022. For 2023 og
januar–august 2024 finnes ingen blokktabell som tekst. Siden rekonstruerer de
årene, og 2008–2015 (hele år med Equinor-data, før årsrapportenes tabeller), (merket ᵉ, `reconYear` i `angola.html`): Blokk 15, 17 og 31 er summen av
Equinors felt (brutto) per blokk, snitt av årets fire kvartaler; Blokk 3/05
(inkl. 3/05A) er Afentras bruttotall (`partners` i `angola_history.json`,
lagt inn for hånd i `PARTNERS`); resten av landets total vises som «Other
blocks». Samme serie (`drawHistChart(id, fra)`) er hovedgrafen i Production,
forlenget bakover med ANPGs årstall fra 1955 og startår i `fy`; Blocks viser
den fra 2016. Siden har bare boe/dag (ingen enhetsvelger); gass regnes om med 6 000 scf
per boe (`gasBoe`) i blokkarket, Blocks-tabellen og Company (egenandel = olje
+ gass). I ANPGs strukturerte månedstall (`production-monthly`) mangler gass per
blokk for juli–august 2026; `fetch_anpg.py` henter da gassen fra tabellen i
tekstrapporten. Som sikring behandler siden måneder der alle blokker har gass
0 som manglende (hull i grafene, utenfor snittet for siste 12 mnd). Kontroll 2016–2022: Equinor brutto mot ANPG per år 99,4–101,0 %
(Blokk 17), 100,0–100,7 % (15), 100,0–100,1 % (31); per kvartal stort sett
innenfor 1 % (avvik 2017 Q2/Q3 og 2020 Q2 på 2–3,5 %). Afentra mot ANPG:
2022 100,4 %, H1 2025 og Q1 2026 innenfor 0,1 %. Galp (bare netto for
Angola), TotalEnergies (factbook uten volum per blokk) og Azule (ingen
blokktabell) gir ikke tall per blokk.

### `data/update_log.json` — oppdateringsloggen (`updates.html`)

Hva som er endret i dataene, dag for dag, til `updates.html` (lenke nederst
på forsiden, `.hm-foot` i `renderHome`). Ikke det samme som `changes.json`,
som er hendelsene i News (brønner, rigger, Havtil); loggen sier hvilke
kilder som ble oppdatert og hva som var nytt i dem.

`build_update_log.py` bygger loggen fra git-historikken. En dag er
forskjellen mellom siste commit før dagen (UTC) og siste commit i dagen, så
flere kjøringer samme dag gir nettoendringen. Tidspunktene er committene som
endret filen. Én linje per fil (`FILES`: seksjon og etikett); filer med
etikett `None` (avledede filer som `home`, `field_wells`, loggfiler) vises
ikke. `SUMMARY` har egne oppsummeringer for de viktigste filene:

- `production`: ny måned publisert, og felt med reviderte tall for måneder som
  fantes fra før (olje/gass/o.e.; produsert vann for seg, fordi vannet en gang
  ble nullstilt og gjenopprettet uten at produksjonen endret seg). Årssummene
  (måned 0) teller ikke.
- `exploration_wells`, `rig_wells`, `discoveries`, `licences`, `facilities`,
  `fields`: nye rader med navn, og endrede rader.
- `changes`: nye hendelser per type; `havtil`: nye saker per type; `gassco_events`:
  nye og reviderte hendelser; `shipping`: nye anløp; nyhetsfilene: nye saker.
- Prisfilene: siste dato («through …»); andre sokler: siste produksjonsmåned.

Filer uten egen oppsummering får «updated». En oppsummering som ikke finner
noen reell endring (bare tidsstempel eller rekkefølge) gir ingen linje,
unntatt rutinekildene i `ROUTINE`. Siden viser «Highlights» (uten
«updated»-linjene) som standard.

Workflow `update-log.yml` kjøres når en av oppdateringsworkflowene er ferdig
(`workflow_run`) og 23:52 UTC, regner de siste tre dagene på nytt og committer
bare `data/update_log.json`, og bare når loggen er endret. Egen jobb, så
datajobbene aldri skriver samme fil samtidig. Den trenger git-historikk til
starten av dagen før (`fetch-depth: 300`; skriptet utdyper en grunn klone
selv). Loggen ble bygd bakover til starten av repoet med `--backfill`.

### `data/meta.json`

```json
{"generated":"2026-08-31","source":"Norwegian Offshore Directorate (Sodir) FactPages - https://factpages.sodir.no - NLOD 2.0"}
```

`generated` vises i bunnteksten på siden (`index.html:327`, `index.html:416-418`).

### `data/home.json` — nøkkeltall til startsiden

Avledet fil, skrevet av `build_home.py` sist i den daglige jobben fra filene
over (ingen nettkall): siste produksjonsmåned (`top` = år × 12 + måned − 1),
`boed`, `gas`, `yoy`, årssnitt (`annual`), de ti største feltene (`topFields`),
antall produserende felt, aktive lisenser, selskaper og de tre siste
produksjonsmeldingene. Tallene regnes som i `homeCompute()` i `index.html`.

Oppstarten i `init()` er delt: startsiden tegnes fra denne fila, og Macro og
DCS, som laster egne data, tegnes med en gang. Kjernedataene (om lag 4 MB)
lastes deretter i bakgrunnen, og `refresh()` venter med de øvrige seksjonene
til `coreDone` er satt. ExcelJS hentes først når noen laster ned Excel
(`loadExcel`). Mangler `home.json`, regnes startsiden ut som før når
produksjonsbundelen er inne.

### Entitetsidentifikasjon — kritisk for sammenslåing

| Entitet | Identifiseres ved | Fra kilden? | Kommentar |
|---|---|---|---|
| Felt | `fldNpdidField` (int) | Ja | Stabil, permanent |
| Produksjonsenhet | `prfNpdidInformationCarrier` (int) | Ja | **Ikke det samme som felt** — se under |
| **Selskap** | **`cmpLongName` (streng)** | Ja | **Ingen ID brukes** — se under |
| Lisens / brønn | — | — | **Ikke modellert i det hele tatt** |

**Ingen ID-er er laget lokalt** for felt, produksjon eller selskap — alt er
kildens egne nøkler. Unntaket er **hub**, som er lokalt definert masterdata
identifisert ved navnestreng (se `data/hubs.json` over).

#### Fallgruve A: carrier ≠ felt

Lag 7300 inneholder to typer bærere, gitt av kolonnen
`prfInformationCarrierKind`: **`FIELD`** og **`DISCOVERY`**. Lag 7100 inneholder
kun felt. Derfor:

- `production.json` har **186** carrier-ID-er
- `fields.json` har **142** felt

De 44 overskytende er *funn* (discoveries) med prøveproduksjon, som ennå ikke er
godkjent som felt. Verifisert mot kilden:

```
17196400: '16/1-12 Troldhaugen'  kind=DISCOVERY
25288497: '7220/11-1 (Alta)'     kind=DISCOVERY
44576:    '33/9-6 DELTA'         kind=DISCOVERY
```

Kun 3 av de 44 har produksjon > 0; resten er rene nullrader.
Koden henter **ikke** `prfInformationCarrierKind`, og har derfor ingen generell
mekanisme for dette — den håndterer ett enkelt funn med hardkoding (se §11).

#### Fallgruve B: selskap identifiseres på navn

Både lag 7108 og 7114 har kolonnen **`cmpNpdidCompany`** (heltalls-ID), men
løsningen henter den ikke. Alle koblinger mellom eierandeler, reserver og
diagramserier går på eksakt strengmatch av `cmpLongName`
(`index.html:749`, `644`, `894`, `918`). Konsekvenser:

- Skrivemåteendring eller fusjon splitter ett selskap i to i UI-et
- `getShare` returnerer stille `0` ved navnebom (`index.html:773`)
- Sammenslåing på tvers av land blir skjør

**Anbefaling ved reimplementasjon: bruk `cmpNpdidCompany` som nøkkel og behandle
navn som visningsattributt.**

### Tilgjengelige, men ubrukte kolonner

Verdt å kjenne til ved sammenslåing:

- **Lag 7300:** `prfPrdNGLNetMillSm3`, `prfPrdCondensateNetMillSm3`,
  `prfPrdOilGrossMillSm3`, `prfPrdGasGrossBillSm3`, `prfPrdOeGrossMillSm3`,
  `prfPrdCondensateGrossMillSm3`, `prfInvestmentsMillNOK`,
  `prfInformationCarrierKind`, `prfInformationCarrier` (navn), `prfPeriod`
- **Lag 7108:** `cmpNpdidCompany`, `cmpShortName`, **`fldSdfiShare`** (SDØE/statens
  direkte andel), `fldOwnerKind`, `fldOwnerName`, `cmpNationCode`,
  `fldLicenseeDateUpdated`, `fldLicenseeGUID`
- **Lag 7100:** `fldCurrentActivitySatus`, `fldDiscoveryYear`, `fldHcType`,
  `fldMainArea`, `cmpLongName` (operatør), `cmpNpdidCompany`, `wlbName`
  (funnbrønn), `fldDateUpdated`, `fldGUID`
- **Lag 7114:** `cmpRemainingOE` (gjenværende), `cmpRecoverableOil/Gas/NGL/Condensate`,
  `cmpShare`, `fldName`
- **Lag 7113:** alle kolonner unntatt `fldRecoverableOE`/`fldRemainingOE` hentes
  til `data/reserves_field.json`, men vises ikke — herunder hele *inplace*-familien
  (`fldInplaceOil`, `fldInplaceAssLiquid`, `fldInplaceAssGas`, `fldInplaceFreeGas`),
  som gir utvinningsgrad når den holdes mot utvinnbart. `fldResEstComments` og
  `fldDateOffResEstDisplay` hentes ikke i det hele tatt.
- **Lag 7000:** `dscFactPageUrl`, `dscFactMapUrl`, `wlbFactPageUrl`,
  `fldFactPageUrl` (direktelenker til FactPages), `ngpName` (geografisk
  provinskode som `N2`), `dscDateFromInclInField`, `cmpNpdidCompany`,
  `wlbNpdidWellbore`, `fldNpdidField`, `dscNpdidResInclInDisc`
- **Egne funnlag som ikke brukes:** 7002 `discovery_extends_into` (blokker og
  lisenser funnet strekker seg inn i), 7003 `discovery_licensee_hst` (bare
  selskaps-ID, **ingen andel og ingen dato**, derfor ubrukelig til eierskap),
  7006 `discovery_operator_hst` (operatørhistorikk — nåværende operatør ligger
  allerede i lag 7000), 7007 `discovery_owner_hst` (eierhistorikk)

> **Advarsel om lag 7114 ved aggregering:** `cmpShare` summerer **ikke** til 100 %
> for felt som deles med britisk sokkel — kun den norske andelen er med. Verifisert
> live 2026-09-25: STATFJORD 85,47, UTGARD 62,00, ENOCH 20,00, ISLAY 5,51,
> TOMMELITEN A 99,57. Aggregerer man feltnivå fra selskapstabellen uten å vite
> dette, blir feltene for små.

Merk at løsningen bruker `cmpRecoverableOE` = *opprinnelig* utvinnbart, ikke
`cmpRemainingOE` = *gjenværende*. For sortering etter «hvor stort er selskapet i
dag» er gjenværende trolig riktigere.

---

## 6. Enheter og konverteringer

### Kildens enheter (fra feltaliaser i lag 7300, verifisert live)

| Felt | Alias i kilden | Enhet |
|---|---|---|
| `prfPrdOilNetMillSm3` | Net – oil [mill Sm3] | millioner standardkubikkmeter |
| `prfPrdGasNetBillSm3` | Net – gas [bill Sm3] | **milliarder** standardkubikkmeter |
| `prfPrdOeNetMillSm3` | Net – oil equivalents [mill Sm3] | mill Sm³ oljeekvivalenter |
| `prfPrdProducedWaterInFieldMillS` | Produced water in field [mill Sm3] | mill Sm³ |
| `prfPrdNGLNetMillSm3` | Net – NGL [mill Sm3] | *hentes ikke* |
| `prfPrdCondensateNetMillSm3` | Net – condensate [mill Sm3] | *hentes ikke* |

Reserver (lag 7114): `cmpRecoverableOE` i mill Sm³ o.e.; NGL oppgis i **mill tonn**,
ikke volum.

### Den eneste eksplisitte faktoren

```js
const BBL_PER_SM3 = 6.29;   // index.html:385
```

Hardkodet ett sted, i `index.html`. Brukes i alle fire konverteringsfunksjoner
(`index.html:635-642`). Hentescriptet gjør **ingen** enhetskonvertering — det
lagrer kildens tall som de er.

### Den implisitte faktoren — viktig

Alle fire funksjonene multipliserer med `1e6`, også gassfunksjonen:

```js
function oeBoed(oeMillSm3, d)   { return (oeMillSm3  * 1e6 * BBL_PER_SM3) / d; }  // :419
function gasBoed(gasBillSm3, d) { return (gasBillSm3 * 1e6 * BBL_PER_SM3) / d; }  // :425
```

For olje er det trivielt: mill Sm³ × 1e6 = Sm³.
For gass er det **ikke** en enhetsomregning til Sm³ — det er en skjult
oljeekvivalent-konvertering:

```
1 mrd Sm³ gass = 1e9 Sm³ gass
              = 1e9 / 1000  Sm³ o.e.      (bransjestandard 1000 Sm³ gass = 1 Sm³ o.e.)
              = 1e6 Sm³ o.e.
```

**Forholdstallet 1000:1 for gass→o.e. er altså bakt inn i tallet `1e6` og står
ingen steder i koden som en navngitt konstant.** Dette er den enkeltfaktoren som
er lettest å ta feil av ved reimplementasjon.

### Tidsoppløsning og dagnormalisering

Kilden gir **månedlige** volumer, pluss en årsrad (`month=0`) per år.
Alle tall i UI-et vises som **rate: boe/dag**, ikke volum. Divisoren er faktiske
dager i perioden:

- Månedlig: `daysInMonth(år, måned)` via `new Date(y,m,0).getDate()` (`index.html:523`)
- Årlig: `daysInYear` med korrekt skuddårsregel inkl. 100/400-unntak (`index.html:524`)
- Kvartalsvis: sum av dagene i kvartalets tre måneder (`index.html:648-651`)

Faller en rad bort, brukes **30 dager** som nøddivisor
(`index.html:1945`, `1370`, `1374`, `1378`, `1405`). Verdien er vilkårlig, men
treffer bare rader som uansett er tomme.

### Avrunding

- Innsamling: 6 desimaler (`fetch_sodir.py:128`)
- Enkeltfelt-visning: 1 desimal (`.toFixed(1)`, `index.html:1946-1948`)
- Alle andre visninger: 0 desimaler (`.toFixed(0)`)
- Tooltip: `Math.round` (`index.html:4711`)

Merk at `.toFixed()` gir **streng**, som umiddelbart konverteres tilbake med
unær `+`. Avrundingen er altså destruktiv og skjer *før* summering i Excel-eksporten.

---

## 7. Geodata

**Løsningen bruker ingen geodata, har ingen kart, og serverer ingen geometri.**

Det finnes likevel geometri i kilden, og det er relevant ved sammenslåing:

- **Lag 7100 (`field`) er en ekte Feature Layer** med
  `geometryType: esriGeometryPolygon` — feltomriss som polygoner.
- **Koordinatsystem i kilden:** `wkid 4230` = **ED50** (European Datum 1950),
  geografiske grader. Dette er Sodirs historiske datum, ikke WGS84. Ved
  sammenstilling med andre land må det transformeres (ED50 → WGS84 gir typisk
  et skift i størrelsesorden 100–200 m i Nordsjøen).
- **Lag 7300, 7108 og 7114 er rene tabeller** (`type: Table`, ingen geometri).
- Lag 7100 har også `Shape__Area` og `Shape__Length`.

Hentescriptet setter eksplisitt `returnGeometry: 'false'` (`fetch_sodir.py:105`),
og ingen av JSON-filene under `data/` inneholder koordinater.

> **Merk:** ArcGIS' standardverdi for `returnGeometry` er `true`. Frontendens
> fallback-sti satte den ikke, og lastet dermed ned polygongeometri den aldri
> brukte når den falt tilbake til live-API mot lag 7100 (verifisert live: ett
> felt returnerte en ring med 258 punkter). `queryLayer` setter den nå eksplisitt
> til `'false'` (`index.html:565-577`). Tabellagene var uansett upåvirket, siden
> de ikke har geometri.

---

## 8. Forretningslogikk

### 8.1 «Oil» i grafen er ikke oljekolonnen

Dette er den viktigste ikke-åpenbare regelen i hele løsningen.

```js
function oilBoed(oilMillSm3, gasBillSm3, oeMillSm3, d) {   // index.html:537-541
  const gasBoe = (gasBillSm3 * 1e6 * BBL_PER_SM3) / d;
  const totBoe = oeBoed(oeMillSm3, d);
  return Math.max(0, totBoe - gasBoe);
}
```

Parameteren `oilMillSm3` **mottas, men brukes aldri**. Oljeserien beregnes som
*oljeekvivalenter minus gass*. Siden `prfPrdOeNetMillSm3` også inneholder NGL og
kondensat, betyr det at grafens «Oil» i realiteten er **alle væsker**
(olje + NGL + kondensat).

Verifisert numerisk på Johan Sverdrup 2026-06:

```
oil = 2.988533, gas = 0.090489, oe = 3.125740   (mill Sm³ / mrd Sm³)
oe − oil − gas          = 0.046718   ← NGL + kondensat
grafens «Oil» = oe−gas  = 3.035251   = 2.988533 + 0.046718
```

Avviket er ~1,5 % for Johan Sverdrup, men blir stort for kondensatrike gassfelt.

`Math.max(0, ...)` demper tilfeller der gass-o.e. overstiger totalt o.e. på grunn
av avrundingsstøy i kilden.

### 8.2 Equity-justering (eierandel)

Selskapsvisninger vekter produksjon med eierandelen som gjaldt **på det aktuelle
tidspunktet** (`index.html:756-774`):

1. Beregn en referansedato for perioden via `midDate` (`index.html:781-785`):
   - månedlig/kvartalsvis: **den 15. i måneden**
   - årlig: **1. juli** (`Date.UTC(year, 6, 1)` — merk at 6 = juli, 0-indeksert)
2. Finn **første** lisensiærrad der selskapsnavnet matcher og datoen ligger
   innenfor `[from, to]`. `null` tolkes som åpen ende i begge retninger, og
   `to` dekker **hele** den siste dagen, ikke bare midnatt.
3. Del på 100 og multipliser med produksjonen.

Ingen match gir `0` — stille, uten advarsel.

> **Referansedatoen må være UTC.** `fldLicenseeFrom`/`fldLicenseeTo` er
> UTC-midnatt. Ble datoen bygget i lokal tid, ble 1. juli i Norge
> `30. juni 23:00 UTC`, som faller mellom en periode som slutter 30. juni og
> den neste som starter 1. juli. Et eierskifte med virkning 1. juli ga da
> **null allokert produksjon for hele året**, mens feltproduksjonen sto urørt.
> Feilen var usynlig i UTC og rammet kun årlig oppløsning. Rettet i PR #25 —
> se §11.0.

`records.find(...)` tar **første** treff. Finnes overlappende perioder for samme
selskap, vinner den som tilfeldigvis kom først etter sorteringen. Dette er ikke
validert noe sted.

### 8.3 Kvartalsaggregering

Kvartaler bygges kun av månedsrader, aldri av årsrader (`index.html:655-668`).

**Regelen for hvilke kvartaler som tas med er subtil:** et kvartal beholdes hvis
unionen av *alle valgte felt* dekker minst 3 distinkte måneder
(`index.html:667`). Det kreves altså ikke at hvert enkelt felt har alle tre
månedene. Velger man to felt der det ene har jan+feb og det andre har mar, regnes
Q1 som komplett.

Selve verdien er et **dagvektet gjennomsnitt**, ikke et enkelt snitt
(`index.html:673-686`):

```
kvartalsrate = Σ(månedsrate × dager_i_måned) / dager_i_kvartal
```

### 8.4 Filtrering av ufullstendige perioder

`isCompletePeriod` (`index.html:869-884`):

- **Årlig:** inneværende år ekskluderes helt (`+label < nowYear`)
- **Kvartalsvis:** inneværende kvartal ekskluderes til siste måned er passert
- **Månedlig:** returnerer alltid `true` — **inneværende, ufullstendige måned vises**

Asymmetrien er tilsiktet, men udokumentert i koden.

### 8.5 Trimming av ledende nullperioder

`trimLeadingZeros` (`index.html:4608-4616`) fjerner perioder fra starten der
*alle* dataserier er 0 eller mangler. Kalles fra `renderChart`
(`index.html:4747`). Formålet er at grafen skal begynne der produksjonen faktisk
startet. Nullperioder *inne i* eller på slutten av serien beholdes.

### 8.6 Håndtering av manglende verdier

- Innsamling: `None` → `0` for tall (`fetch_sodir.py:123-130`), men
  `None` bevares for datoer (`fetch_sodir.py:133-139`)
- Rader uten `fldNpdidField`/`cmpLongName` forkastes (`fetch_sodir.py:149`, `192`)
- Rader uten `prfYear` forkastes (`fetch_sodir.py:166`)
- Frontend: `|| 0` overalt ved uthenting av måleverdier
- Serier som er null hele veien skjules fra grafen via `hasAnyValue`
  (`index.html:776`, brukt `1407`, `1556`, `1662`, `1709`)
- Felt uten navn vises som `Field <id>` (`index.html:3523`)

### 8.7 Sortering og standardvalg

- **Selskapsliste:** `Aker BP ASA` tvinges alltid øverst, deretter synkende
  reserver, deretter alfabetisk (`index.html:1046-1055`). Kun 22 av 263 selskaper
  har reserver, så resten faller til alfabetisk.
- **Feltliste:** felt der Aker BP er lisensiær sorteres øverst ved oppstart
  (`index.html:4735-4746`).
- **Standardvalg ved oppstart:** modus = `companies`, `Aker BP ASA`
  forhåndsvalgt (`index.html:4748`), `JOHAN SVERDRUP` forhåndsvalgt i feltlisten
  (`index.html:838-839`), og i hub-listen den første huben hvis navn starter med
  `alvheim` (`index.html:825-829`, kalt fra `index.html:4729`). Hub-defaulten
  slås opp på prefiks fordi hub-navn er fritekst og kan endres i
  settings-visningen; finnes ingen treff, står Hubs-viewet tomt.

Dette er ikke nøytral produktlogikk — det er en innebygd preferanse for ett
selskap. Ved sammenslåing bør det parametriseres.

### 8.8 Reserver — utledet produksjon og videreføring av estimater

Reserves-visningen (`index.html:2137-3068`) er den eneste visningen som ikke
bygger på produksjonstidsserien. To utledninger er verdt å kjenne:

**Produsert volum finnes ikke i kilden.** Sodir oppgir opprinnelig utvinnbart og
gjenstående, aldri produsert. Visningen regner `produsert = utvinnbart −
gjenstående`, klemt til minst null (`index.html:2160`). Søylehøyden blir dermed
opprinnelig utvinnbart det året, og splitten viser uttømmingen.

Dette er *ikke* det samme som akkumulert produksjon fra lag 7300, men ligger
nær. Kontrollert for Johan Sverdrup, estimat 2025: 422,017 − 200,597 = 221,42
mill Sm³ o.e., mot 221,93 summert fra månedsradene i `production.json` t.o.m.
2025 — 0,2 % avvik.

**Sodir revurderer ikke alle felt hvert år.** Mangler et felt en årgang,
videreføres feltets forrige estimat i stedet for å telles som null
(`index.html:2087-2135`). Uten dette ville summen over flere felt falle og
sprette tilbake i vilkårlige år uten at noe faktisk hadde endret seg. Før
feltets *første* estimat bidrar det ikke, slik at nye felt kommer inn på det
året de ble estimert. Infoboksen sier fra når videreføring er i bruk.

Konsekvens: velger man flere felt, hopper totalen det året et nytt felt får sitt
første estimat. Det er korrekt oppførsel, men ser ut som en revisjon.

**Estimatserien er ikke revisjonshistorikk for ett fast volum.** Når Sodir
omdefinerer et felt — slår sammen enheter eller flytter en forekomst — endrer
utvinnbart seg uten at noe fysisk har skjedd. USIKKER: jeg har ikke verifisert
et konkret tilfelle av dette i datasettet, kun konstatert at `fldVersion`-serien
inneholder hopp som ikke lar seg forklare av produksjon alene.

**Enhet.** Visningen er den eneste i løsningen som ikke er i boe/dag. Den viser
**millioner fat o.e.**, altså mill Sm³ o.e. × 6,29 uten dagnormalisering
(`index.html:2159-2160`).

### 8.9 Årsvelgerens oppførsel ved periodebytte

`setPeriod` (`index.html:1306-1331`) overstyrer brukerens årsvalg:

- **Til årlig:** setter `yearFrom = 1970`, tømmer cache, henter, og «snapper»
  deretter til første år med faktisk produksjon via `firstYearInCache`
  (`index.html:1284-1304`), som kun ser på årsrader med `oe > 0`.
- **Til månedlig/kvartalsvis:** setter `yearFrom = currentYear - 1`.

Begge veier nullstiller altså et årsintervall brukeren måtte ha satt selv.

### 8.10 Skarvs todelte reserveoppføring i 2018 og 2019

Sodir delte Skarvs volumer på **to oppføringer** i årgangene 2018 og 2019.
Den andre, `fldNpdidField = 33310197`, finnes ikke i noe annet lag og har
dermed ikke noe navn hos Sodir. Den var usynlig i appen — alt feltutvalg går
via `allFields` fra lag 7100 — mens Skarv så ut til å miste en tredjedel av
reservene i to år og så få dem tilbake.

At de to hører sammen er regning, ikke gjetning:

| Årgang | Skarv alene | 33310197 | Sum |
|---|---|---|---|
| 2017 | 109,723 | — | 109,723 |
| 2018 | 60,767 | 48,645 | 109,412 |
| 2019 | 60,245 | 50,817 | 111,062 |
| 2020 | 111,017 | — | 111,017 |

Alle fire fraksjonene faller på plass på samme måte — olje 24,4 → 25,8 →
24,3 → 25,2 og gass 70,3 → 68,9 → 71,5 → 70,6 — og oppføringen finnes i
nøyaktig de to årene Skarv faller. `mergeSplitReserveEntries` slår derfor
radene sammen i `loadFieldReserves`, kolonne for kolonne.

Korreksjonen ligger i frontenden, ikke i innsamlingen: `data/*.json` skal
speile Sodir uendret, slik at en retting fra kilden plukkes opp automatisk
(§4). `SPLIT_RESERVE_ENTRIES` er oppslagstabellen, og den har i dag to
oppføringer (Skarv og Vega, se under).

**Vega Sør (4467609 → Vega 4467595).** Samme mønster: Vega Sør står som eget
felt i reservelaget i årgangene 2007–2010, er nullet i 2011 da det ble slått
inn i Vega, og finnes ikke i feltlaget (FactPages' tabell `field_reserves`
gir navnet). Uten sammenslåingen sto ID-en som egen «hub» («Field 4467609»,
+24 %) i NCS → Hubs → Reserve change, og Vegas hopp i 2011 talte som en
oppjustering (Vega +292,6 % i stedet for +109,5 %; Gjøa-huben +58,9 % i stedet
for +42,7 %):

| Årgang | Vega alene | Vega Sør | Sum |
|---|---|---|---|
| 2009 | 12,074 | 13,070 | 25,144 |
| 2010 | 12,088 | 13,080 | 25,168 |
| 2011 | 23,140 | 0,000 | 23,140 |
| 2012 | 25,169 | — | 25,169 |

Kontroll (2026-11-20): bare disse to ID-ene i `reserves_field.json` mangler i
feltlaget.

Bare årgangene 2018 og 2019 endres. 2 312 andre feltårganger er kontrollert
uendret, og siste årgang (2025) er urørt, så reserve- og profilvisningenes
nåtall er de samme som før.

---

## 9. Frontend

Én skjerm, ingen ruting, ingen tilstand i URL. Alt er i `index.html`.

### Kontroller (topp til bunn)

| Kontroll | Element | Verdier |
|---|---|---|
| Modusvelger | `#modeBtnHubs` / `#modeBtnFields` / `#modeBtnDiscoveries` / `#modeBtnCompanies` (`:260-263`) | **Companies** (standard) |
| Årsintervall | `#yearFrom` / `#yearTo` (`:269-271`) | 1970–inneværende år, **synkende** (`:512`); standard `[år−1, år]` (`:519-520`) |
| Periode | `#btnMonthly/Quarterly/Annual` (`:274-276`) | **Monthly** standard |
| Undervisning | `#viewTabs` (`:281`) | Avhenger av modus, se under |
| Produsert vann | `#waterToggle` (`:286`) | Kun synlig for Oil & Gas utenom Companies (`:1118-1120`) |
| Valg | `#selectFab` → bottom sheet (`:329`, `:356-370`) | Søk, «Select all», «Clear all» |
| Eksport | `#downloadBtn` (`:317`) | Excel (.xlsx) |
| Nullstill | `.topbar-title` (`:246`) | Sidetittelen er en knapp — `resetView` setter alt tilbake |
| Del visning | `#shareBtn` (`:310`) | Kopierer lenke til gjeldende visning |

### Maksbredde

Fra 1148 px sentreres innholdet i en spalte på **1100 px**
(`index.html:259-269`). Under det gjelder ingenting av det, så mobil- og
nettbrettlayouten er uendret.

Topplinjen og kontrollraden har bakgrunnsfarge som skal gå helt ut til
skjermkanten. De sentreres derfor med padding i stedet for maksbredde. Den
flytende velgerknappen og bunnarket følger spalten, ikke skjermkanten.

Elementene deler seg i to: de som er sin egen boks (`.res-table-wrap`,
`.profile-wrap`, `.info-box`) får maksbredde **1100**, mens de som har 12 px
egen padding (`.chart-wrap`, `.dl-row`, `.source-note`) får **1124**, slik at
innholdet deres lander på de samme 1100. Uten det skillet ble grafkortet
12 px smalere på hver side enn kortene under det.

Regelblokken ligger **sist** i stilarket. Flere av elementene setter sin egen
`margin` lenger nede i filen, og uten den plasseringen ville `margin:auto`
tapt mot dem — en mediaspørring gir ikke høyere spesifisitet.

### Nullstilling

Sidetittelen øverst er en `<button>` som kaller `resetView`
(`index.html:1712-1757`). Den setter modus, faner, periode, årsintervall,
vann-bryteren, hub-grupperingen og alle fire utvalgene tilbake til nøyaktig
den tilstanden en ren sidelasting uten hash gir — inkludert
standardvalgene `Aker BP ASA`, `JOHAN SVERDRUP`, Alvheim-huben og alle funn.
Søkefeltet tømmes, bunnarket lukkes, og produksjonscachen nullstilles fordi
årsintervallet endres og cachen er nøklet på det i fallback-modus.

Adressen tømmes ikke eksplisitt: `refresh` kaller `syncUrl` til slutt og
skriver standardtilstanden dit, så en delt visning man har åpnet forsvinner
også fra adressefeltet.

### Delbar lenke

Hele visningstilstanden ligger i **hash-delen** av adressen, og adressefeltet
oppdateres fortløpende av `syncUrl` (kalt fra `refresh` og ved hver
filterendring). Hash er valgt fordi en statisk server leverer samme fil uansett
sti, og fordi hash aldri sendes til serveren.

**Tilbake-knappen.** Navigasjon kaller `markNav()` før endringen, og neste
`syncUrl` bruker da `history.pushState`: bytte av side eller fane, en profil
(også via lenker og radioknappvalg i listen i profilvisningene), et brønn-
eller riggpanel, valgt lisens eller selskap i Licences, og tittelklikket.
Alt annet — periode, filtre, søk, sortering, avkryssing — bruker
`replaceState`, så hvert tastetrykk ikke blir et steg. Standardvalg som settes
etter navigasjonen havner i samme steg. `popstate` leser adressen med
`applyHash` og tegner visningen, som for en delt lenke. Brønn- og
riggpanelet står i adressen på alle sider (`xw`, `xg`); lukkes det med ×,
Close, Escape eller klikk utenfor, går appen ett steg tilbake når panelet ble
åpnet som eget steg, ellers lukkes det på stedet (delt lenke).

Bunnarket (velgeren på smale skjermer) er også et eget steg, med samme adresse
og `history.state.sheet`. Tilbake lukker da arket og beholder valgene som ble
gjort i det; ×, Escape, klikk utenfor og FAB-en går samme steg tilbake
(`dismissSheet`). Velger man ett element i arket (navigasjon), overtar det
valget arkets steg, så tilbake går til forrige valg uten et tomt mellomsteg.

```
#m=companies&v=oe_per_hub&p=quarterly&y=2015-2026&c=Aker+BP+ASA%7EA%2FS+Norske+Shell
#m=hubs&v=reserves&h=Alvheim+hub&g=company
#m=fields&v=oilgas&p=annual&y=1970-2026&f=43506&w=1
```

| Nøkkel | Betydning |
|---|---|
| `m` | modus: `fields`, `hubs`, `companies` |
| `v` | undervisning, f.eks. `oilgas`, `oe_per_hub`, `reserves` |
| `p`, `y` | periode og årsintervall — utelates i reservevisningene, som ikke har tidsakse |
| `f` | felt-ID-er, kommaseparert |
| `d` | funn-ID-er, kommaseparert |
| `h`, `c` | hub- og selskapsnavn, skilt med `~` (`SEP`, `index.html:1598`) |
| `w` | produsert vann på |
| `g` | `company` når hub-reservetabellen er selskapsgruppert |

Felt lagres som **ID**, men huber og selskaper som **navn**. Hub-navn er
fritekst og kan endres i settings-visningen; da faller oppføringen bort ved
åpning i stedet for å peke på feil hub. `applyHash` (`index.html:1820-1912`)
validerer alt mot det som faktisk finnes og ignorerer resten, så en gammel
lenke åpner det den fortsatt kan i stedet for å feile. Verifisert for ukjent
modus, ukjent fane, ukjent felt-ID, omdøpt hub og årstall utenfor
1970–inneværende år.

`applyHash` kalles i `init` etter at felt- og hublistene er bygget og
standardvalgene satt, og overstyrer dem. Finnes ingen hash, returnerer den
`false` og standardvalgene står.

Rundturen er stabil: åpnes en lenke og tegnes visningen, er `stateToHash`
(`:1780-1812`) identisk med hashen som ble åpnet.

`copyViewLink` (`:1914-1929`) legger lenken på utklippstavlen. Utklippstavlen
krever sikker kontekst og kan avvises; da vises lenken i knappen i stedet,
slik at den kan merkes manuelt.

### De nitten visningene

| Modus | Fane | Funksjon | Hva som tegnes |
|---|---|---|---|
| Hubs | Prod per field | `drawFieldsOePerField({ids, scope})` | Én serie per medlemsfelt i huben |
| Hubs | Prod per company | `drawFieldsOePerCompany({ids, scope})` | Én serie per selskap over hubens medlemsfelt, **equity-justert** |
| Hubs | Oil & Gas | `drawFieldsOilGas({ids, scope})` | Stablet Oil/Gas summert over hubens medlemsfelt, brutto |

| Hubs | Reserves | `drawFieldsReserves({ids, scope})` (`:2137`) | Reserver over tid, summert over hubens medlemsfelt. Tabell under: per felt og partner |
| Hubs | Profile | `drawHubProfile` | Faktaark for **én** hub: årlig produksjon per medlemsfelt i grafen (halv bredde) med hubkartet til høyre i samme høyde (`setSideMap` + `fitMapBox`, som i feltarket; `hubMap` med `exactH`, så en håndlaget modell ikke tvinger kartet høyere), og under dem nøkkeltall, selskapsandeler, feltliste, volumer og investeringer |
| Fields | Prod per field | `drawFieldsOePerField` (`:1989`) | Én serie per felt, brutto o.e. |
| Fields | Prod per company | `drawFieldsOePerCompany({ids, scope})` | Én serie per selskap, **equity-justert** |
| Fields | Oil & Gas | `drawFieldsOilGas` (`:1953`) | Stablet Oil/Gas (+Water). Ett felt: 1 desimal. Flere felt: **summert**, 0 desimaler |
| Fields | Reserves | `drawFieldsReserves` (`:2137`) | Stablet gjenstående/produsert per år, **mill fat o.e.** Tabell under: per partner |
| Discoveries | Resources | `drawDiscoveriesPerDiscovery` (`:3990`) | Betingede ressurser per funn, stablet Liquids/Gas. Tabell under: per funn og partner |
| Discoveries | Per company | `drawDiscoveriesPerCompany` (`:4032`) | Samme volumer fordelt på lisensandel, én søyle per selskap. Tabell under: per selskap og funn |
| Discoveries | Maturity | `drawDiscoveriesMaturity` (`:4089`) | Per selskap, stablet på ressursklasse 4F/5F/7F |
| Discoveries | Profile | `drawDiscoveryProfile` | Faktaark for **ett** funn: tittel, nøkkeltall og Sodirs beskrivelse i ett kort, ressurstabellen i det samme kortet og letebrønner i venstre kolonne; eierskap og kart i høyre, med kartet ned til bunnen av venstre kolonne. Eneste visning **uten graf** |
| Fields | Profile | `drawFieldProfile` | Faktaark for **ett** felt: årlig produksjon i grafen (halv bredde) med kartet til høyre i samme høyde (`setSideMap`, `#sideMapCard`, `body.side-map`; `fitMapBox` tegner kartet i boksens format), og under dem nøkkeltall, eierskap, bilde, volumer, Sodirs beskrivelse og investeringer. Felt uten omriss får grafen i full bredde; under 900 px står kartet under grafen |
| Companies | Prod per hub | `drawCompaniesOePerHub` (`:3940`) | Som Prod per field, men feltene summert opp i huben de tilhører. Seriene sorteres synkende etter total produksjon |
| Companies | Prod per field | `drawCompaniesOePerField` (`:3535`) | Én serie per felt, equity-justert |
| Companies | Oil & Gas | `drawCompaniesOilGas` (`:3402`) | Stablet Oil/Gas, equity-justert, **summert over valgte selskaper** |
| Companies | Reserves | `drawCompaniesReserves` (`:4109`) | **Kun gjenstående** reserver over tid, stablet Liquids/Gas, summert over valgte selskaper, equity-justert. Tabell under: per hub og felt |
| Companies | Operated | `drawCompaniesOperated` | Ett selskap (enkeltvalg). Egenandelsjustert netto OE stablet som operert (felt der selskapet var operatør på datoen, fra `data/field_operators.json`, Sodir lag 7110, bygget av `build_field_operators()`) og partner. Tabell under: feltene i siste periode med rolle, andel og produksjon |
| Companies | Exploration | `drawCompaniesExploration` | Letebrønner per spuddår (grupperte brønner, sidesteg slått sammen), stablet operert/ikke-operert, med funnraten (funnbrønner / avsluttede brønner) som linje på høyre akse. Veksler «Wildcats only» (`cw=1`). Klikk på et år viser brønnene i tabellen under (`cy=`). Eierskap og selskapsnavn er som på spuddatoen |
| Companies | Profile | `drawCompanyProfile` | Faktaark for **ett** selskap: årlig egenandelsjustert produksjon per hub i grafen, og under den nøkkeltall, kart, portefølje gruppert per hub, ressurser og en sorterbar lisenstabell |

**Fire av hub-visningene er feltvisninger med hubens medlemsfelt.**

#### Prices-modusen

Normprisene for olje, tidligere den frittstående siden `normpris.html`, som
nå bare sender videre til `index.html#m=prices`. Data fra
`data/normpris_brent.json` og `data/normpris_diff.json` (bygget av
`fetch_normpris.py` fra regnearkene i `data/normpris-raw/`, egen
arbeidsflyt). Fire faner: **Dated Brent** (daglig eller månedssnitt, `pm=1`),
**Differentials** (månedlige differensialer for opptil åtte felt, med
favoritter lagret i nettleseren under samme nøkkel som den gamle siden),
**Gas** og **Oil vs gas** (under). Den tidligere fanen Heatmap er fjernet;
gamle lenker (`v=heatmap`) åpner Oil vs gas.
Periode (`py=2023-2026`) og feltutvalg (`pf`) deles mellom fanene og ligger
i lenken. Korrelasjonsstudien (`normpris-korrelasjon.html`) er fortsatt en
egen side; lenken tilbake derfra peker på Prices. Gasspriser er ikke med.

**Gas** (`drawPriceGas`) viser månedlige gasspriser fra
`data/gas_prices.json`, hentet av `fetch_gas.py` (eget steg i arbeidsflyten,
`continue-on-error`): norsk eksportpris = SSBs eksportverdi / eksportvolum for
naturgass i gassform (tabell 11008, HS 27112100), IMFs «Natural gas, EU»
(TTF-basert, via FRED PNGASEUUSDM) og Henry Hub (EIA RNGWHHD med
`EIA_API_KEY`, ellers FRED MHHNGSP). Norges Banks månedssnitt for USD/NOK og
EUR/NOK brukes til omregning, og 40 MJ/Sm³ som antatt brennverdi
(`GAS_MJ_PER_SM3`). Enhet velges med `pu` (EUR/MWh standard, USD/MMBtu,
USD/boe, NOK/Sm³). USD/boe bruker Sodirs o.e.-omregning (1 000 Sm³ gass =
1 Sm³ o.e. = 6,29 fat), som resten av appen. Daglige hubpriser (TTF, NBP) er lisensierte og er bevisst ikke med.

**Realpriser** (`pr=1`, knappene Nominal / Real på Dated Brent og Gas):
nominell pris × KPI(siste måned) / KPI(prisens måned), med indeksen for
valutaen som vises: USD bruker amerikansk CPI-U (BLS via FRED CPIAUCSL), EUR
euroområdets HICP (Eurostat `prc_hicp_minr`) og NOK SSBs KPI (tabell 14710).
Basisen er alltid siste publiserte KPI-måned for valutaen (`cpiLast`), så
den flytter seg av seg selv når nye tall kommer; måneder etter den får
faktor 1. Indeksene hentes av `fetch_cpi.py` til `data/cpi.json` (eget steg,
`continue-on-error`). Enkeltmåneder som mangler midt i en serie fylles med
snittet av naboene og merkes i `interpolated` (USD 2025-10, som BLS ikke
publiserte). Realkurven er hovedlinjen, med nominell pris som blek linje.
Differentials er differanser og vises bare nominelt.

**Oil vs gas** (`drawPriceOilGas`): Datert Brent mot gasspris, begge i
USD/boe, én observasjon per måned i perioden. Brent er månedssnittet av den
sammenskjøtte dagsserien (`brentMonthly`), gassen regnes om med
`gasConvert(r, kind, 'usdboe')`. Gassprisen velges med `pg` (norsk
eksportpris standard, `eu`, `hh`), og Real realjusterer begge aksene med
amerikansk KPI. To visninger (`po`): **Scatter** med lineær trendlinje
(minste kvadrater, `olsFit`; ligning og R² i infofeltet), punktene blekere
jo eldre og siste måned i oransje; og **Count grid** (`po=grid`), antall
måneder per kombinasjon i intervaller på 5 USD/boe (`OG_BIN`). De tykke
skillelinjene ligger på intervallgrensen nærmest medianen langs hver akse
og deler månedene i fire kvadranter, som telles i tabellen under. I PPT blir
punktgrafen en ekte graf uten linjer med trendlinjen lagt over som figur
(faste akser og plottområde, `spec.markers`), og rutenettet en tabell med de
tykke linjene som cellekanter.

**Forex** (`drawPriceForex`): daglige valutakurser fra Norges Bank
(datasett EXR, `B.<valuta>.NOK.SP`, fra 2000) for NOK, USD, EUR, GBP, SEK,
DKK, CHF og CAD — samme kilde som `nb.html` i `sheffielddivided/convert`.
`fetch_fx.py` henter dem daglig til `data/fx.json` (eget steg,
`continue-on-error`) som kroner per **1** enhet; SEK og DKK, som Norges Bank
oppgir per 100, deles på `10^UNIT_MULT`. Fila lastes først når fanen åpnes.
Krysskurser mot annen basisvaluta B regnes i nettleseren som kurs(X) /
kurs(B), altså B per 1 X (`fxCross`). Venstre side er tabellen (siste kurs og
endring 1D, 1M, YTD, 1Y), høyre side (under på smal skjerm) grafen for
valutaen som er klikket i tabellen; uten valg øverste linje. Lenkeparametre:
`fb` basisvaluta (standard NOK), `fc` valgt valuta, `fp` periode
(`1m`, `3m`, `ytd`, `1y` standard, `5y`, `custom`) og `fd` egendefinert
periode som `ÅÅÅÅ-MM-DD_ÅÅÅÅ-MM-DD`. Faste perioder starter i siste kurs på
eller før referansedatoen (YTD: siste kurs året før), så første punkt er
det endringen regnes fra.

**Interest** (`drawPriceInterest`): styringsrente, inflasjon og
statsrentekurve for Norge, USA, euroområdet, Storbritannia og Sverige.
`fetch_rates.py` bygger `data/rates.json` (eget steg, `continue-on-error`) fra
`data/nb/interest.json` og `data/nb/inflation.json` i
`sheffielddivided/convert` (dataene bak nb.html), og henter i tillegg Feds
målintervall (FRED `DFEDTARL`/`DFEDTARU`; serien er midtpunktet) og hele
Treasury-kurven (convert mangler 2 år). FRED avviser ukjente User-Agent-er,
så scriptet bruker standardverdien. Styringsrentene lagres som
endringspunkter. Kilder: Norges Bank, ECB (innskuddsrenten), Bank of England,
Riksbanken; inflasjon fra SSB (KPI), BLS (CPI-U via FRED), Eurostat (HICP for
euroområdet og Sverige) og ONS (CPI); kurver fra Norges Bank, U.S. Treasury,
ECB (AAA-kurven, med tyske Bund fra Bundesbank som stiplet linje), Bank of
England og Riksbanken.

Tabellen viser siste styringsrente, siste 12-månedersinflasjon, implisitt
realrente (styringsrente − inflasjon, ex post) og statsrentene for 1, 2 og 10
år. Norges Bank publiserer ingen 2-årsrente og Riksbanken ingen 1-årsrente; de
interpoleres lineært mellom nabopunktene (`irYield`) og merkes med *.
Historikkgrafen er månedlig: styringsrenten ved månedsslutt, inflasjonen for
måneden og realrenten der begge finnes. Rentekurvegrafen viser valgt land med
styringsrenten som stiplet linje, eller alle landene. Lenkeparametre: `ic`
land (standard øverste linje, Norge), `ip` periode (`2y`, `5y`, `10y`
standard, `20y`), `ia=1` alle kurvene.

**Konstruksjonen av Datert Brent og skjøten.** Petroleumsprisrådets Datert
Brent for dato *d* er snittet av de **fem neste publiserte Platts Dated
Brent-noteringene (PCAAS00) etter *d*** — ikke *d* selv — rundet til nærmeste
0,05 $/fat med halve opp. Helger får fredagens verdi, og britiske
helligdager (der Platts ikke publiserer) hoppes over. Regelen gjenskaper
serien eksakt for alle 982 dager i perioden okt. 2023–jun. 2026, kontrollert
mot daglige Platts-data levert av bruker (ikke i repoet, lisensiert).

Serien kommer med flere måneders forsinkelse, så grafen skjøtes med EIAs
Brent spot (RBRTE) fra `data/brent_eia.json`, hentet daglig av
`fetch_eia.py` med GitHub-hemmeligheten `EIA_API_KEY` (uten nøkkel, eller
når EIA ikke svarer: samme serie fra FRED, DCOILBRENTEU). `priceSplice`
bruker samme femdagersregel på EIA-prisene for dagene etter Rådets siste
dato (oransje linje); mot Rådets serie gir det median avvik 0,24 $/fat
(2020–2026), mot 1,34 for rå dagspriser. De siste dagene, som ennå ikke har
fem noteringer etter seg, vises som rå EIA-dagspriser (stiplet hale).

Rådets serie starter 1.1.2011. EIA-serien hentes fra 1990 (EIA har den fra
20.5.1987; 1990 er valgt fordi KPI-seriene starter der), og `priceSplice`
skjøter også bakover med samme regel (`head`), for hver kalenderdag fra første
EIA-notering til 31.12.2010. Kontrollert mot Rådets tall for alle 5 660 dager
2011–2026: median avvik 0,17 $/fat, snitt −0,08 $/fat (ingen systematisk
skjevhet), 95 % innenfor 0,88 $/fat; i månedssnitt 0,18 $/fat. Begge skjøtene
tegnes som samme oransje serie, og de inngår i månedssnittet Oil vs gas
bruker, som dermed går tilbake til 2000 der gassprisene starter.

#### PowerPoint-eksport

«Download PPT» (`downloadPpt`) lager en .pptx med grafen som ekte
PowerPoint-graf med innebygde data, via PptxGenJS 3.12.0 fra jsDelivr (ikke
på cdnjs), som lastes ved første klikk. En nettleser kan bare legge tekst,
HTML og PNG på utklippstavlen, så en innlimbar Office-graf er ikke mulig;
fila er veien dit, og grafen forblir ekte når den kopieres videre.
`pptSpecFromChart` leser Chart.js-instansen som vises: stablede eller
side-om-side søyler, linjer, kombinasjoner med høyreakse (`yAxisID: 'y1'`)
og punktgraf (creaming-kurven, der x-verdiene slås sammen og hull spennes
over). Skriptbare farger (uthevet år, bleke prognoser) får full farge.
Visninger uten Chart.js setter `pptSpec` selv (rangeringene i NCS);
`drawChart` nullstiller den. Knappen følger Excel-knappens tilstand via en
MutationObserver, og er skjult i Exploration og Licences. Lysbildet er 16:9
med tittel, undertittel og kildelinje (Sodir eller SSB etter infofeltet).

**Kurv** (`pptBasket`): «Add to PPT» legger grafen som vises i kurven, og
hvert kort med en SVG-figur (kart, kakediagram, `licYearChart`-grafer,
riggtidslinjen, letekartet) får en «+ PPT»-knapp (`pptDecorate`, lagt på av
en MutationObserver) som legger figuren inn som SVG-bilde. SVG-en
serialiseres med de beregnede CSS-stilene lagt inn (`pptSerializeSvg`, bare
der de avviker fra forelder/standard). PptxGenJS lagrer den som SVG med
PNG-reserve, så PowerPoint 365 viser vektorgrafikk som kan konverteres til
figurer. Kortets forklaring legges på lysbildet som fargeruter med tekst,
og noten som fotnote. Kort med søyler bygd i HTML (lisensoversikten og
tildelinger per selskap i Rounds) har `data-ppt-spec` og en grafbeskrivelse
i `pptCardSpecs`, og «+ PPT» gir der en ekte graf. Overlappsmatrisen blir en
PowerPoint-tabell (`kind: 'table'`) med cellefargene blandet mot hvitt og
skrift som krymper med antall selskaper. Kurven lagres i localStorage og lastes ned som én fil
med ett lysbilde per element, i den rekkefølgen panelet viser.

#### Macro → Oil: opplasting av normpris-filer

Tannhjulet i Macro → Oil (`openNpUpload`) laster opp normpris-xlsx til
`data/normpris-raw/`, som ellers måtte pushes for hånd (regjeringen.no ligger
bak Cloudflare).

- **Sjekk i nettleseren** (`npCheck`, ExcelJS): de samme reglene som
  `fetch_normpris.py` — begge arkene, kvartal i tittelen (B2/B1), månedsoverskrifter
  i rad 4 (C–I) som hører til kvartalet, og i verdicellene bare tall, `*`, N/A eller
  tomt. Sammenslåtte celler leses bare i første celle (`npCell`), som openpyxl, og
  flere verdier for samme felt og måned regnes som delperioder. Kontrollert mot alle
  77 filene i repoet: kvartal, antall felt, verdier og Brent-dager er identiske med
  Python-importen.
- **Opplasting** (`npUpload`): alle filene i én commit via Git Data API (blob → tree
  → commit → `PATCH refs/heads/main` uten force; avvises oppdateringen fordi `main`
  har flyttet seg, bygges commiten på nytt, inntil tre forsøk). Filnavn renses til
  `a–z0–9._-`. Samme token som hub-innstillingene (`GH_TOKEN_KEY`).
- **Oppfølging** (`npWatch`): Actions-kjøringen for commiten hvis tokenet kan lese
  den (feil vises med lenke), ellers om `normpris_*.json` har ny blob-sha. De nye
  filene leses rett fra repoet og grafene tegnes på nytt, før nettstedet har hentet dem.

#### Macro → NO power

`drawPricePower`, data fra `data/power.json` (`fetch_nve.py`, som leser nve-løsningen `sheffielddivided/nve`; lastes først når fanen åpnes). Områdevelger Norge / NO1–NO5 (`pw`), periode for prisgrafen (`pz`: 1y, 3y, 5y, all) og enhet (`pe`: €/MWh eller `ore` for øre/kWh). Øre/kWh = €/MWh × EURNOK / 10, med Norges Banks kurs fra `data/fx.json` (snitt av dagskursene i ISO-uken, `pwEurNok`; uker uten kurs får siste kjente ukesnitt). Kursene lastes bare når øre/kWh velges. Omregningen skjer i `pwPrices`, så nøkkeltall, graf og tabell følger samme enhet; uten moms og nettleie.

- Nøkkeltall øverst (`pwStats`): fyllingsgrad og TWh, endring fra forrige uke, mot normal og mot samme uke i fjor (prosentpoeng), siste ukepris, snitt siste fire uker, snitt hittil i år mot samme uker i fjor (timevektet), og avstand til Tyskland (DE-LU).
- Magasingrafen: uke 1–52 for inneværende år og fjoråret, normal = median for samme uke de 20 foregående årene (`POWER_HIST`), bånd = min–maks for de samme årene, som i nve-løsningen. Uke 53 utelates.
- Prisgrafen: ukesnitt for NO1–NO5 og Tyskland (stiplet), valgt område uthevet. Norge = uvektet snitt av NO1–NO5 i uker der alle har pris. Siste uke kan være ufullstendig (timer < 168), merket «week to date».
- Utveksling: netto eksport per utenlandsforbindelse (`flows.net` i `power.json`: ut av Norge minus inn, MW som ukesnitt, fra ENTSO-E A11 via nve-løsningen), stablet per forbindelse med summen som stiplet linje, samme periode som prisgrafen. Norge viser alle ni forbindelsene, NO1–NO4 sine egne; NO5 har ingen kabel til utlandet. Nøkkeltall: netto eksport siste uke (MW) og hittil i år (TWh = MW × timer / 10⁶) mot samme uker i fjor, og egen tabell per forbindelse. Flyt mellom de norske prisområdene er ikke med (`POWER_CONNS`).
- Hydrologi (`hydrology` i `power.json`, fra `docs/hydrologi.json` i nve-løsningen: NVE seNorge/GridTimeSeries, arealsnitt over landcellene i hvert strømområde). `build_hydrology` i `fetch_nve.py` tar bare med hele uker (dager = 7) fra `FIRST_YEAR`, variablene `sno`, `avrenning`, `nedbor` og `temperatur`, regner Norge som arealvektet snitt av NO1–NO5, og regner normalene for uke 1–52 i 1991–2020 ferdig (`normal[omr].sno`, `avrenning_cum`, `nedbor_cum`: snitt/min/maks; `avrenning`, `nedbor`, `temperatur`: bare snitt). Feiler hydrologien, beholdes forrige versjon i `power.json` og resten skrives. I appen: egen rad med tre grafer under de andre (`PW_HYDRO`, `pwHydroCharts`): snømengde (vannekvivalent, siste dag i uka), og avrenning og nedbør summert fra uke 1, alle som magasingrafen (inneværende år, fjoråret, normal stiplet, min–maks som bånd). Tre nøkkeltall (snø mot normal, avrenning og nedbør hittil i år i % av normal; `pwHydroStats`, `pwHydroYear`) gjør at nøkkeltallene nå står i fire kolonner, og en egen tabell per område med snø, avrenning, nedbør og temperatur mot normal og fjoråret. Snø i % av normal vises bare når normalen er minst 10 mm. GWB-modellen bruker korrigert nedbør, så avrenningen kan være større enn nedbøren som vises (særlig NO2 og NO5); det står i kildeteksten. Kilden `senorge` er lagt til i `SOURCES`.
- Tabell per område med de samme nøkkeltallene. Excel-eksporten er magasinserien; PPT tar med pris- og utvekslingsgrafen og de tre hydrologigrafene (med båndet) som ekstra lysbilder.

#### NCS-modusen

Standardvalg: appen åpner på Companies / Prod per hub med Aker BP.
NCS / Production bruker årsoppløsning fra 1970 når man går inn i NCS
(`ncsEnterPeriod`); perioden man hadde ellers settes tilbake når man går
ut, med mindre den er endret i NCS. Discoveries åpner på Per company,
Exploration / Rigs med «MODUs only» på (`xm=0` i lenken slår det av), og
Prices fra året før inneværende år.

Hele sokkelen samlet, uten utvalg (velgerknappen er skjult, `body.ncs`).
Tilstanden ligger i `ncsF` og i lenken (`np`, `nr`, `n1`, `nw`, `ny`, `nk`, `nc`, `na`, `nf`, `ne`, `ns`).

| Fane | Funksjon | Hva som tegnes |
|---|---|---|
| Production | `drawNcsProduction` | Summen av alle felt, olje/gass(/vann) eller OE per havområde (`np=area`), eller OE per operatør (`np=operator`): feltets bruttoproduksjon (100 %) til operatøren på datoen (`fieldOperatorAt`, midt i perioden; årsrader 1. juli), samlet per konsern med `concernKey` og `NCS_OP_ALIAS` (Statoil/StatoilHydro → Equinor, Phillips → ConocoPhillips, Det norske → Aker BP), mens Hydro, Saga og Amoco står for seg til fusjonen. De `NCS_OP_TOP` (10) største i perioden får egen serie, resten «Other operators». Knappen **Total** ved siden av Monthly/Quarterly/Annual (bare i denne fanen, `nt=1`, `drawNcsProductionTotal`) viser samme inndeling som kakediagram over summen i årene From–To, i mill. fat o.e., med tabell over andel og snitt per dag. Summen tas fra månedsradene (operatøren slås opp per måned), inneværende år så langt det finnes tall; vann og scenarioer er ikke med. Perioden beholdes og brukes igjen når Total slås av (`syncPeriodButtons`, `ncsSetTotal`). PPT-eksporten lager en ekte kakegraf (`kind: 'pie'`). Én gjennomgang av radene i stedet for oppslag per periode og felt, men samme regler for gyldige rader, komplette perioder og kvartaler som feltvisningene |
| Reserves | `drawNcsReserves` | Gjenstående reserver per årgang, stablet per havområde, veksler Total OE / Liquids / Gas (`nr`). Startåret velges i nedtrekkslisten (`n1`, standard 2001); merket for omklassifiseringen i 2001 og teksten om årene før 2004 vises bare når startåret ligger før. Tabell: per havområde med endring fra året før, og de 15 største feltene |
| Reserve replacement | `drawNcsReplacement` | Erstatningsgraden (tilført / produsert) som stolper per år, grønne fra 100 % og røde under, med en tydelig strek på 100 % og verdien over hver stolpe. Tilført = gjenstående(y) − gjenstående(y−1) + produsert(y); tilført og produsert står i tooltip og tabell. Produksjonen tas fra årsradene i produksjonsbundelen, så fanen krever bundelen |
| *(flyttet)* Exploration → Activity | `drawNcsExploration` | Ligger nå under Exploration-menyen som fanen Activity (id `yearly`), tegnet i det felles grafkortet (`body.expl-chart` viser det i Exploration-modus; `drawChartView` og `refreshExploration` sender `yearly` dit). Tilstanden er fortsatt `ncsF.vol/from/year` (`nv`, `n0`, `ny` i lenken); gamle lenker `m=ncs&v=exploration` sendes hit. Letebrønner per spuddår: funn (wlbDiscoveryWell), øvrige, tørre, med funnrate og «Wildcats only» (`nw`). Felles graf og tabell med Companies/Exploration (`explYearChart`, `explYearTableHtml`) |
| Companies | `drawNcsCompanies` | Rangering etter gjenstående reserver (siste årgang × dagens lisensandel, `ncsCompanyReserves`), eventuelt pluss betingede ressurser i funn (`nk=all`); etter netto produksjon siste 12 måneder (`nk=prod`, `ncsCompanyProd12`); eller etter reserve life, R/P (`nk=rp`, `drawNcsCompaniesRp`): reservene ÷ (12-månederssnittet × 365,25), i år, med sokkelen totalt som referanserad. Selskaper under `RP_MIN_PROD` (1 000 boe/dag) holdes utenfor R/P. «Licensees over time» (`nk=count`, `drawNcsCompaniesCount`): antall juridiske enheter med andel > 0 i minst én utvinningstillatelse per 31.12 (inneværende år per i dag), med antall operatører som linje, fra `licence_history.json` (`ncsLoadLicHist` laster bare den filen). Tabell per år med selskaper inn og ut; navnebytter og fusjoner teller som ett inn og ett ut. Veksleren «Corporate groups» (`ng=1`) teller konsern i stedet, med `ncsOperatorGroup` (concernKey + `NCS_OP_ALIAS`, samme som Production → By operator); et konsern er operatør når ett av selskapene er det. Sodirs gruppefelt følger stort sett ett selskap og navnebyttene dets og er skrevet på flere måter (OMV/ØMV, BG/BG NORGE, MAERSK OIL/MÆRSK, CONDECO/CONCEDO), så `NCS_OP_ALIAS` slår sammen variantene. Konsern uten navn i `NCS_OP_LABEL` får navnet til selskapet som var lisenshaver sist, uten selskapsform. «Not allocated» telles ikke |
| Fields | `drawNcsFields` | Rangering etter gjennomsnittlig produksjon siste 12 måneder med data, med andel og konsentrasjon (topp 10, antall felt for halve produksjonen). |
| Creaming curve | `drawNcsCreaming` | Creaming-kurve: samlet funnvolum mot samlet antall wildcats, år for år (`nc=year` gir funnvolum per funnår med wildcats som linje). Volum: feltenes utvinnbare volum på feltets funnår pluss betingede ressurser i funn på funnåret. Total eller per havområde (`na=1`) |
| Gas exports | `drawNcsOutage` | To visninger (`nx`): **Outages** (`drawNcsOutages`, tidligere «Gas outage»: Sodirs gassproduksjon over null og tapt volum fra Gasscos hendelser per hub under null) og **Infrastructure** (`nx=infra`, `drawNcsInfra`): tabell over eksportrørene til utlandet (`GX_PIPES`: Sodir-strekninger per rør, oppstart, diameter, lengde målt langs Sodirs trasé, veiledende kapasitet med kilde i `GX_SOURCES`) og kart over hele transportnettet fra `data/pipelines.json`. Klikk på en rad eller et eksportrør i kartet uthever røret (`ncsGxSelect`). Fanens id er fortsatt `outage`, så gamle lenker virker |
| Investments | `drawNcsInvestments` | Investeringer per år og havområde (nominelt), og forventede framtidige investeringer per felt (faste kroner) |
| Forecasts BETA | `drawNcsForecasts` | Passordbeskyttet (`betaGate`, samme passord som Valuation BETA). Sodirs prognoser for samlet produksjon på hele sokkelen fra ressursrapportene 2003–2026 mot faktisk produksjon, som Equinors graf over Wood Mackenzies prognoser. Tallene ligger i `data/sodir_forecasts.json` (mill Sm³ o.e. per år, Sodirs forventede totalproduksjon inkl. uoppdagede ressurser, merket med rapportåret). 2003–2016 er lest ut av vektorgrafikken i rapportenes PDF-er med PyMuPDF (eksakte koordinater, aksene kalibrert fra tallmerkene; 2005 er summen av fire kategorilinjer, 2007 den stiplede totallinjen); kontroll: summen over 20 år stemmer med rapportteksten (2005 og 2007: 4,7 mrd Sm³ o.e.) og med Sodirs egen sammenligning i Ressursrapport 2022, figur 6.3. 2019 (femårsprognose), 2022 og 2024 er Sodirs bakgrunnstall (Excel); 2024 og 2026 er basisscenarioet, 2026 lest av pikslene som `SODIR_SCENARIOS` (stiplet). Faktisk = årsradene i produksjonsbundelen, hele år (om lag 1 % over Sodirs salgstall). Vekslere: enhet mill boe/d eller mill Sm³ o.e./år (`nz=sm3`), horisont 2035/2050 (`n2=2050`), og årganger (`nb`, kommaliste; klikk i legenden, standard `NCS_FC_DEFAULT`). Tabell med prognosen for siste hele år mot faktisk, 2030 og 2035, og lenke til kilden |

**Economy** (`drawNcsEconomy`) bruker SSB-data fra `data/ssb_petroleum.json`,
hentet av `fetch_ssb.py` (eget steg i arbeidsflyten, `continue-on-error`).
Tre tabeller fra SSBs åpne PxWeb-API: 07840 (sysselsatte, lønnskostnader,
produksjonsverdi, bearbeidingsverdi og investeringer per næring 06 / 09.1 /
49.500, fra 1965), 04170 (påløpte investeringer per art fra 1985) og 08050
(investeringsundersøkelsens anslag per år og runde). Veksler `ne`:
`employment` (sysselsatte per næring, stiplet linje ved bruddet i
tjenesteserien 2008–2009, og nøkkeltall siste år), `investments` (påløpt per
art, med siste anslag for de kommende årene som blekere søyler) og `survey`
(hvordan anslaget for hvert år utviklet seg gjennom rundene, med underveksler
`ns=acc` for treffsikkerheten: første anslag mot påløpt fra 1986) og `share`
(olje og gass mot industri, kraftforsyning og bergverk, med andelen som
linje). Treffsikkerheten og andelen bruker tabell 07155, som er den samme
undersøkelsen som 08050, men med næringene ved siden av hverandre og
anslag tilbake til 1986 — uten fordeling på investeringsart. Undersøkelsen
fyller ikke-publiserte anslag med 0; de behandles som manglende. Alt i
løpende kroner, kilde SSB (CC BY 4.0).

Havområdet hentes fra feltfaktaene (`ncsArea`); felt uten område havner under
«Other».
`drawFieldsOilGas`, `drawFieldsOePerField`, `drawFieldsOePerCompany` og
`drawFieldsReserves` tar `{ids, scope}`: `ids` overstyrer feltutvalget og
`scope` gir tittel og infoboks hubens navn i stedet for feltlisten. Tallene er
dermed per definisjon de samme som i feltmodus med de samme feltene valgt —
kontrollert for alle 45 hubene i både årlig og månedlig oppløsning.

«OE per company» krever eierandelene, så `refreshHubs` laster dem for den
fanen akkurat som `refreshFields` gjør i feltmodus.

Merk at Companies-modus **ikke** har en «OE per company»-fane — det er
selskapene man allerede har valgt.

Reserves i Companies-modus viser **bare gjenstående**, splittet i væsker og
gass og summert over de valgte selskapene — på linje med Oil & Gas-fanen i
samme modus.

«Liquids» er `fldRemainingOE − fldRemainingGas`, altså olje + NGL +
kondensat. Det er samme definisjon som «Oil» bruker i produksjonsgrafene
(§8.1), og den er nødvendig her fordi NGL oppgis i mill tonn og ikke kan
summeres med volumkolonnene. `fldRemainingGas` er i bill Sm³, som numerisk er
det samme som mill Sm³ o.e. — samme implisitte 1000:1 som §6 beskriver.

Verifisert mot rådata, Johan Sverdrup årgang 2025:
`200,597 − 4,893 − 192,901 − 0,000 = 2,803`, som er bidraget fra de 1,475 mill
tonn NGL. Identiteten holder for alle felt i datasettet.

 Produsert volum er
utledet av feltets samlede historikk (`utvinnbart − gjenstående`) og lar seg
ikke meningsfullt fordeles på dagens lisensiærer — et selskap som kjøpte seg
inn i fjor har ikke produsert feltets historie. Gjenstående er derimot en
beholdning, og kan andelsberegnes.

Eierandelen slås opp per **31. desember i årgangen**, fordi reserveestimatet
gjelder per årsslutt (`index.html:4309`). Et selskap bidrar dermed kun i de
årene det faktisk var lisensiær, og oppkjøp vises som hopp i serien. Verifisert
eksempel: Aker BPs andel i Johan Sverdrup går fra 11,5733 til 31,5733 med
virkning 2023-01-01 i lag 7108, og selskapets gjenstående reserver hopper
tilsvarende fra 778,5 til 1 764,4 mill fat o.e. mellom årgang 2022 og 2023.

Alle tre reservevisningene har en tabell under grafen. Alle viser **kun siste
årgang** og **kun gjenstående** reserver, delt i Liquids / Gas / Total OE, med
grupper og rader sortert synkende etter total OE. De deler byggeren
`reserveTableHtml` (`index.html:4349-4401`):

| Visning | Gruppe / rad | Eierandel | Funksjon |
|---|---|---|---|
| Companies | hub / felt | ja | `renderReserveTableByHub` (`:4405-4445`) |
| Hubs | felt / partner **eller** selskap / felt | ja | `renderReserveTableByFieldPartner` (`:4511-4570`) |

Hubs-tabellen kan grupperes to veier, med en vekslerad over tabellen
(`hubGroupingToggle`, `index.html:4590-4596`). Valget ligger i
`hubReserveGrouping` (`:4581`) og huskes gjennom en ny `refresh`, men ikke
over en sidelasting — det er et lesevalg, ikke en innstilling. Veksleren
tegner tabellen om alene fra `lastHubReserve` (`setHubReserveGrouping`,
`:4584-4588`); grafen røres ikke. Tømmes tabellen, nullstilles også
`lastHubReserve` (`index.html:1856`), slik at en forsvunnet veksler ikke kan
tegne om et gammelt datasett.

**Andelen betyr forskjellige ting på de to nivåene i selskapsgrupperingen.**
På selskapsraden er den selskapets *beregnede* andel av hele hubens
gjenstående reserver — selskapets OE delt på hubens OE. På feltradene under
er den *lisensandelen* i det enkelte feltet. Bildeteksten sier hvilken som er
hvilken. Selskapsandelene summerer derfor til 100 % av huben, mens
lisensandelene summerer til 100 % innenfor hvert felt.

Eksempel, Alvheim hub årgang 2025: Aker BP står på 77,36 % av huben, satt
sammen av 80,00 % i Alvheim, 61,19 % i Tyrving, 80,00 % i Bøyla, 100,00 % i
Volund, 75,76 % i Vilje og 65,00 % i Skogul.
| Fields | partner (flat) | ja | `renderReserveTableByPartner` (`:4579-4604`) |

Alle tre har en **Share**-kolonne (`opts.shareHead`). Andelen settes kun på
radene der den er definert, og står tom ellers — blant annet på totalraden.

I Companies-tabellen betyr andelen to ting, som i hub-tabellens
selskapsgruppering. På **feltraden** er den de valgte selskapenes samlede
lisensandel i det feltet. På **hubraden** er den deres beregnede andel av hele
huben: equity-justert OE delt på hubens brutto gjenstående reserver, der
nevneren summerer over **alle** medlemsfelt — også de selskapene ikke er inne
i. Det er dét som gjør tallet til en eierandel i huben, og ikke et snitt av
lisensandelene (`index.html:4519-4528`).

Eksempel, Aker BP: Yggdrasil-huben står på 64,87 %, satt sammen av 87,70 % i
Hugin, 50,00 % i Munin og 47,70 % i Fulla. Med Equinor i tillegg stiger
hubandelen til 93,09 %.

I Fields-tabellen er partnerne summert over flere felt, og eierandelen er
feltspesifikk. Er andelen den samme i alle feltene partneren bidrar i —
typisk når bare ett felt er valgt — vises den eksakt. Ellers vises et snitt
vektet med partnerens egen gjenstående OE per felt, merket med `~`
(`index.html:4672-4697`). Eksempel, Johan Sverdrup + Troll: Aker BP står
umerket på 31,57 % fordi selskapet bare er inne i Johan Sverdrup, mens
Equinor står `~34,50 %` som vektet snitt av 42,63 % i Johan Sverdrup og 30,55 % i Troll.

Companies-tabellen er equity-justert som grafen. Hubs- og Fields-tabellene
dekomponerer **brutto** feltreserver på lisensiærene, siden de grafene er
brutto. En gruppe hvis eneste underrad gjentar gruppenavnet får ingen
underrad.

`fieldPartners` (`index.html:4300-4316`) slår opp lisensiærene per 31.12 i
årgangen, med samme datologikk som `getShare` — inkludert at to-datoen dekker
hele den siste dagen. Summerer ikke andelene til 100 %, legges resten på en
rad merket `Unallocated (cross-border share)` (`index.html:4444`), slik at
gruppesummen fortsatt stemmer med grafen.

> Med dagens data utløses den raden aldri: alle 107 felt med gjenstående
> reserver i årgang 2025 har lisensandeler som summerer til 100,00 %, også
> grensefeltene — Sodir fører de britiske partnerne eksplisitt (f.eks.
> `Equinor UK Limited` på Statfjord). Raden er en sikring, ikke en observert
> korreksjon. Merk at dette gjelder lag **7108**; andelene i lag **7114** er
> en annen sak, se advarselen i §5.

`renderChart` nullstiller beholderen ved hver tegning (`index.html:4718`);
`showSpinner` og `setChartEmpty` tømmer den også.

### Funntabellen under companies/reserves

`companyDiscoveryTable` (`index.html:4451-4480`) legger en **andre** tabell
under reservetabellen i Companies/Reserves, med de valgte selskapenes
betingede ressurser per funn. Mellom tabellene står en oppsummering:

```
Remaining reserves      1 548,8
Contingent resources      554,6
Total, million boe      2 103,4
```

Oppsummeringen har en eksplisitt merknad om at reserver har produksjonsvedtak
og betingede ressurser ikke har det, og at totalen er en sum og ikke en
prognose. De to tallene er ikke direkte sammenlignbare, og en tabell som
stiller dem ved siden av hverandre uten forbehold ville invitert til nettopp
den sammenligningen.

Merk at tabellene **ikke** følger med i Excel-eksporten — den eksporterer
`lastLabels`/`lastDatasets`, altså seriene i grafen.

> **Løst:** `fldNpdidField = 33310197` i lag 7113 er **Skarv**, delt ut som en
> egen oppføring i årgangene 2018 og 2019. Se §8.10. ID-en finnes ikke i noe
> annet lag — 7100, 7101, 7102, 7108, 7000 og 7103 returnerer alle null treff
> (verifisert live 2026-10-19) — så den har ikke noe navn hos Sodir og var
> usynlig i appen inntil radene ble slått sammen med Skarv.
> Søsterløsningene bør ikke anta at reservelaget og feltlaget dekker samme
> mengde felt.

«OE per hub» i Companies-modus bruker `hubOfField` fra `data/hubs.json`. Felt
uten oppføring er sin egen hub, så ingen produksjon faller utenfor
grupperingen; summen over hub-seriene er lik summen over felt-seriene.

Hubradene i tabellen under grafen har en **Profile-knapp** som hopper til
hubens egen profil (`openHubProfile`). Knappen settes bare når gruppenavnet
faktisk er en hub i `allHubs` — navnet faller tilbake på `Field <id>` for felt
som ikke er i feltlisten, og et slikt navn er ingen hub. Feltradene og
totalraden har ingen knapp.

`periodTableHtml` deles med «Maturity» i funnmodus, der gruppene er selskaper;
knappen krever at gruppen bærer en `hub`, så den tabellen er uberørt.

Hubnavn er fritekst og kan endres i settings-visningen, så navnet escapes både
som JS-streng og som HTML-attributt på vei inn i `onclick`. Testen dekker navn
med apostrof, `&` og vinkelparenteser.

#### Profile-knapper mellom visningene

Fire visninger lar deg hoppe videre til en profil. Tre av dem er lenker på et
navn i en tabell; den fjerde er en knapp i fargeforklaringen, fordi «OE per
company» ikke har noen tabell å legge en lenke i.

| Fra | På | Til | Funksjon |
|---|---|---|---|
| Hub- og selskapsprofilens feltliste | feltnavnet | feltprofilen | `openFieldProfile` |
| Funnvisningenes tabeller | funnnavnet | funnprofilen | `openDiscoveryProfile` |
| companies/oe per hub, tabellen | knapp på hubraden | hubprofilen | `openHubProfile` |
| **«OE per company», fargeforklaringen** | **knapp per selskap** | **selskapsprofilen** | `openCompanyProfile` |
| Reserves-tabellene i Hubs og Fields | felt- og selskapsnavnet | felt- eller selskapsprofilen | `openFieldProfile` / `openCompanyProfile` (via `fieldId`/`company` på radene i `reserveTableHtml`) |

Fanene «OE per …» heter nå «Prod per …» i grensesnittet; id-ene
(`oe_per_field`, `oe_per_company`, `oe_per_hub`) og dermed delte lenker er
uendret. Profilfanene i Fields og Hubs er, som i Discoveries og Companies,
enkeltvalg: listen viser radioknapper, og `syncFieldSelection` /
`syncHubSelection` snevrer inn til én ved fanebytte.

Den siste gjelder både Fields og Hubs, siden de deler
`drawFieldsOePerCompany`. Legendens oppføringer bærer en `company`, og
`renderChart` tegner knappen når den finnes — de øvrige visningenes legender
er felt, huber eller faste serier som «Oil» og «Gas», og er uberørt.

Alle fire bruker `scrollToTop`, og alle navn som havner i et `onclick` går
gjennom `jsStr` for JS og `esc` for HTML. Legendens etiketter escapes nå også,
noe de ikke ble før — 13 selskapsnavn har `&` i seg.

### Profile

Profilvisningen krever **nøyaktig ett** valgt felt; ellers vises en melding om
å velge ett. Den har ingen tidsakse-kontroller — grafen viser alltid hele den
årlige historikken, uavhengig av periodevelgeren, som derfor skjules.

Grafen stopper ved inneværende år. Sodirs årsrader går for enkelte felt helt
til 2100 som nullrader, og etterfølgende tomme år trimmes bort i tillegg.

**Inneværende år skaleres etter månedene som faktisk er publisert.** Årsraden
dekker bare dem, så deling på et helt år ga en kunstig lav siste søyle selv om
tallene er per dag — Ekofisk falt fra 50 470 i 2025 til 26 539 i 2026, mot
45 692 med riktig divisor. Divisoren er summen av dagene i de månedene som
finnes i månedsradene, og etiketten får månedsintervallet: `2026 (Jan–Jul)`.
Infoboksen gjentar det i klartekst.

På skjermer fra 900 px flyter kortene i **to spalter** (`column-count`,
`index.html:118-121`). Et rutenett ble prøvd først, men kortene er svært
ulike i høyde, og rutenettet låste dem parvis og etterlot store tomrom ved
siden av det høyeste i hver rad — profilen ble 1 627 px høy mot 938 px med
spalteflyt. Målt i Chromium på 1400 px. Under 900 px er alt én spalte som før.

Innholdet ligger i `#profileBox` (`index.html:305`), en egen beholder under
`#chartTable`. `setProfile` er eneste vei inn, og den tømmes de samme tre
stedene som tabellen (`renderChart`, `showSpinner`, `setChartEmpty`).

| Del | Kilde | Funksjon |
|---|---|---|
| Nøkkeltall | `data/field_profile.json` | `profileRow` (`:2415-2427`) |
| Kart | `data/field_outlines.json` + `data/coastline.json` | `profileMap` (`:2728-2739`), via `outlineMap` (`:2457-2620`) |
| Volumer | `data/reserves_field.json` | `profileVolumes` (`:2805-2810`) |
| Eierskap | lag 7108 via `fieldPartners` | `profileOwnership` (`:2862-2867`), via `ownershipPie` (`:2815-2860`) |
| Beskrivelse | `data/field_descriptions.json` | `fieldDescriptions` (`:2429-2440`) |

**Produksjonsstart** finnes ikke i feltlaget. Den utledes av fra-datoen til
den første `Producing`-raden i lag 7101 (`fetch_sodir.py:363-399`).
Kontrollert mot Ekofisk, som skal være **15. juni 1971**. 133 av 142 felt har
en slik dato.

**Kartet** er inline SVG uten noe kartbibliotek: kystlinje, nabofelt i grått,
funn i blekgrønt og feltet selv uthevet, i en enkel ekvirektangulær
projeksjon med cosinus-korreksjon for breddegrad. Utsnittet legges rundt
feltet med margin og låses til minst 1,6° bredde, så små felt ikke zoomes inn
til kontekstløshet.

**Etikettene og oversiktskartet bærer stedsfølelsen.** Uten dem var kartet
nesten kontekstløst — 133 av 141 feltkart har ikke kystlinje i utsnittet i det
hele tatt, og åtte har heller ingen nabo i bildet. Nå navngis de største
omrissene i bildet, det uthevede først og med halvfet skrift, så man ser at
man ligger mellom Oseberg og Brage framfor å se grå former, og et
oversiktskart nede til høyre viser hvor på sokkelen utsnittet er. Snittet er
5,7 etiketter per feltkart. Se «Profilkartene» under for reglene.

To ting holder SVG-en nede. Punkter som havner nærmere enn 1–3 piksler fra
forrige punkt droppes, og ringer som dekker under 4 × 4 piksler utelates helt
— kartet er 560 px bredt, så finere detalj er usynlig. Uten det blir Troll
66 KB SVG; med det er snittet 12 KB per profil og verste tilfelle (Vega, ved
den oppstykkede Helgelandskysten) 40 KB.

`SINDRE` mangler geometri i lag 7100 og får derfor ikke kart. Kortet utelates
i stedet for å vises tomt.

**Volumtabellen** har fire kolonner: original in place, original recoverable,
EUR og remaining. Volumene er i mill fat o.e.

**EUR** er utvinningsgraden — original recoverable delt på original in place.
Den vises bare der kilden har begge tallene, så kondensat- og NGL-radene står
tomme. Verdier over 100 % utelates også: Sodir deler væske i reservoaret
mellom `fldInplaceOil` og `fldInplaceAssLiquid`, og på noen gass/kondensat-felt
ligger nesten alt i den andre kolonnen mens det utvinnbare føres som olje.
Vega gir da 293 %. Det gjelder tre av 142 felt — Vega, Tune og Idun Nord.

Verifisert mot uavrundede kildeverdier: alle 374 viste EUR-celler stemmer, og
nøyaktig de tre tilfellene utelates. Ekofisk får 52,2 % totalt, mot Sodirs egen
formulering «now estimated to be over 50 per cent» i feltbeskrivelsen.

Sodir oppgir NGL som **masse** (mill tonn), ikke volum, så det kan ikke
regnes om direkte uten en tetthet. NGL utledes derfor som **restleddet** av
oljeekvivalenten: total o.e. minus olje, gass og kondensat. Da summerer
kolonnen eksakt, og tallet bygger på Sodirs egen omregning framfor en antatt
tetthet. Verifisert: for alle 142 felt og alle tre kolonnene — 426
kolonnesummer — stemmer radene med totalraden, og ingen NGL-verdi blir
negativ. Gass regnes som ellers i appen, 1 bill Sm³ = 1 mill Sm³ o.e.

**Eierskapet** vises som et kakediagram med legende: gjeldende lisensiærer
sortert synkende, med andel og fargeprikk, og operatøren fra lag 7100 merket
med en etikett. Diagrammet er inline SVG uten bibliotek, som kartet.

Operatøren beholder den grønne fargen; de øvrige tar paletten i rekkefølge,
men hopper over palettens egen grønne, som ellers ligger så nær at
operatørmarkeringen mister betydning. En eneste lisensiær gir sammenfallende
start- og sluttpunkt på buen, så da tegnes hele sirkelen i stedet.

126 av 142 felt har gjeldende lisensiærer og dermed diagram; resten er
nedstengte felt der alle lisensradene har en sluttdato.

Fire ting er generiske og deles av profilvisningene: `outlineMap` tegner et
hvilket som helst omrisssett med vilkårlig mange bakgrunnslag, `ownershipPie`
tar en liste `{name, share}`, `volumeTableHtml` summerer én eller flere
reserverader til én tabell, og `annualProduction` bygger den årlige serien
for ett felt.

#### Profilkartene

Alle fire kartene går gjennom `outlineMap`, som tar **navngitte oppføringer**
(`{name, rings}`) framfor løse ringer. Navnene er det som gjør etikettene
mulige, og det er derfor et felt som er medlem av en hub kan merkes for seg
mens nabofeltene tegnes som ett lag.

Lagene er de samme overalt: felt i grått (`#cbd6e2`), funn i blekgrønt
(`#cfe7db`), og den uthevede oppføringen øverst i visningens egen farge.
`fieldLayer` og `discoveryLayer` bygger de to bakgrunnslagene; et lag uten
synlige omriss i utsnittet tegnes ikke i det hele tatt, så 254 av de 296
kartene viser begge.

**Etikettene** navngir de største omrissene i bildet. Uthevede først og med
halvfet skrift, deretter naboene etter størrelse, høyst sju i alt. Alle ville
blitt uleselig: medianen er sju nabofelt i utsnittet og Ekofisk-området har
29. Hver etikett prøver fire plasseringer — over, under, høyre, venstre — før
den gir opp, og en boks som kolliderer med en allerede plassert hoppes over.
Uten alternativene mistet tette områder nettopp de navnene som betyr mest;
Ekofisk-huben klarte ikke å få plass til «EKOFISK» selv.

To detaljer som koster mer enn de ser ut til:

- Boksbredden anslås til 5,8 px per tegn mot 9 px-fonten. Et lavere anslag
  gjør at navn i kanten skjæres, siden klemmingen mot rammen bruker samme tall.
- Koordinatene avrundes **før** kollisjonstesten, ikke etter. Ellers kan to
  bokser som så vidt gikk klar av hverandre overlappe i den tegnede utgaven —
  det traff «URD» og «VERDANDE» på to av kartene.

**Oversiktskartet** svarer på det etikettene ikke gjør: hvor på sokkelen man
er. Et lite kart nede til høyre viser hele sokkelen fra Skottland til
Barentshavet, med et rektangel der hovedkartet står. Rammen er lon −6…31,
lat 55…74,5 — den dekker alle omrissene (lon 1,5–24,5, lat 56,2–73,5) med god
margin, og strekker seg vest til Skottland fordi et nordsjøfelt gir mer mening
med begge sider av havet i bildet.

Tre ting måtte løses:

- **Vindusrektangelet må ha en minstestørrelse.** Et 1,6°-utsnitt blir under
  3 px på et 70 px bredt oversiktskart, altså usynlig nettopp der det trengs
  mest. Minstemålet er 8 × 8 px.
- **Og en maksimalstørrelse.** En selskapsportefølje kan spenne over mer enn
  oversiktskartet viser; da klippes rektangelet til rammen. Uten det stakk det
  26–74 px utenfor for DNO, Harbour Energy og OMV.
- **Etikettene må holde seg unna.** Hjørnet legges inn i `placed` før
  etikettene plasseres, så ingen havner under oversiktskartet. Det koster i
  snitt én etikett per kart — 5,7 mot 6,6 — og er verdt det.

Kystlinjen tegnes mye grovere enn i hovedkartet (punkter under 3 px fra
forrige droppes, ringer under 5 × 5 px utelates): 10 ringer og ~1,1 KB, mot
77 ringer i full detalj. Et nestet `<svg>` klipper innholdet til rammen uten
`clipPath`.

**`preserveAspectRatio` er `meet`, ikke `slice`.** Kortbredden varierer fra
406 px på mobil til 1 100 px i full bredde, og med `slice` beskjæres utsnittet
i den retningen kortet er trangest — vannrett i to spalter, loddrett i full
bredde. Det tok både omriss og etiketter i kanten: «TROLL» lå 43 px utenfor
rammen. `.pf-map` har derfor `aspect-ratio: 560/230` i stedet for fast høyde,
så elementet følger utsnittet nøyaktig og det blir verken beskjæring eller
tomme striper.

### Hubs: Profile

`drawHubProfile` er hubens faktaark og krever **én** valgt hub. Det som gjør
en hub til en hub er det delte prosessanlegget, så innretningene fra lag 6000
bærer visningen: de står på kartet, i en egen tabell, og operatøren deres er
hubens operatør.

**Grafen** viser hele den årlige historikken med én serie per medlemsfelt,
stablet. Den forteller når hver tilknytning kom på — noe periodevelgerens
vindu i «Oil & Gas»-fanen skjuler. Hvert felt skaleres med sin egen divisor
via `annualProduction`, så inneværende år er sammenlignbart.

Årsaksen er en **sammenhengende rekke** fra første til siste år, ikke bare de
årene som har rader. Feltene starter på ulike tidspunkt, så de fleste årene er
uansett nullfylt for noen av dem — og Sodir mangler årsrader helt for Grane
1997–98, det eneste slike hullet blant de 142 feltene. Feltprofilen beholder
sin egen akse og viser derfor fortsatt hoppet 1996 → 1999 for Grane.

| Del | Kilde | Funksjon |
|---|---|---|
| Nøkkeltall | `field_profile` + `facilities` + `hubs` | i `drawHubProfile` |
| Kart | `field_outlines` + `coastline` + `facilities` | `hubMap` |
| Felt | `field_profile` + `reserves_field` | `hubMemberTable` |
| Volumer | `reserves_field` | `hubVolumes` → `volumeTableHtml` |
| Selskaper | lag 7108 via `fieldPartners` | `hubOwnership` → `ownershipPie` |
| Innretninger | `facilities` | `hubFacilityTable` |
| Transport | `field_descriptions` | `hubConnections` |

**Hubens operatør** er den som driver prosessanlegget, ikke en liste over
medlemsfeltenes operatører — 37 av 45 huber har uansett bare én operatør, men
de åtte andre har tilknytninger operert av andre, og det er verten som driver
huben. `hubHosts` plukker prosessanleggene som fortsatt står, sortert etter
oppstart. Tolv huber har ingen, og da faller visningen tilbake på
medlemsfeltenes operatører.

Feltet **Processing** skiller de tre tilfellene: anlegg i drift listes med
navn, en hub der alle prosessanleggene er fjernet får «— removed», og en hub
som aldri hadde noe på feltet får «Off-field — see below», der «below» er
transportkortet.

**Kartet** uthever alle medlemsfeltene samlet, med de øvrige feltene i grått
og funnene i blekgrønt. Hvert medlemsfelt er sin egen oppføring og får sin
egen etikett, så Ekofisk-huben navngir Ekofisk, Eldfisk, Tor, Vest Ekofisk,
Cod, Albuskjell og Tommeliten A.

Kartet hadde innretningene som prikker en periode. De er fjernet igjen —
anleggene står i tabellen under, og prikkene konkurrerte med omrissene om
oppmerksomheten uten å si hvor huben lå.

**Selskapskortet** viser andel av hubens **gjenværende reserver**, ikke
eierskap i huben. Det siste finnes ikke: lisensandelene varierer fra felt til
felt, så en hub har ingen enkelt eierbrøk. 38 av 45 huber får kake; resten er
nedstengte huber uten gjenværende volum.

**Innretningstabellen** viser alle anleggene, med de fjernede nedtonet —
historikken er halve poenget med en hub, og Ekofisk-huben har 32 fjernede av
64. Kortet er det eneste som ligger over begge spaltene (`column-span: all`,
`.pf-wide`); sju kolonner får ikke plass i en halv spalte.

**Transportkortet** gjengir Transport-avsnittene fra Sodirs feltbeskrivelser.
Det er nettopp de avsnittene `seed_hubs.py` leser for å foreslå hub-mapping,
så de forklarer hvorfor feltene henger sammen.

**Feltnavnene i feltlisten lenker til feltprofilen** via `openFieldProfile`,
som bytter både modus og fane. Samme mekanikk som funnlenkene, og begge bruker
`scrollToTop`.

**Hub-tilhørighet er brukerstyrte masterdata**, ikke Sodir-data, så nøkkeltallene
oppgir hvor mange av medlemskapene som fortsatt står som maskinelt foreslått
(`auto: true`). 46 av 109 tilordninger gjør det i dag.

### Discoveries

Funnvisningene bygger på `loadDiscoveries` (`index.html:1580-1660`), som slår
sammen de tre nye datasettene til `allDiscoveries` (kun funn med ikke-null
betingede ressurser, sortert synkende), `discoveryRes` (volumer totalt og per
ressursklasse) og `licenceOwners` (eier → partnere). `discoveryPartners`
(`:1705-1707`) slår opp partnerne via `ownerKind|owner`.

Alle fire fanene er **tverrsnitt uten tidsakse** — lag 7008 har bare én årgang
— så periode- og årsvelgeren skjules i hele modusen (`isReservesView` dekker
nå `topMode === 'discoveries'`). Enheten er mill fat o.e., som i
reservevisningene.

#### Utvalgsreglene

Funnmodusen har **to** utvalgsregler, og `syncDiscoverySelection` håndhever
dem. De tre listevisningene viser hele porteføljen — den samlede ressursbasen
er poenget med dem — mens profilen viser nøyaktig ett funn.

Reglene slår inn ved **fanebytte** (`setSubView`), **modusbytte**
(`switchMode`) og når funnlisten er lastet (`loadDiscoveries`). Innenfor én
fane står utvalget fritt: avkryssingen i listen og «Clear all» virker som før
og overstyres ikke før man bytter fane.

Standardvalget i profilen er **det største funnet**. `allDiscoveries` er
sortert synkende på o.e., så det første treffet blant de valgte er det
største; kommer man fra et delutvalg, velges det største i utvalget, ikke det
største av alle. Et utvalg som allerede er på ett funn beholdes.

Listen i arket blir en **radioknapp** i profilen — `type="radio"` og
`toggleDiscovery` som bytter i stedet for å krysse av — og «Select all» /
«Clear all» skjules, siden de ikke har noen mening når bare ett funn kan
velges. Arktittelen blir «Select a discovery».

`force`-flagget skiller de to anledningene. Ved fanebytte settes det, og
listevisningene får hele porteføljen tilbake. Ved lasting settes det ikke, og
da beholdes et håndplukket utvalg fra en delt lenke — ellers ville en delt
lenke til to funn i «Resources» åpnet med alle 89. En profil-lenke med flere
ID-er snevres derimot alltid inn til den største av dem.

ID-er som ikke lenger har anslag faller bort før reglene kjører.
`loadDiscoveries` kaller `updateFab()` til slutt: funnene er først kjent der,
etter at `updateFab` allerede har kjørt én gang, og uten kallet sto knappen på
«0 selected» mens tabellen viste alle 89.

`discoveryByCompany` (`:3466-3491`) deles av fanene «Per company» og
«Maturity», og legger andelen som ikke er dekket av kjente partnere på
`Unallocated`, slik at totalen stemmer med fanen «Resources».

#### Fanen Profile

`drawDiscoveryProfile` er funnets faktaark. **Oppsett:** to kolonner i et
rutenett (`.pf-split`). Venstre kolonne har ett samlet kort øverst (tittel med
operatør, havområde og status, nøkkeltall, Sodir-knappen, ressurstabellen og
Sodirs beskrivelse), så Exploration wells (`explLinkCard` setter kortet inn
foran `#explLinkSlot`, asynkront). Høyre kolonne har Ownership øverst og kartet
under (`.pf-fill`), som fyller resten ned til nøyaktig samme høyde som venstre
kolonne — blir høyre kolonne likevel høyest, strekkes det siste kortet til
venstre. Uten kart står Ownership til venstre; `discoveryFitMap`
tegner kartet på nytt med et format (560 × h) som passer boksen, og en
ResizeObserver gjør det igjen når letebrønnene kommer inn eller vinduet endrer
størrelse. Under 900 px blir det én
kolonne med kartet (300 px høyt) etter Exploration wells. Grafkortet med den
gamle tittelen skjules mens arket vises (`body.disc-sheet`). Den krever
**nøyaktig ett** valgt funn, og `syncDiscoverySelection` sørger for at det
alltid er det — se utvalgsreglene over. Meldingen om for mange valgte er
derfor en sikring som i praksis ikke vises.

**Visningen har ingen graf.** Et funn har ingen produksjonshistorikk, og en
søyle per ressursklasse ga ingen innsikt volumtabellen ikke gir bedre — 7 av
de 89 funnene har mer enn én klasse, resten bare én. `setChartNone`
(`:2082-2088`) tømmer grafområdet uten å røre tittelen, rydder bort tabellen
fra forrige fane og slår av Excel-knappen, siden det ikke finnes noe datasett
å eksportere. Tittelen settes fortsatt med `setChartTitle`, men grafkortet er
skjult; den synlige tittelen står i det samlede kortet. Ressursklassene står i
infoboksen nederst.

| Del | Kilde | Funksjon |
|---|---|---|
| Nøkkeltall | `data/discoveries.json` | direkte fra `allDiscoveries` |
| Kart | `data/discovery_outlines.json` + `field_outlines` + `coastline` | `discoveryMap` (`:3601-3613`) |
| Volumer | `data/discovery_resources.json` via `discoveryRes` | `discoveryVolumes` (`:3615-3652`) |
| Eierskap | `data/licence_licensees.json` via `discoveryPartners` | `discoveryOwnership` (`:3659-3672`) |
| Beskrivelse | `data/discovery_descriptions.json` | `discoveryDescriptions` (`:3590-3596`) |

**Nøkkeltallene** kom til ved å utvide `discoveries.json` med fire kolonner fra
lag 7000: `operator` (`cmpLongName`), `wellbore` (`wlbName`, funnbrønnen),
`area` (`nmaName`, havområdet) og `inclIn` (`dscResInclInDiscoveryName`, funnet
ressursene eventuelt er bokført under). Alle 89 har funnår, brønn og område;
88 har operatør, 9 har `inclIn` og 5 er del av et felt.

**Kartet** bruker samme motor som feltkartet: feltene i grått og de øvrige
funnene i blekgrønt, med funnet selv i fullgrønt øverst og navngitt.
`discovery_outlines.json` inneholder bare de funnene som har et ressursanslag
i lag 7008 — hele lag 7000 ville vært 324 KB mot 53 KB, og de øvrige 554
funnene vises ingen steder i appen.

**8 av de 89 funnene mangler omriss** og får derfor ikke kart: Countach S3,
Elgol, 7220/7-CD-1 H, Omega, Alfa, Sigma NE, Sigma og Goliat Nord. Alle er
fra 2024–2025 — Sodir publiserer polygonet senere enn ressursanslaget. Kortet
utelates i stedet for å vises tomt, som for `SINDRE` i feltprofilen.

**Volumtabellen** har én kolonne per ressursklasse funnet har, pluss en
totalkolonne når det er mer enn én. NGL utledes som restleddet av
oljeekvivalenten, nøyaktig som i feltprofilen — lag 7008 har en egen
`dscRecoverableNGL`, men den er **masse** (mill tonn). Kontrollert for alle
34 anslagene som har NGL: forholdet mellom restleddet og kildens NGL-kolonne
ligger på 1,889–1,909 Sm³ per tonn hele veien, altså en ren
masse/volum-omregning. Ingen restledd blir negativt.

Bare de tre betingede klassene vises, som ellers i funnmodusen. To funn har
i tillegg en ikke-betinget rad — 44648 (`2F`) og 17196400 (`0+1`) — og de
volumene utelates her.

**Eierskapet** er utvinningstillatelsens eller forretningsavtaleområdets
rettighetshavere; funnet har ingen egne andeler hos Sodir. Lag 7003
(`discovery_licensee_hst`) har bare selskaps-ID uten andel eller dato, og er
derfor ikke i bruk. Operatøren (`cmpLongName` fra lag 7000) merkes i legenden
når den også er rettighetshaver.

88 av 89 funn får kakediagram. **6407/8-8 S (Calypso)** har ingen
`dscOwnerName` i kilden og dermed verken operatør eller eierkort.

**Beskrivelsen** er tynn: lag 7001 har bare 9 funn på engelsk, mot 142 felt i
lag 7102. Kortet vises bare for dem som har tekst.

#### Vei inn til profilen

Funnavnene i tabellene under «Resources» og «Per company» er lenker til
profilen. `reserveTableHtml` gjør navnecellen til en lenke når raden bærer en
`discoveryId`; funnvisningen setter den på **gruppene** i «Resources» (der
gruppen er et funn) og på **barna** i «Per company» (der barnet er et funn).
De øvrige kallerne — hub- og feltreservene, og funntabellen under
companies/reserves — sender den ikke, og får ren tekst som før. «Maturity»
har ingen funnrader i det hele tatt.

`openDiscoveryProfile` (`:3725-3733`) setter utvalget til det ene funnet,
bytter fane, tegner om og ruller til topps. Uten rullingen blir man stående
midt i en tabell som er byttet ut under føttene. Adressen oppdateres av
`refresh` → `syncUrl`, så en profil man har hoppet til kan deles videre.

Navnene **escapes** nå i `reserveTableHtml`. Det var nødvendig for lenkene, og
retter samtidig 13 selskapsnavn med `&` i (`DONG E&P Norge AS` og liknende)
som tidligere ble lagt rått inn i HTML-en. Hub-navn er brukerredigerbare og
gikk samme vei.

Reserves-visningen skiller seg ut: X-aksen er reserveestimatets årgang, ikke
periodevelgeren, og Y-aksen er mill fat o.e. i stedet for boe/dag. Periode- og
årsvelgeren skjules derfor mens den er aktiv (`index.html:1097`, via
`isReservesView()` `:2022-2028`). Den er også den eneste visningen som ikke
venter på produksjonsdata (`index.html:1745-1751`, `:1765-1770`, `:1822-1827`).

Alle grafer er stablede søylediagram (`stack:'s'`) med delt Y-akse i boe/dag,
felles tooltip med totalsum (`index.html:4703-4727`). Fargepaletten har 10
farger og resirkuleres med modulo (`index.html:442-454`).

Under grafen viser `#infoBox` en tekstlinje som eksplisitt oppgir serier, enhet
og beregningsgrunnlag («Gross field production» vs «Equity-adjusted»).

### Companies: Profile

`drawCompanyProfile` er selskapets faktaark og krever **ett** valgt selskap.
Visningen handler om **dagens portefølje** — historiske andeler hører til
tidsseriene i de andre fanene, og er bevisst utelatt her.

Enkeltvalget håndheves av `syncCompanySelection`, som er enklere enn
funnmodusens: listen er allerede sortert med Aker BP øverst og deretter
synkende reserver, så det første av de valgte er det største. Listen i arket
blir en radioknapp og masseknappene skjules, akkurat som i funnprofilen.

**Grafen** er egenandelsjustert årsproduksjon over hele historikken, med **én
serie per hub**, stablet og sortert med den største huben først. Andelen slås
opp per år med `getShare`, så oppkjøp og salg vises som hopp — samme logikk
som «OE per hub»-fanen, men med fast årsakse i stedet for periodevelgerens
vindu. 215 av 263 selskaper har produksjon å vise; de 48 øvrige får
`setChartNone` og en profil uten graf.

Grafen bygger på **alle** feltene selskapet har hatt lisensrader i, ikke bare
dagens. Et felt som ble solgt i 2015 bidrar til og med 2015 og ikke lenger,
siden andelen slås opp per år — det er produksjonshistorikken, ikke dagens
portefølje. Kortene under viser derimot bare gjeldende andeler.

> **Merk at årstallene er juridiske, ikke geologiske.** Equinor Energy AS har
> tidligste lisensrad i 2018, fordi det er da selskapet overtok radene etter
> navneskiftet fra Statoil. Grafen starter derfor i 2018, ikke på 1970-tallet.
> Det er korrekt gitt dataene — den juridiske enheten hadde ikke andelene før —
> men det er ikke selskapets historie på sokkelen. Av samme grunn er det ikke
> lagt inn noe «på sokkelen siden»-felt i nøkkeltallene.

| Del | Kilde | Funksjon |
|---|---|---|
| Nøkkeltall | `companies` + lisensradene | i `drawCompanyProfile` |
| Kart | `field_outlines` + `coastline` | `companyMap` |
| Portefølje | lisensradene + `reserves_field` | `companyPortfolio` |
| Ressurser | `reserves_field` + funndataene | `companyDiscoveryTable` |
| Lisenser | `licences` + `licence_licensees` | `licenceTableHtml` |

**Porteføljen** er feltene selskapet er lisensiær i nå — lisensrader uten
sluttdato. Prøveproduksjon har ingen slike rader hos Sodir og legges til fra
`TRIAL_PROD_OWNERSHIP`; det er derfor 30 selskaper får porteføljekort mens
bare 29 har gjeldende lisensrader. Feltnavnene lenker til feltprofilen, og
selskapets egne operatørskap merkes i operatørkolonnen.

Tabellen er **gruppert per hub**, sortert synkende etter hubens delsum.
Hubraden bærer selskapets beregnede eierandel av HELE hubens gjenstående
reserver — selskapets o.e. delt på hubens o.e. over alle medlemsfelt, ikke
bare dem selskapet sitter i. Det er samme definisjon som selskapsgrupperingen
i hubenes reservetabell, og den er merket med `~` fordi den er avledet og
ikke en lisensandel. Feltradene viser derimot lisensandelen i det enkelte
feltet, uten markør. En hub som bare består av ett felt får andelen uten `~`,
siden de to da er samme tall.

**Kartet** skiller seg fra de to andre profilkartene på to punkter, begge
fordi en portefølje kan spenne over hele sokkelen mens et felt eller en hub
ligger samlet. Utsnittet får `pad: 1.25` i stedet for 3 — med 3 ble OKEAs ti
felt usynlige prikker i et bilde av hele Skandinavia. Og det uthevede laget
beholder små ringer (`keepSmall`), som ellers droppes under 4 × 4 piksler;
uten det forsvant halve porteføljen.

Hvert felt selskapet sitter i er sin egen oppføring og får sin egen etikett,
så OKEAs kart navngir Draugen, Statfjord, Gjøa, Nova, Brage, Bestla og
Ivar Aasen langs norskekysten.

**Lisenstabellen** lister alle aktive utvinningstillatelser selskapet har en
andel i — Equinor har 333, medianselskapet 37. Forretningsavtaleområder er
ikke med; kolonnene område, fase og gyldighet finnes bare for
utvinningstillatelser.

Infokolonnen sier hva som ligger i lisensen: feltet den eier først, deretter
funnene i den. Av de 540 aktive lisensene har **69 et felt, 175 funn, og 364
ingen av delene** og står blanke. Alle funn tas med, ikke bare de 89 med
ressursanslag — spørsmålet er hvilke funn som ligger der, ikke hvor store de
er — men bare de med anslag får lenke til funnprofilen. Lange lister kuttes
ved tre med «+N more»; PL 050 har 26 funn.

**Sortering** skjer på klikk i overskriften. `licenceSort` holder
`{key, dir}`, `setLicenceSort` snur retningen når samme kolonne klikkes på
nytt, og tegner om `#licenceBox` alene — resten av profilen røres ikke.
Tomme verdier sorteres sist ved stigende rekkefølge (`\uffff` som
sorteringsnøkkel), slik at de drøyt 360 blanke infocellene ikke legger seg øverst.

Porteføljen, ressurskortet og lisenstabellen ligger over begge spaltene
(`.pf-wide`); fem til sju kolonner får ikke plass i en halv spalte.

Det fantes et **Operatorships**-kort med opererte felt og innretninger. Det er
fjernet igjen — opplysningene er allerede synlige som operatørmerker i
porteføljen og i operatørkolonnen i lisenstabellen.

### Nettverkskall per visning

**Normaltilfellet (datafiler finnes):** nøyaktig **19 GET-kall**, alle ved oppstart,
alle statiske filer (`index.html:408-418`):

```
GET data/fields.json
GET data/production.json
GET data/licensees.json
GET data/reserves.json
GET data/reserves_field.json
GET data/discoveries.json
GET data/discovery_resources.json
GET data/licence_licensees.json
GET data/discovery_descriptions.json
GET data/discovery_outlines.json
GET data/field_profile.json
GET data/field_descriptions.json
GET data/field_outlines.json
GET data/facilities.json
GET data/licences.json
GET data/companies.json
GET data/coastline.json
GET data/meta.json
GET data/hubs.json
```

Alle hentes parallelt med `cache:'no-cache'` (revalidering mot ETag).
**Etter dette gjør ingen brukerhandling noe nettverkskall** — all filtrering,
periodebytte og selskapsvalg skjer i minnet. `prefetchAllFields` avbryter
umiddelbart når bundelen finnes (`index.html:4769`).

**Fallback (datafiler mangler):** appen kaller Sodir-APIet direkte:

| Situasjon | Kall |
|---|---|
| Feltliste | 1 kall mot lag 7100 (`:823-825`) |
| Selskapsliste | 1 `returnCountOnly` + N parallelle sider mot 7108 (`:973-987`) |
| Reserver | `queryAllParallel` mot 7114 (`:1029-1032`) |
| Reserver per felt | 1 kall mot lag 7113 (`index.html:2145`) |
| Produksjon | Batcher à 50 felt-ID-er med `IN (...)` mot 7300 (`:873-893`) |
| Bakgrunn | Etter 2 s: batcher à 30 for alle felt (`:4724`, `:4746`) |

Fallbacken har egen sesjonscache i `sessionStorage` med versjonerte nøkler
(`index.html:528-529`), og faller tilbake til en `Map` i minnet hvis
`sessionStorage` kaster — noe Safari med sporingsvern gjør (`index.html:531-549`).

### Hub-innstillinger — appens eneste skriveoperasjon

Tannhjulet øverst til høyre vises kun i Hub-modus (`index.html`, `renderViewTabs`).
Det åpner et fullskjermspanel som redigerer `data/hubs.json`:

- Feltene er gruppert under huben de tilhører. Hub-navnet er et fritekstfelt —
  endres det, følger alle medlemsfeltene med.
- Hvert felt har et «flytt til»-felt med autofullfør på eksisterende huber. Skriver
  du et nytt navn, opprettes huben.
- Settes en hub lik feltets eget navn, **slettes** oppføringen i stedet for å
  lagres. Feltet blir dermed standalone igjen, og følger automatisk med hvis
  Sodir senere endrer feltnavnet.
- Rader merket `auto` er maskinelle forslag fra `seed_hubs.py`. Enhver manuell
  endring setter `auto: false`.

**Lagring går rett mot GitHubs Contents API fra nettleseren.** Appen har ingen
backend, så dette er den eneste måten en endring kan bli gjeldende for alle
uten å innføre hosting. Flyten er:

1. `GET /repos/{owner}/{repo}/contents/data/hubs.json?ref=main` → blob-sha
2. `PUT` samme sti med base64-kodet innhold og den sha-en

Sha-en hentes rett før skriving og fungerer som optimistisk lås: har noen andre
lagret i mellomtiden, avviser GitHub med 409/422 og brukeren får beskjed om å
laste siden på nytt.

> **Token:** brukeren limer inn et fine-grained GitHub-token med
> `Contents: read and write` første gang hen lagrer. Det lagres i
> `localStorage` på brukerens egen maskin og ligger **aldri** i sidekoden —
> repoet er offentlig. Avvises tokenet (401/403), slettes det og brukeren bes
> om et nytt. Repo-koordinatene er fire konstanter i `index.html`
> (`GH_OWNER`, `GH_REPO`, `GH_BRANCH`, `HUBS_PATH`) som må endres ved
> sammenslåing.
>
> Konsekvensen er at **kun personer med skrivetilgang til repoet kan redigere**.
> Alle andre ser gjeldende gruppering, men får en feilmelding ved lagring.

### Excel-eksport

`downloadExcel` (`index.html:4678-4731`) genererer i nettleseren en `.xlsx` med
to ark: **Info** (genereringstidspunkt, periodetype, årsintervall,
databeskrivelse, kildehenvisning) og **Data** (én kolonne per serie, sebrastriper).
Filnavn: `NCS_Production_<Periode>_<fra>-<til>.xlsx`.

Reserves-visningen eksporterer annerledes, siden periodetype og årsintervall
ikke gjelder der. `renderChart` tar `opts.xTitle`, som lagres i `lastXTitle`
(`index.html:4749`); er den satt, heter fila `NCS_Reserves.xlsx`,
Info-arket utelater periodetype og årsintervall, og første kolonne får
overskriften `Year` i stedet for `Period` (`index.html:4805-4808`,
`:4819-4822`, `:4831`). `opts.allTicks` styrer i tillegg at hver etikett vises
på x-aksen (`index.html:4778`).

Eksporten hadde en forskyvningsfeil som er rettet — se §11.0.

---

## 9b. Exploration (letebrønner)

Femte hovedkategori, `topMode === 'exploration'`. Skiller seg fra de andre
modusene: ingen diagram, ingen utvalgsark, og filtrene ligger i selve
visningen (`#explBar`). Faner: **Wells** (liste), **Map** (oversiktskart
som zoomer til filtrert utvalg), **Performance** (letesuksess per selskap), **Ranking** (selskapene rangert over valgte år) og **News**.
Rigs ligger nå under Drilling.
Et klikk på en brønn åpner en detaljvisning (`#wdOverlay`) med kart, eierskap,
nøkkeldata og lenke til pressemelding.

**Data:** `data/exploration_wells.json`, bygget av `build_exploration_wells()`
i `fetch_sodir.py` fra brønnlaget (5000). Bare formål WILDCAT og APPRAISAL;
'WILL NEVER BE DRILLED' droppes. Filen lastes lazily (`loadExploration`).

**Performance (`v=success`, `epRender`):** letesuksess per konsern. Grunnlaget er
avsluttede undersøkelsesbrønner (WILDCAT, grupperte brønner) per spuddår;
avgrensningsbrønner er holdt utenfor. Hver brønn telles med konsernets andel på
spuddatoen (netto brønner, `concernKey` slår sammen Statoil/Equinor, Det norske/Aker
BP osv.). Fire brønner uten eierdata gis operatøren. Mål per konsern (`epAgg`):
netto brønner (og andel operert), netto funnbrønner (`found`), funnrate, netto funnet
volum (`explFoundVolume` × andel), volum per netto brønn, de samme to målene delt på
operert/partner (vises fra én netto brønn i rollen), median brutto funnstørrelse
(funn uten volum utelatt) og væskeandel. Konsernet navngis etter siste juridiske
navn i dataene. Kortene: nøkkeltall for sokkelen, spredningsplott (SVG) med netto
brønner (logaritmisk) mot volum per brønn og sokkelsnittet stiplet, tidsgraf med
glidende vindu for de seks største konsernene i perioden pluss uthevet konsern og
sokkelen (volummålene på logaritmisk akse), og en sorterbar rangeringstabell.
Parametre (`EP_PARAMS`): `pe` siste år (standard i fjor), `pl` vinduslengde (5),
`pm` min netto brønner (3), `pk` mål i tidsgrafen (`vpw`/`rate`/`vol`/`wells`),
`ph` uthevet konsern, `po` sortering.

**Ranking (`v=ranking`, `rkRender`):** selskapene rangert over en valgt periode
(`r0` fra år, `r1` til år; standard de siste fem årene inkl. inneværende, `RK_PARAMS`).
Gruppering (`rg`, `rkKey`): `today` (standard) = konsernet i dag — `ncsOperatorGroup`
pluss oppkjøp/fusjoner i `RK_TODAY`, fulgt i kjede (Lundin/Hess/Marathon/BP → Aker BP,
Neptune/Point → Vår, Wintershall Dea/Chrysaor → Harbour, PGNiG/Lotos → ORLEN, Spirit/
Edison → Sval, Talisman → Repsol, Mærsk → Total, BG → Shell osv.) for hele perioden;
`time` = konsernet på det tidspunktet (`ncsOperatorGroup` alene); `co` = juridisk selskap.
Konsernnavn fra `RK_LABEL`/`NCS_OP_LABEL`; lenken går til det nyeste selskapet i dataene.
Under hvert konsern listes selskapene som inngikk, med eget tall (kortnavn, `rkShort`).
En brønn/lisens telles én gang per gruppe. Én sorterbar tabell per mål, med stolpe delt på operatør/partner
og delt plass ved likt tall; topp 20 med «Show all». (1) Letebrønner (`rkWells`):
WILDCAT og APPRAISAL (grupperte brønner) per spuddår, startet eller avsluttet, der
konsernet var operatør eller rettighetshaver; også operert, netto brønner (andel ved
spud), undersøkelse/avgrensning og funnbrønner. (2) Nye lisenser (`rkLicences`):
lisenser i `licence_all` etter tildelingsdato, telt fra første eierperiode i
`licence_history` (operatør = første operatør); lisenser tildelt mer enn ~ett år etter
rundens første tildeling regnes som utskilt fra eldre lisenser og utelates. Også netto
lisenser og netto areal (opprinnelig areal × andel). Laster `licLoadHistory`.

**Status utledes av datoer, ikke av `wlbStatus`:** planlagte brønner har
`wlbStatus = NULL`, ingen `wlbEntryDate` og kun `wlbEntryDatePlanned`.
Ingen startdato eller startdato i fremtiden gir *planned*; startet uten
sluttdato gir *drilling*; ellers *completed*. En planlagt dato som er passert
markeres med ⚠. Riggtidslinjen tegner slike brønner likevel (se under), siden Sodir
fortsatt regner dem som planlagte, men Sodir oppdaterer ikke datoen når en brønn utsettes.

**Eierskap** fastsettes per spud-dato fra lag 3007 (lisensiærer med
`ValidFrom`/`ValidTo`), ikke fra dagens lisensiærer, for lisenser overdras.
Ikke-startede brønner får dagens eiere. Unike eierlister ligger i `owners`,
og brønnene peker på dem med indeks. Kobling skjer på `wlbProductionLicence`
(lisens ved brønnhodet). Selskapsfilteret treffer operatør og/eller partnere.

**Funnnavn:** `wlbDiscovery` har formatene «35/8-8 S (Camilla Nord)» og
«16/4-6 S Solveig». `explDiscoveryLabel` henter navnet ut. Funnnavnet erstatter
brønnnavnet for alle brønner som hører til et funn, også avgrensningsbrønner;
brønnnavnet står som undertekst. Bare i sammendragsteksten skilles selve
funnbrønnen (`wlbDiscoveryWellbore = YES`) fra de øvrige.

**Grener grupperes til én brønn:** Sodir regner sidesteg og re-entries («S»,
«A», «R2») som egne brønnbaner. `explGroup` grupperer dem på `wlbWell` (kolonnen
`well`), og resten av visningen jobber med disse gruppene: 2176 brønnbaner blir
1779 brønner. Gruppen har id-en til den eldste grenen, og `explById` slår opp
fra hvilken som helst grens id, så lenker med `xw=` til en side­gren fortsatt
virker. Status er *drilling* hvis en gren bores, *planned* hvis alle er
planlagt, ellers *completed*. Resultatet er det beste blant de avsluttede
grenene (oil/gas > oil > gas > shows > dry), startdato er den eldste og
sluttdato den siste. Detaljvisningen har en tabell over grenene. Riggfanen
bruker brønnbanene, ikke gruppene, siden et sidesteg kan bores av en annen
rigg enn hovedhullet.

**Investeringer per felt:** `data/field_investments.json` (bygget av
`build_field_investments()`) har årlige historiske investeringer per felt fra
årsradene i produksjonsprofilene (lag 7300, `prfInvestmentsMillNOK`, nominelle
MNOK; nullår utelatt) og Sodirs anslag for gjenstående framtidige investeringer
(lag 7107, `fldInvestmentExpected` i faste kroner for `fldInvExpFixYear`).
Selskapsprofilen viser det samme egenandelsjustert, gruppert per hub
(historikk med andelen midt i året, framtidig anslag med dagens andel).
Beløp skrives «NOK 45.8 bn» (`nokBn`).
Felt- og hubprofilen viser dem i kortet «Investments» (`investmentCard`):
søyler per år (for huber stablet per medlemsfelt, med tabell per felt) og det
framtidige anslaget som eget nøkkeltall, ikke i grafen, siden prisgrunnlaget er
et annet. Sodir har 52 negative årsbeløp (korreksjoner, f.eks. Fram 2013:
−0,17 mrd kr). `licYearChart` stabler derfor hver verdi etter fortegn —
positive oppover, negative nedover fra nullinjen — og viser negative
hjelpelinjer bare når det er minst 14 px plass til tallet. Serier merket `neg`
(lisenstransaksjonene) har positive tall som tegnes nedover, som før.

**Riggfakta:** `data/rig_facts.json` (bygget av `build_rig_facts()`) har
Sodirs innretningsdata for alle flyttbare innretninger og de faste som borer
(boring blant funksjonene, eller navnet står som rigg i brønndataene): type
(`fclKind`), fast/flyttbar, ansvarlig selskap (`fclCurrentRespCompanyName`,
operatøren for faste), fase, flagg og FactPages-lenke. «In service» er første
`fromDate` med fasen `IN SERVICE` i fasehistorikken (lag 6002), siden
`fclStartupDate` er tom for flyttbare innretninger. Riggprofilen viser dem i et
faktakort øverst (`rigFactsCard`), slått opp på riggnavnet uten hensyn til
store og små bokstaver. To spørringer (MOVEABLE og FIXED) i stedet for én med
`OR … LIKE '%…%'`, fordi Sodirs brannmur avviser den siste.

**Utviklingsbrønner i riggoversikten:** `data/rig_wells.json` (bygget av
`build_rig_wells()`) har produksjons- og injeksjonsbrønner fra de siste to årene,
bare med det riggtidslinjen trenger. Jordprøver og observasjonsbrønner er
utelatt. Sodir har *ingen planlagt startdato* for utviklingsbrønner, så de
dukker opp først når boringen har startet; bare letebrønner tegnes som
planlagte. Sluttdato rapporteres med etterslep (statusen er
`ONLINE/OPERATIONAL` fra første dag), så frontenden (`loadRigWells`) tolker:
uten sluttdato og startet de siste 60 dagene = «mulig pågående» (grønn,
stiplet); uten sluttdato og eldre = tegnet med typisk lengde på 21 dager
(stripet). Faste plattformer (`wlbDrillingFacilityFixedOrMove = FIXED`) er
skjult som standard og slås på med en bryter. Tilstanden ligger i hashen som
`xd=0` (uten utviklingsbrønner) og `xf=1` (med faste plattformer).

**Kampanjer og overlappsregelen (`planRigBars`):** en rigg bor bare én brønn om
gangen, men Sodirs startdato er ofte en forboring — riggen går videre og kommer
tilbake for å fullføre — og mange brønner mangler sluttdato. Tidslinjen skal
ikke ha overlapp, og regelen er per rigg:

1. **Kampanje:** utviklingsbrønner på samme felt, med høyst 30 dager mellom
   dem, er én kampanje, også når den har brønner uten sluttdato eller en som
   bores nå. En kampanje vises som én strek med feltnavnet. En brønn uten felt
   står alene. Har kampanjen en «mulig pågående» brønn, tegnes den blå fram til
   den brønnen starter og grønn stiplet derfra.
2. **Sluttdatoen er master:** letebrønner og kampanjer med rapportert slutt
   sorteres på slutt, og en start som ligger før forrige slutt flyttes til den.
   En kampanje som fortsetter etter en letebrønn i samme område starter
   dermed der letebrønnen sluttet (Munin etter 30/11-16 på Deepsea Stavanger).
3. **Forboring uten rapportert slutt:** en kampanje der ingen brønn har
   sluttdato starter etter aktiviteten den ligger inne i, og slutter der
   neste aktivitet på riggen starter, høyst 60 dager. Uten neste aktivitet
   er lengden 21 dager, men aldri forbi i dag. Den tegnes stripet.
4. **Etterbehandling:** kampanjer på samme felt som nå ligger rett etter
   hverandre (høyst 30 dager) slås sammen, for eksempel en forboring og
   kampanjen den hørte til (Irpa på Transocean Norge).

Regelen kjøres på det fulle settet *før* filtrene, så en brønn som filtreres
bort ikke gir feil starter på resten, og planlagte brønner justeres ikke.
Resultatet er kontrollert uten overlapp på alle rigger (2267 streker).
Detaljvisningen viser kampanjens brønnbaner med Sodirs egne datoer. Det som
gjenstår av overlapp i tegningen er bare klipping mot venstre kant av
vinduet.

**Riggkontrakter, `import_fleet_report.py` → `data/rig_contracts.json`:** kontrakter
fra riggselskapenes fleet status reports. Sodir har ingen planlagte datoer for
utviklingsbrønner, så kontraktene er det eneste som viser hvem som har riggen
framover. Rapportene kommer hvert kvartal eller oftere, som PDF i hvert selskaps
eget format. PDF-ene leses inn for hånd når en ny rapport er lastet ned
(`python import_fleet_report.py rapport.pdf [flere.pdf] [--dry-run]`). Hvert selskap
har sin egen leser (`READERS`): Noble og Transocean. Odfjell og COSL har ingen
rapport, bare en grafisk tidslinje på nettsiden; de leses av den daglige jobben
(`python import_fleet_report.py --web [odfjell] [cosl]`, `continue-on-error`), og
uten endringer på sidene skrives ingenting, så kilden beholder datoen da
tidslinjen sist endret seg. Feiler en side, beholdes forrige datasett.

*Fila:* `contracts` er en liste med én rad per kontrakt eller opsjon: `rig`
(Sodir-navnet), `client`, `location`, `kind` (`firm`/`option`), `start`/`end` (ISO,
utledet av rapportens `startText`/`endText`: måned gir første/siste dag i måneden,
kvartal første/siste dag i kvartalet, «Mid 2027» mai–august), `precision`, `dayrate`
(USD/dag eller null, med `dayrateText`), `note` (rapportens kommentar), `contractor`
og `source` (nøkkel i `sources`, med rapportdato). `rigs` har riggdata fra siste
rapport (design, byggeår, vanndybde). Bare rigger Sodir kjenner (`rig_facts.json`)
tas med, men med alle kontraktene deres, også i utlandet, så det synes hvor
riggen er.

*Noble-leseren:* tabellsidene («Fleet Contract Status») leses med pdfplumber på
ordposisjoner, med kolonnegrenser fra overskriften. Riggnavn, sted og kunde står
sentrert over flere rader, så hver rad arver nærmeste tekst innenfor riggen, og
kommentaravsnittene går til raden nærmest midten. Tidslinjesidene gir opsjonene:
lyseblå stolper (mørkeblå er fast periode), regnet om fra x-posisjon med
månedsrutene øverst. En opsjon knyttes til kontrakten den følger. Faste stolper
som ingen tabellrad dekker, er avsluttede kontrakter rapporten ikke lister lenger,
og tas med som historikk med kunde «Undisclosed».

*Transocean-leseren:* én tabell over hele flåten med én linje per kontrakt
eller opsjon (status Firm, Priced Option(s), Out of Service, Stacked), datoer
(måned) og dagrate per linje. Kolonnene avgrenses midt mellom overskriftenes
sentre; riggnavnet står bare på første linje. «Out of Service» (verft,
mobilisering) og stablede rigger tas ikke med. NB: rapporten sier at innholdet
ikke skal publiseres eller videreformidles uten Transoceans samtykke.

*Odfjell (odfjelldrilling.com/our-fleet):* serverrendret HTML. Per rigg en
stolpe av perioder (`contract`, `option`, `available` = «continued optionality
under frame agreement», `empty`) med bredde i prosent, og årsmerker under.
Etter temaets CSS har alle merkene unntatt det siste lik bredde og det siste
bredde 0, så stolpen går fra 1. januar første år til 1. januar siste år.
Breddene er avstanden mellom påfølgende sluttdatoer: Deepsea Stavanger har
−47,6 % og 147,6 %, en kontrakt som sluttet før stolpen starter. Nettsiden
oppgir bare «Current client», som settes på kontrakten som løper i dag (eller
den første kommende); de andre får «Undisclosed». WordPress-API-et
(`/wp-json/wp/v2/rig`) har ingen datoer. Navn som skiller seg fra Sodirs står i
`WEB_ALIAS` (Deepsea Mira → WEST MIRA, Hercules → WEST HERCULES).

*COSL (cosl.no):* tidslinjen tegnes av et skript med én status per år:
`booked`, `options`, `partial-booked` (`bookedPercentage` % fast fra venstre,
resten opsjon) og `alternate-booked-right` (`alternateBookedPercentage` % ledig
fra høyre, resten opsjon). Alle år er skravert som opsjon i CSS-en med mindre noe
dekker dem. Klient og sted står i teksten over hver tidslinje og antas å gjelde
hele den faste perioden.

Datoene fra grafene er omtrentlige (`precision: chart`, vist med ~). Kontrakter
som løp allerede da grafen begynner, har `startOpen: true` og vises «before
Jan 2026»; de tegnes fra venstre kant. Når grafen flytter seg til neste år,
matches de på overlapp i stedet for startdato, og den tidligste kjente starten
beholdes, så historikken ikke går tapt. Kundenavn normaliseres (`clean_client`:
«A/S Norske Shell» → Shell, «Vår Energi ASA» → Vår Energi).

*Kobling til Sodirs selskaper:* rapportene bruker kortnavn («Aker BP»,
«Equinor»). `link_companies` i importskriptet gir hver kontrakt feltet
`companies` med Sodirs selskapsnavn fra data/companies.json: kjente kunder står i
`CLIENT_COMPANY` (Aker BP → Aker BP ASA, Equinor → Equinor Energy AS,
ConocoPhillips → ConocoPhillips Skandinavia AS osv.); andre kobles til det aktive
selskapet hvis navn begynner med kundenavnet, operatører først. Delte kunder
(«Harbour Energy / OMV») kobles til begge; bp, Undisclosed og Various kobles ikke.
Koblingen kjøres ved hver import, også for manuelle rader, og skriptet lister
kunder uten kobling. Selskapsfilteret i riggtidslinjen (`contractForCompany`)
treffer når et av selskapene inneholder filterteksten eller er i samme konsern
(`concernKey`), så en rigg med bare en kommende kontrakt for selskapet (Noble
Claus Bachmann for Aker BP) kommer med.

*Historikk og fletting:* samme rigg, kunde og type med start innenfor 150 dager er
samme kontrakt og oppdateres. En kontrakt som er avsluttet før den nye rapporten,
blir liggende. En kommende kontrakt som er borte fra rapporten, er endret eller
kansellert og fjernes. En eldre rapport kan leses inn i etterkant og legger da bare
til kontrakter som var avsluttet før den nyeste.

*Manuelle rader* (pressemeldinger, selskaper uten rapport) har en kilde-id som
begynner med `manual` og beskrives i `sources` med `title` og `date`, f.eks.
`manual-saipem` for Scarabeo 8 (Saipems meldinger og Q1 2026-presentasjonen:
Aker BP fra januar 2023 til mars 2029, utøvde opsjoner og forlengelser som egne
rader). Skriptet rører dem aldri. Riggprofilen og tabellene slår sammen
påfølgende kontrakter med samme kunde (høyst 45 dager mellom) til én periode i
statusteksten («until Mar-29»).

*Visning:* riggtidslinjen tegner kontraktene som en stiplet forlengelse av
riggens linje: fra kontraktens start, eller fra der den siste kjente aktiviteten
slutter hvis det er senere (planlagte brønner og den stiplede «pågående»-delen
medregnet), til kontraktens slutt,
med kundens navn; opsjoner er prikket og lysere. Avsluttede kontrakter vises ikke
i grafen (historikken står i riggprofilen). Påfølgende kontrakter hos samme kunde
(høyst 45 dager mellom) blir én stolpe, med alle i verktøytipset sammen med
dagrate og kommentar. Datoene er ofte bare måned eller kvartal, så kontrakter som
følger hverandre overlapper i rapporten (DNO og så ConocoPhillips, begge Q3-27);
`contractBars` tegner den neste fra der den forrige slutter. Tidsaksen strekkes
til siste kontrakt, høyst to år fram (`CON_AHEAD_DAYS`). En rigg uten brønner i
vinduet får en rad når den har en
kontrakt på norsk sokkel i perioden. Riggtabellen og Fleet-tabellen har kolonnen
«Contract» (kunde og «until …», eller «free» og neste kontrakt), og riggprofilen har
kortet «Contracts» (`rigContractCard`) med status, riggdata og alle kontraktene,
avsluttede i grått. Bryteren «Contracts» slår kontraktene av (`xk=0` i hashen).

**Riggposisjoner (AIS), `fetch_rigs.py`:** to nye faner i Exploration — *Fleet*
(kart og tabell over alle rigger nå) og en *riggprofil* som åpnes ved klikk på
en rigg (Fleet, riggtidslinjen eller riggtabellen). Profilen har kart med spor og
opphold, avspilling (spill/pause, fire hastigheter, tidsslider, periode) og en
liste over oppholdene. `xg=<rigg>` i hashen åpner en profil direkte.

*Kilder, alle åpne uten innlogging og med `access-control-allow-origin: *`:*
Kystdatahuset (`kystdatahuset.kystverket.no/ws/api`, flyttet fra
`kystdatahuset.no`). `tracks/for-ships/by-mmsi` er rask og kompakt (15-minutters
segmenter, bare mens skipet beveger seg), men går bare til siste månedlige
innlasting, i dag flere uker bak. `ais/positions/for-mmsis-time` har alle
meldinger og går ca. to uker bak, men databasen tåler bare vinduer på inntil ca.
6 dager og svarer ellers «53300 too many clients» / «connection pool exhausted»;
manglende dager gir «42P01 relation does not exist». `ais/realtime/geojson` gir
alle skip nå (4 MB, 5 s) inkludert AIS-destinasjon (skrevet av mannskapet og
rotete). BarentsWatch-historikken (siste 14 dager) krever registrering og er
ikke tatt i bruk. Dekningen er norsk økonomisk sone, Svalbard og Jan Mayen.

*Hvorfor statiske filer, ikke oppslag fra nettleseren:* historikken er for treg
og ustabil til live-bruk, og sporene har hull. Den daglige jobben henter derfor
og skriver `rig_tracks.json` (veipunkter `[t, lon, lat]`, opphold, hull; tider er
minutter siden 1970) og `rig_now.json`. Stillestående rigger har få punkter, så
avspillingen interpolerer lineært mellom veipunktene. `rig_log.json` er
arbeidsfila med tynnede posisjoner utover det sporene dekker; steget har et
tidsbudsjett og fortsetter neste kjøring, og feiler det, committes Sodir-dataene
likevel (`continue-on-error`). Hullet mellom siste innlastede dag og i dag fylles
av dagens øyeblikksbilde, så en forflytning i det hullet vises som en rett,
stiplet linje.

*Omdøpte rigger:* Sodirs brønndata bruker navnet riggen hadde da brønnen ble
boret, så Deepsea Bollsta (omdøpt til Deepsea Bergen; Sodirs innretning heter
DEEPSEA BERGEN) dukket opp som to rigger. `RIG_RENAMED` i index.html (tidligere
navn → dagens) brukes på `rig`-kolonnen i exploration_wells, rig_wells og
field_wells (Drilling performance) når de lastes (`canonRigColumn`), og på
navnet i riggprofilen og Fleet-tabellen (`rigCanon`). Riggen er da én rad, én
rigg og én profil. AIS-sporene ligger fortsatt under DEEPSEA BOLLSTA i
rig_ais.json med DEEPSEA BERGEN som alias; `planRigBars` regner dagens navn som
hovedoppføringen, så «bare AIS»-oppholdene vises. Nye navnebytter legges inn i
`RIG_RENAMED`.

*Identifikasjon:* `data/rig_ais.json` kobler Sodirs riggnavn til MMSI/IMO. Navnesøk
i AIS-registeret ga treff på 22 av 24, men tre ga småbåter (Askeladden, Askepott,
Linus; riktig skip har lengde > 80 m og IMO ≠ 0), COSLInnovator har to MMSI, og
Deepsea Bergen og Bollsta er samme skip (`alias`). Fila rettes for hånd.

*Opphold* (`build_rig`): punkter innenfor 1 km av et ankerpunkt i minst 6 timer er et
opphold; oppholdene på samme sted slås sammen når hullet er under 48 timer;
bevegelsen mellom dem forenkles (Douglas-Peucker, 0,003°). Stedsnavn: havn
(innen 3 km, fra Kystdatahusets lokasjonsliste), ellers brønn (1,2 km), ellers
innretning/felt (2,5 km), ellers posisjonen. Tilstanden i Fleet (`rigState`) er
«on location» (opphold på felt eller brønn), «under way» (over 1,5 knop), «at quay»,
«at sea» og «no recent AIS» (siste melding over tre dager gammel).

**AIS som fasit for riggtidslinjen (`aisPlace`, `planRigBars`):** der riggen har
AIS-opphold avgjør oppholdet når en aktivitet startet og sluttet; reglene i
avsnittet over gjelder bare det som ikke lar seg koble til et opphold. Bar med
en tynn mørk linje øverst er AIS-målt.

- *Kobling:* en letebrønn kobles til oppholdet som har brønn-id-en sin i `wells`
  og overlapper i tid (± 5 dager). En utviklingskampanje kobles til opphold på
  feltet med samme navn (normalisert, innen ± 30 dager av kampanjen). Passer
  ikke navnet (Irpa ved Dvalin, Alve ved Norne) tas oppholdet på et felt eller
  en brønn som overlapper mest i tid, minst tre dager. På dagens data koblet 48 av
  50 kampanjer på navn og alle 40 letebrønnene på brønn-id.
- *Fordeling:* oppholdet gir ytre grenser, og Sodir bestemmer rekkefølgen
  inni det (sluttdato sorterer). Første aktivitet starter når riggen kom, siste
  varer til den dro (eller til nå), og de i mellom slutter på sin rapporterte
  sluttdato, begrenset til oppholdet. Ukjent slutt deler resten likt. Første
  opphold i datavinduet kan starte opptil 21 dager før vinduet, ved Sodirs start,
  siden vi ikke vet når riggen kom.
- *Kampanjer:* et opphold på kampanjens felt uten egne brønner (riggen flyttet
  mellom malene) får nærmeste opphold sine brønner. Etterfølgende AIS-biter på
  samme felt slås sammen når det er under 20 dager mellom dem og ingen
  letebrønn, havneanløp eller annet opphold ligger imellom.
- *Bare AIS:* opphold ingen aktivitet forklarer vises som bleke bar (havn fra ett
  døgn, ellers fra tre dager), i hullene mellom de andre. De skjules når et
  filter (selskap, søk, formål) er satt, og kan slås av med «Port calls & other
  stays» (`xo=0`). Klikk på en slik bar åpner riggprofilen og hopper til oppholdet.
- *Prioritet:* AIS-målt går foran regelbasert, regelbasert foran bare AIS. Den
  som taper trimmes, og en aktivitet som havner helt inni en AIS-bar skjules
  (tallet står under grafen). Resultatet er kontrollert uten overlapp på alle rigger.
- *Fallback:* rigger uten AIS, og tid før AIS-vinduet (fra 1. juli 2025), bruker
  de gamle reglene (kampanje, sluttdato er master, forboring til neste aktivitet).

*Mulig videre arbeid:* ankomstsignal for planlagte brønner (riggen ligger ved den
planlagte posisjonen), og å vise Sodirs egne datoer ved siden av de AIS-målte.

**Planlagte brønner fra selskapene (Exploration → Wells → «Company plans»):**
Selskapene legger ofte ut boreplaner lenger fram enn Sodir har brønnene. De
legges inn for hånd i `data/exploration_planned_manual.json` (`explPlans`),
via panelet `pwPanel` (`openPlanPanel`, `planEdit`, `planSave`, `planDelete`),
som skriver fila rett til GitHub med samme token som brønnavnene (`planWrite`
leser fila på nytt rett før skriving). Felter: `name`, `operator`, `licence`
(normalisert til Sodirs form med `planLicence`: «PL 1014» → «1014», «37» → «037»),
`purpose` (WILDCAT/APPRAISAL), `when`, `rig`, `well`, `source`, `note`, `added`.
`when` er tidspunktet slik selskapet oppgir det; `planWhen` tolker år, halvår
(H2 2027, 2H27), kvartal (Q3 2027, 3Q27), måned (May 2027, 2027-05) og dato, og
gir første dag i perioden (sortering) og siste (⚠ når perioden er passert).
`explPlanWells` lager listeobjekter i samme form som Sodir-brønnene
(`manual: true`, partnere fra lisensens nåværende rettighetshavere), og
`explRenderList` legger dem til etter filtrene (`explPass`, felles med
`explFiltered`). De vises bare i listen; kartet, riggtidslinjen og statistikken
bygger fortsatt bare på Sodir. `planInSodir` skjuler oppføringen når Sodir har
brønnen: på `well` (brønnen eller en av grenene), ellers samme lisens og samme
navn (tittel, funn-, prospekt- eller håndsatt navn). Slike oppføringer merkes i
panelet og kan slettes.

**Planlagte brønner med passert dato i riggtidslinjen:** Sodir har ingen brukbar dato for
dem, men rigg, og de står fortsatt som «ikke startet». De tegnes som stiplede ravgule bar
med ⚠, fra det tidligste riggen kan være ledig (etter siste aktivitet, aldri før i dag), i
rekkefølge etter Sodirs gamle dato, 60 dager hver (placeholder), og kortes inn mot en
senere planlagt brønn med gyldig dato så de ikke overlapper. Tooltipen viser
Sodirs opprinnelige dato. Tidligere ble de utelatt, og bare
brønner med fremtidig dato vistes.

**Sodir mot AIS (avviksoversikten):** `<details>`-kortet under riggtidslinjen på
Rigs-fanen. (Tabellen over riggene — nå, neste og sist ferdig — er fjernet; den
gjentok bare tidslinjen.) `planRigBars` samler tre slags avvik i `res.disc`: *shifted* (hver
AIS-målt bar, med hvor mange dager AIS flytter start og slutt mot Sodir),
*hidden* (aktiviteter som havner inni et opphold AIS plasserer riggen et annet
sted, og derfor ikke tegnes) og *unmatched* (aktiviteter i AIS-dekningen som ikke
fant noe opphold: hull i AIS, feil kobling i `rig_ais.json`, eller feil dato eller
posisjon i Sodir). Sammendraget viser median forskyvning og antall som avviker en
uke eller mer; tabellen viser de 80 største, konflikter øverst. Filtrene gjelder.

**Endringslogg og fanen News (`changes.py`, `data/changes.json`):** den daglige
jobben sammenligner nye data med forrige fil og skriver hendelser med stabil id
(`spud|<brønn-id>`, `rig|<rigg>|<opphold-start>` osv., så en ny kjøring samme dag
ikke dobler): *plan* (ny planlagt brønn), *spud*, *done*, *discovery* (ferdig funnbrønn
med olje eller gass), *postponed* (planlagt start flyttet minst syv dager),
*cancelled* (planlagt brønn borte fra Sodirs data) og *rig* (nytt opphold,
som ikke er en flytting mellom maler på samme felt). Første gang fylles loggen
ut fra brønnenes egne datoer (siste 60 dager), og for rigger fra de siste
oppholdene. Opphold som dukker opp i tiden før det vi allerede hadde (sporene tar
igjen innlastingen) er ikke nyheter. Loggen beholder 180 dager og høyst 800
hendelser. Klienten setter teksten sammen (`newsLine`), så funnnavn og tittel
følger resten av visningen; klikk åpner brønnen eller riggprofilen ved oppholdet.
Selskapsfilteret treffer brønnhendelser (ikke rigger).
Exploration → News tar i tillegg med Sodirs boretillatelser (RSS-feeden
`drilling-permits`, `k = 'permit'` i `data/sodir_press.json`, samme arkiv som
Companies → News) for samme periode som loggen under «All», og hele arkivet (fra 2019) under «Permits»
(`explPermitEvents`, `permitLine`, `loadSodirPress`). Tittelen lenker til saken på
sodir.no, og raden åpner brønnen når brønnbanen finnes i letedataene; ellers treffer
selskapsfilteret selskapene nevnt i meldingen.

**Driftsrapport for AIS-steget (`health_report` i `fetch_rigs.py`):** hver kjøring
skriver `data/rig_health.json` og, i Actions, en oppsummering (`GITHUB_STEP_SUMMARY`)
og `::warning::`-merknader. Den melder fra om (1) rigger med aktivitet i
Sodir-dataene som mangler kobling i `data/rig_ais.json` (faste plattformer og
oppføringer under `excluded` hoppes over), (2) rigger Sodir sier bores nå, uten
AIS-signal på tre dager, (3) rigger med minst 20 fjernede posisjoner, som tyder på
en delt eller feilregistrert MMSI, og (4) at kilden feiler (teller kjøringer på rad
i `rig_log.json`; tre på rad gir egen advarsel). Fleet-fanen viser det som et kort
nederst når noe skal følges opp. Steget har `continue-on-error`, så advarslene er
den eneste måten en feil blir synlig på.

**Feltbilde i feltprofilen:** `fieldPhoto` hotlinker
`https://factpages.sodir.no/pbl/field_jpgs/{NPDID}_{Navn}.jpg`, med understrek
for mellomrom i navnet. Kontrollert mot alle 142 felt: 80 har bilde. Det finnes
ingen liste over hvilke, så kortet fjernes via `onerror` når bildet mangler.
Bildene er ~1,5 MB og lastes lazy, direkte fra Sodir.

**Pressemelding:** `wlbPressReleaseUrl` peker til sodir.no, som ligger bak
Cloudflare (403 mot skripter), mangler CORS og sender `X-Frame-Options:
SAMEORIGIN`. Den kan derfor verken hentes inn i datafilene eller vises i en
iframe, og detaljvisningen viser en lenke pluss en tekst generert fra Sodirs
strukturerte felt (`explSummaryText`).

**Kryssbruk:** `outlineMap` tar `opts.wells` og `opts.ownWell` for
brønnmarkører. Funn- og selskapsprofilene får et kort med brønnene sine
(`explLinkCard`), og detaljvisningen lenker til funnprofilen og operatøren.
Tilstanden ligger i hashen: `xc` selskap, `xr` rolle, `xs` status, `xz`
resultat, `xp` formål, `xy` fra-år (`all` for alle), `xq` søk, `xw` åpen brønn.

**Kollapsbar tabell i Discoveries / Per company:** `reserveTableHtml` tar
`opts.collapsible`. Hvert selskap er en rad med pil og antall funn, og funnradene
under er skjult til man klikker på selskapet (eller trykker Enter/mellomrom).
«Expand all» og «Collapse all» står over tabellen. Åpne selskaper huskes på
navn i `discOpen`, så de forblir åpne når tabellen tegnes på nytt ved
utvalgsendring; utgangspunktet er alt kollapset. De andre tabellene som deler
funksjonen er uendret.

## 10. Datavolum

Målt 2026-09-14 på committet innhold.

### Rader

| Datasett | Rader | Detalj |
|---|---|---|
| `fields.json` | 142 | felt |
| `coastline.json` | 50,3 KB | 17,8 KB |
| `companies.json` | 76,5 KB | 21,8 KB |
| `discoveries.json` | 95,7 KB | 16,4 KB |
| `discovery_descriptions.json` | 4,6 KB | 1,5 KB |
| `discovery_outlines.json` | 52,9 KB | 17,1 KB |
| `discovery_resources.json` | 4,2 KB | 1,5 KB |
| `exploration_wells.json` | 796,8 KB | 144,4 KB |
| `facilities.json` | 107,9 KB | 19,6 KB |
| `field_descriptions.json` | 213,8 KB | 44,1 KB |
| `field_outlines.json` | 168,9 KB | 53,5 KB |
| `field_profile.json` | 18,3 KB | 3,7 KB |
| `fields.json` | 2,8 KB | 1,3 KB |
| `hubs.json` | 7,7 KB | 1,1 KB |
| `licence_all.json` | 151,3 KB | 27,8 KB |
| `licence_areas.json` | 847,8 KB | 136,8 KB |
| `licence_baa.json` | 5,2 KB | 0,9 KB |
| `licence_history.json` | 1065,8 KB | 177,9 KB |
| `licence_licensees.json` | 96,0 KB | 9,1 KB |
| `licence_outlines.json` | 128,9 KB | 22,8 KB |
| `licence_transfers.json` | 253,0 KB | 51,9 KB |
| `licences.json` | 61,2 KB | 10,6 KB |
| `licensees.json` | 649,5 KB | 61,0 KB |
| `meta.json` | 0,1 KB | 0,1 KB |
| `normpris_brent.json` | 115,4 KB | 21,0 KB |
| `normpris_diff.json` | 44,2 KB | 10,3 KB |
| `production.json` | 1276,6 KB | 419,5 KB |
| `reserves.json` | 0,6 KB | 0,4 KB |
| `reserves_field.json` | 187,3 KB | 53,5 KB |
| `rig_wells.json` | 54,7 KB | 8,4 KB |
| **Sum `data/`** | **6 538,0 KB** | **1 356,0 KB** |
| `index.html` | 374,5 KB | 112,3 KB |

Apache komprimerer JSON og HTML (`mod_deflate` i `.htaccess`), så reell overføring ved førstegangs
last er ca. **1,4 MB** for data pluss selve HTML-fila.

Hele tabellen er målt på nytt 2026-10-25, med `gzip -9`. Datasettet vokste
kraftig med Exploration- og Licences-visningene; de fire største filene er
`licence_history`, `licence_areas`, `exploration_wells` og `production`.

### Kjøretid

Full innsamling mot live kilde, målt to ganger 2026-09-14:

- **Kjøring med skriving: 33 sekunder**
- Kjøring uten endringer (idempotent no-op): 30 sekunder

Hele workflow-kjøringen inkludert checkout og Python-oppsett tok **38 sekunder**
(GitHub Actions run `33444480744`). Tiden domineres av sekvensiell paginering:
ca. 17 sider for produksjon + 6 for lisensiærer + 1 for felt + 1 for reserver +
2 for reserver per felt, pluss ett `returnCountOnly`- og ett metadata-kall per
lag ≈ 37 HTTP-kall. USIKKER: kjøretiden på 33 s ble målt før lag 7113 ble lagt
til, og er ikke målt på nytt.

Merk at hentescriptet paginerer **sekvensielt** (`fetch_sodir.py:100`), mens
frontendens fallback paginerer **parallelt** (`index.html:605-607`, `860-867`).
Scriptet kunne parallelliseres, men 33 s i en daglig batchjobb gjør det unødvendig.

---

## 11. Fallgruver og kjente problemer

### 11.0 Rettet — historikk

Følgende ble funnet under dokumentasjonsarbeidet og **er rettet** (PR #12).
De er beholdt her fordi feilklassene er relevante for søsterløsningene.

| Var | Problem | Fiks |
|---|---|---|
| Excel-eksport | Forskjøvet når ledende nullperioder ble trimmet bort | `lastDatasets` utledes nå av de trimmede seriene inne i `renderChart` |
| Fallback-sti | Lastet ned feltgeometri den aldri brukte | `returnGeometry:'false'` er nå eksplisitt i `queryLayer` |
| `apply-companies-oilgas-fix.yml` | Etterlatt engangs-workflow som refererte en slettet fil | Slettet |
| `labelValue` | Definert, aldri kalt | Slettet |
| `showSpinner(progressMsg)` | Parameter aldri sendt inn | Parameter fjernet |
| `loadReserves` | Ubrukt variabel + villedende kommentar | Ryddet |
| `index.html` | Redigeringsartefakten `← ny linje` var committet inn | Fjernet |
| `README.md` | Tom | Skrevet |
| `midDate` + `getShare` | Eierskifte med virkning 1. juli ga null equity-justert produksjon for hele året (PR #25) | Referansedato bygges i UTC, og `to` dekker hele den siste dagen |

**Detaljer om tidssonefeilen**, siden feilklassen er direkte overførbar til
søsterløsningene:

`midDate` bygget referansedatoen med `new Date(year, 6, 1)`, altså 1. juli i
**nettleserens lokale tid**. Sodirs lisensgrenser er UTC-midnatt. I Norge
(UTC+1) ble sonden dermed `30. juni 23:00 UTC`:

```
gammel lisens  to   = 1977-06-30 00:00 UTC   ->  ts > to    -> utelukket
ny lisens      from = 1977-07-01 00:00 UTC   ->  ts < from  -> utelukket
```

Sonden landet i et ettdøgns tomrom mellom de to periodene, én time på feil side
av begge. Alle andeler ble 0, og hele årets equity-justerte produksjon forsvant
— mens feltproduksjonen, som ikke går via `getShare`, sto urørt.

15 felt-år var rammet, verifisert mot datafilene: EKOFISK 1977, VEST EKOFISK
1977, FRIGG 1977, COD 1977, STATFJORD 1994 og 1997, STATFJORD ØST 1997,
STATFJORD NORD 1997, MURCHISON 1994 og 1997, DRAUGEN 1995, BLANE 2010,
BRAGE 2011, KRISTIN 2005, ORMEN LANGE 2013. 1977-klyngen er Phillips/Elf-
gruppens felt, som alle skiftet eierskap samme dato.

To ting er verdt å merke seg for søsterløsningene. Feilen var **usynlig i
UTC** — en test på en server i UTC ga 0 avvik, den slo kun ut i nettleseren
til noen i en annen tidssone. Og den rammet **kun årlig** oppløsning;
månedlig og kvartalsvis slår opp den 15., som aldri ligger inntil en
døgngrense.

Rettingen er todelt: referansedatoen bygges med `Date.UTC`, og `to`-datoen
tolkes som hele det døgnet (`+ 86399999 ms`). Hver av dem lukker alle 15 alene;
den andre gjør oppslaget robust mot at `to` og `from` i kilden ligger ett døgn
fra hverandre istedenfor å møtes.

**Detaljer om Excel-feilen**, siden mønsteret er lett å gjenskape:
`renderChart` trimmet `labels` og `datasets` og lagret den trimmede
etiketterekka i `lastLabels`, mens `lastDatasets` var satt av tegnefunksjonen
**før** kallet og fortsatt pekte på de **utrimmede** arrayene. `trimLeadingZeros`
muterer ikke — den returnerer nye arrays — så den opprinnelige referansen forble
utrimmet. `downloadExcel` paret så `lastLabels[i]` med `lastDatasets[…].data[i]`,
og hele eksporten ble forskjøvet N plasser.

```
labels  = ['2020','2021','2022'],  Oil = [0, 5, 7],  Gas = [0, 2, 3]
etter trimming:  lastLabels = ['2021','2022'],  lastDatasets[0].data = [0,5,7]

Excel fikk:     2021 → Oil=0, Gas=0        2022 → Oil=5, Gas=2
Korrekt:        2021 → Oil=5, Gas=2        2022 → Oil=7, Gas=3
```

Grafen på skjermen var riktig — kun nedlastingen var feil, og bare når trimming
faktisk skjedde (typisk årsvisning for felt som startet sent).
**Lærdommen for en reimplementasjon:** det som eksporteres må utledes av nøyaktig
den samme datastrukturen som tegnes, på ett sted.

---

De følgende punktene er **ikke rettet**. De krever produktbeslutninger eller
større refaktorering, og er beskrevet som beslutningsgrunnlag.

### 11.2 «Oil» er egentlig alle væsker

Se §8.1. `oilBoed` ignorerer oljekolonnen og regner `oe − gass`, som inkluderer
NGL og kondensat. Kolonnen `prfPrdOilNetMillSm3` hentes, lagres i
`production.json` og sendes inn i funksjonen — men brukes aldri.

Dette er sannsynligvis **tilsiktet** (for å få stablede søyler som summerer
nøyaktig til totalt o.e.), men det er ikke dokumentert noe sted, og
serieetiketten sier «Oil». Kilden har egne NGL- og kondensatkolonner som ville
gjort en ærlig firedeling mulig.

### 11.3 Hardkodet spesialtilfelle for ett enkelt funn

```js
const TRIAL_PROD_OWNERSHIP = {          // index.html:741-743
  17196400: { 'Aker BP ASA': 80.0, 'OMV (Norge) AS': 20.0 },
};
const TRIAL_PROD_FIELDS = [             // index.html:830-832
  { id: 17196400, name: '16/1-12 TROLDHAUGEN', trialProd: true },
];
```

**Hvorfor:** `16/1-12 Troldhaugen` er et *funn* (DISCOVERY), ikke et felt. Det
har prøveproduksjon i lag 7300, men finnes ikke i lag 7100 og har ingen rader i
lisensiærtabellen 7108. Uten denne hardkodingen ville det verken hatt navn eller
eierandeler i appen.

**Problemet:** eierandelene 80/20 er skrevet inn for hånd, har ingen kilde, og
oppdateres aldri. `getShare` sjekker dette oppslaget *før* lisensiærdataene
(`index.html:758-760`), så hardkodingen vinner alltid. Og som vist i §5 finnes
det **43 andre** funn-carriers som ikke har fått samme behandling — to av dem med
faktisk produksjon (`25288497` = 7220/11-1 Alta, `44576` = 33/9-6 DELTA). De
dukker opp som `Field <id>` uten eierandeler.

Spesialtilfellet er spredt over elleve steder: `:741-748`, `:750-753`, `:758-759`, `:830-834`, `:915-916`, `:1117-1119`,
`:1812-1818`, `:4668-4670`, og i hvert av de fem `relevantIds`-uttrykkene
(`:3402-3404`, `:3512-3514`, `:3917-3919`, `:4113-4115`).

### 11.4 Selskaper kobles på navnestreng

Se §5, fallgruve B. `cmpNpdidCompany` finnes i kilden, men brukes ikke. Enhver
navneendring splitter historikken. `getShare` feiler stille med `0`.

### 11.5 Faviconen ligger som base64 inne i `index.html`

`index.html` har en ~13 KB base64-kodet PNG på **linje 7** (`apple-touch-icon`).
Det gir to problemer:

1. Den lastes ned på nytt ved hver sidelast i stedet for å caches som egen fil,
   og utgjør ~16 % av HTML-fila.
2. Den gjør fila upraktisk å redigere programmatisk. Ethvert verktøy som må
   reprodusere hele filinnholdet risikerer å korrumpere strengen. Repoets
   historikk inneholder flere engangs-workflows som eksisterte utelukkende for å
   patche `index.html` på en GitHub-runner og dermed unngå å skrive hele fila —
   og én av dem hadde et eget verifiseringssteg som feilet hvis favicon-linja ble
   berørt.

**Ved sammenslåing bør faviconen flyttes til en egen fil.** Ikke rettet her
fordi det endrer hvordan siden refererer ikonet.

### 11.6 Død kode som gjenstår

- **`|| 7`** i `midDate(a.prfYear, a.prfMonth||7)` — i årsvisning ignorerer
  `midDate` månedsargumentet uansett, og i månedsvisning er `prfMonth` alltid
  > 0. Defensiv, men uten effekt. Ikke fjernet: det står i fire tette
  one-linere der risikoen for en skrivefeil er større enn gevinsten.

Annen død kode (`labelValue`, ubrukt `showSpinner`-parameter, ubrukt variabel i
`loadReserves`) er fjernet — se §11.0.

### 11.8 sessionStorage-laget er i praksis dødt

Hele cache-laget (`index.html:526-562`, `:857-863`, `:906`, `:964-969`, `:992`)
kjører aldri så lenge `data/`-filene finnes, fordi bundle-stien returnerer tidlig
(`index.html:847-852`, `:954-962`). `sessionClearProd()` kalles fortsatt ved
årsbytte (`:549`) og periodebytte (`:1180`, `:1192`), men er en no-op for
korrektheten. Koden er ikke feil — bare uvirksom.

### 11.10 Årsvelgeren overstyres ved periodebytte

Se §8.8. Bytter brukeren periode, mistes et manuelt satt `yearFrom`.
`setPeriod` tømmer i tillegg hele `fieldProdCache` (`:1146`, `:1158`) — harmløst
når bundelen finnes, men en full refetch i fallback-modus.

### 11.11 Inneværende måned vises ufullstendig

`isCompletePeriod` returnerer `true` for månedlig (`index.html:754`). Er kilden
delvis oppdatert for inneværende måned, vises et kunstig lavt tall som siste
søyle. Årlig og kvartalsvis er beskyttet; månedlig er det ikke.

### 11.12 Avrunding før aggregering

Alle tegnefunksjonene runder med `.toFixed(0)` per periode *før* verdiene havner
i `lastDatasets` og dermed i Excel. Summerer man mange felt, akkumuleres
avrundingsfeil på inntil 0,5 boe/dag per felt per periode. Ubetydelig for visning,
men merkbart hvis noen bruker Excel-eksporten til avstemming.

### 11.13 Én feilende kilde fryser alle datasettene

`main` returnerer 1 ved første feilende datasett, før noe skrives
(`fetch_sodir.py:563-568`). Det garanterer innbyrdes konsistens, men betyr at en
vedvarende feil i f.eks. reservelaget (417 rader, kun brukt til sortering)
blokkerer oppdatering av produksjonstallene.

### 11.14 Årsrader for framtidige år

Kilden leverer nullrader helt til år 2100 (se §10). De filtreres bort av
årsintervallet i dag, men en reimplementasjon som utvider `yearTo` eller dropper
`isCompletePeriod` vil få en lang hale av tomme søyler.

### 11.15 Kvartalsregelen bruker unionen av felt

Se §8.3. Et kvartal kan regnes som komplett selv om ingen enkeltfelt har alle tre
månedene. For felt som starter eller stenger midt i et kvartal gir dette et
kvartalstall som ikke er sammenlignbart med nabokvartalene.

### 11.16 Ingen tester, ingen validering, ingen overvåking

Repoet har ingen tester, ingen skjemavalidering av API-svaret, og ingen varsling
hvis den daglige jobben feiler. Feiler den, blir datafilene stille stående på
gammelt innhold; appen fortsetter å fungere og viser bare en gammel dato i
bunnteksten. Eneste synlige signal er et rødt kryss i Actions-fanen.

---

## 12. Lisens og attribusjon

### Kildedata

Data fra Sodir FactPages/FactMaps kan brukes i henhold til **NLOD — Norsk lisens
for offentlige data** (Norwegian Licence for Open Government Data).
Verifisert 2026-09-14 på `https://factpages.sodir.no`:

> «The content on the FactPages may be used in accordance with Norwegian Licence
> for Open Government Data (NLOD). In this context we emphasize that there may be
> limitations with respect to the use of information subject to third [party rights].»

Lisenstekst: `https://data.norge.no/nlod/en`

NLOD tillater fri bruk, viderebruk og kommersiell utnyttelse, mot at kilden
navngis. Lisensen gir ingen garanti for at dataene er korrekte eller komplette.

> **USIKKER:** Koden oppgir konsekvent «NLOD 2.0» (`fetch_sodir.py:49`,
> `index.html:4682`). FactPages' egen forsidetekst nevner NLOD uten
> versjonsnummer. NLOD 2.0 er gjeldende versjon, så påstanden er etter alt å
> dømme riktig, men jeg fant ingen eksplisitt versjonsangivelse hos Sodir som
> bekrefter det. Bør sjekkes mot Sodirs vilkårsside før publisering.

> **Merk forbeholdet om tredjepartsrettigheter** i sitatet over. Det er ikke
> vurdert i denne løsningen.

### Havtil

Tilsynssakene i feltprofilen (`fetch_havtil.py`, `data/havtil.json`) kommer
fra Havindustritilsynet. Ifølge Havtils nettsted kan materialet gjenbrukes
gratis i alle formater og medier, under forutsetning av at Havtil krediteres.
Kortet i feltprofilen oppgir Havtil som kilde, og hver sak lenker til saken
hos Havtil.

### Attribusjon som vises i dag

1. **I appen**, nederst på siden (`index.html:327`):
   > [Norwegian Offshore Directorate](https://factpages.sodir.no) – NLOD 2.0 · data per ÅÅÅÅ-MM-DD

   Datoen fylles inn fra `data/meta.json` (`index.html:416-418`).

2. **I Excel-eksporten**, på Info-arket (`index.html:4682`):
   > Norwegian Offshore Directorate (Sodir) FactPages – https://factpages.sodir.no – License: NLOD 2.0

3. **I datafilene**, i `meta.json` (`fetch_sodir.py:49`):
   > Norwegian Offshore Directorate (Sodir) FactPages - https://factpages.sodir.no - NLOD 2.0

### Krav ved sammenslåing

Attribusjonen må følge med de norske dataene inn i den felles applikasjonen.
Siden søsterløsningene henter fra andre myndigheter med egne lisensvilkår, bør
den sammenslåtte løsningen ha attribusjon **per datakilde**, ikke én felles —
og `meta.json`-mønsteret (kilde + genereringsdato lagret sammen med dataene)
egner seg godt til nettopp det.

### Løsningens egen kode

Repoet har **ingen LICENSE-fil**. Opphavsretten ligger dermed hos
repo-eieren (`sheffielddivided`), uten noen bruksrettighet gitt til andre.
Bør avklares før sammenslåing.

**Drilling (ny modus etter Exploration):** fanene *Rigs* (standard), *Fleet* og
*Performance*. Rigs og Fleet er flyttet hit fra Exploration og bruker samme kode og
`#explBox` (`explMode()` gjelder både `exploration` og `drilling`; `explSubView` deles, og
`explFixSubView()` nullstiller til riktig standardfane ved moduskifte). Gamle lenker
`m=exploration&v=rigs|fleet` sendes til Drilling.

*Performance* rangerer alle brønnbaner (letebrønner fra `exploration_wells.json` +
utbyggingsbrønner fra `field_wells.json` med `dev = 1`) etter meter per dag, stigende i
en SVG-stolpegraf; valgt operatør i magenta (`dh=`), øvrige grå. Beregningen:
- *Boret strekning* = total dybde (MD) minus kick-off point (`kop`) for sidesteg. Uten
  dette telles foreldrebrønnen på nytt, og sidesteg på noen få dager fikk tusenvis av m/dag.
- *Dager* = den korteste av Sodirs borevarighet (`days`/`ddays`) og spudd → ferdig; begge
  har feilverdier på enkeltbrønner (negative, eller hundrevis av dager for et kort sidesteg).
- *Operatør* = Sodirs `wlbDrillingOperator` (`operator`), ellers feltets operatørhistorikk.
- *Rigg-type*: plattformrigg når Sodir merker anlegget FIXED eller typen ikke er MODU
  (`MODU_TYPE`); `field_wells.json` har `rigType` og `fixedMove` for dette.
Filtre: år (`df`/`dt`), visning per brønn / snitt per operatør (`dv`, med minste antall
brønnbaner `dn`, standard 5), type (`dc`), formål (`dp`), hovedbrønn/sidesteg (`db`),
rigg-type (`dr`) og minste varighet (`dm`, standard 5 dager). Operatørsnittet er samlet
boret ÷ samlede dager; medianbrønnen vises ved siden av. Kortet har «+ PPT» som ekte
PowerPoint-graf (`pptCardSpecs.drillPerf`: uthevet operatør som egen stablet serie, median
som linje).

**Netto/brutto påvist volum (Company → Exploration og NCS → Exploration):** veksleren
*Wells / Net discovered volume* (`cv=1`) og *Wells / Discovered volume* (`nv=1`). Samme
brønner og år som brønngrafen, men hver funnbrønn teller volumet av alle funn påvist i
sidestegene (`explFoundVolume`), for selskapet ganget med andelen i brønnen på
spuddatoen. `discoveryVolume` gir funnets egne betingede ressurser, pluss feltets
utvinnbare volum for funnet som ble feltet (eldste funn med feltnavnet som ikke er
«Included in other discovery»); kartet bygges først når funn og feltreserver er lastet.
Ingen funnrate i volumvisningen, og tabellen lister bare funnbrønner. Standardåret er
siste år med volum, siden ferske funn ofte mangler ressursanslag. Nedtoningen av ikke-valgte
år er merket `_noEst`, så PowerPoint-eksporten ikke gjør den om til «(estimate)»-serier.
NCS-volumgrafen har en tynn stiplet linje for årlig produsert volum på sokkelen (total o.e.,
`ncsProducedLine` fra `ncsAnnualProduction('oe')`, inneværende år utelatt; ingen linje i
live-modus uten produksjonsbundelen). NCS → Exploration har ikke lenger wildcat-veksler
(`nw` i gamle lenker ignoreres).
Volumgrafen har en startårvelger (`ncsF.from`, `n0=`, standard 2000); brønngrafen viser
fortsatt hele historikken.
Company-volumgrafen har tilsvarende stiplet linje for selskapets netto produksjon per år
(`cmpProducedLine`: månedlig o.e. × eierandel midt i måneden, inneværende år utelatt);
visningen laster derfor også produksjon og eierandeler for selskapets felt.

**Company → Reserves: reserveregnskap.** Rett under grafen: per år reserver 1. januar
(forrige årgangs 31.12-tall), netto produksjon (`companyNetProduction`: månedlig o.e. ×
eierandel), netto tilgang/revisjoner (beregnet: slutt − start + produksjon, inkluderer
kjøp/salg av andeler) og reserver 31. desember, med Reserve life (R/P = slutt ÷
produksjon) og RRR (netto tilgang ÷ produksjon). Bare år der selskapet hadde reserver ved
inngangen; nyeste år først, ti år synlige, totalrad for perioden. Deretter, med egne
overskrifter: oppsummeringen «Reserves and resources, <år>» (`companyResSummary`),
reserver per felt og betingede ressurser per funn (`companyDiscoveryTable(..., {noSum: true})`).
Selskapsprofilen bruker fortsatt `companyDiscoveryTable` med oppsummeringen foran.

### Company → Reserves og Licences

**Reserveregnskapet** (`reserveAccountingHtml`) har kolonnen «RRR, 3-yr avg»:
netto tilgang ÷ produksjon summert over året og de to før (vektet, ikke snitt av
prosentene). Står tom når ett av de tre årene mangler; tom i totalraden.

**Recent transactions** (`licenceDealsCard`): overføringer mellom de samme
partene (konsern, `concernKey`) på samme dato slås sammen til én transaksjon
uavhengig av retning. Hver transaksjon er en egen `tbody.tx-grp` (tydelig
skillelinje, annenhver grå), med én linje per retning: i et bytte står det
selskapet kjøpte og det det solgte på hver sin linje, med lisenser og andeler,
selger, kjøper og felt/funn. Antallet i oppsummeringen er transaksjoner, med
antall lisensoverføringer i parentes. Felt/funn-kolonnen (`licContentHtml`,
også i lisenstabellen) viser bare funnets eget navn (`explDiscoveryLabel`);
funn uten navn beholder betegnelsen.

**Lisenstabellen for ett selskap** (`licPortfolioTableHtml`) er felles for
Company → Licences og Licence → Company, med lisensmodulens data (`licRows`,
lastet med `loadLicences`; Company → Licences laster dem ved behov og tegner
boksen på nytt). Kolonner: lisens, havområde, runde, operatør (egne
operatørskap merket, ellers operatørens navn), andel, brutto og netto areal,
fase, gyldig til (dato) og felt/BAA/funn (bare funnets eget navn; BAA i grått).
Sorteringen (`licProfSort`) deles av begge sidene; 50 rader før «Show all».

**Kartet på Company → Licences** er porteføljen over tid med avspiller
(`companyLicMapRender`), samme kart og kontroller som Licence → Map
(`licTlMapHtml`, `licTlBuild(co, 420, 640)` for et smalere, høyere kart), men
uten sidepanelet; `licTlSet` hopper over sidepanelet når det ikke finnes, og
avspillingen stopper når kartet er borte. Eierhistorikken lastes ved behov;
uten historikk vises dagens kart (`licCompanyMap`).

**Faktaark for DCS/UKCS-felt ved navigering:** `popstate` tømmer `dcsF.fs/wl`
og `ukF.fs` når adressen peker til en annen side, så arket lukkes.

#### Macro → LNG

Fanen (id `lng`, mellom Oil market og EU gas) gjenskaper `lng.html` i
eia-repoet: verdens LNG-handel per måned fra produsent- til kjøperland.
Data: `data/lng_trade.json` og `data/lng_revisions.json`, kopiert uendret av
`lng_trade()` i `fetch_eugas.py` fra eia-repoets `data/lng/trade.json` og
`revisions.json` (bygget ukentlig der fra UN Comtrade, Eurostat Comext og
JODI-Gas, med kontroll mot Energy Institute; metoden er beskrevet i eia-repoets
README). Lastes først når fanen åpnes (`drawPriceLng`). Kortene: nøkkeltall,
sankey produsent → kjøper (`lngSankey`, egen SVG uten d3; EU slått sammen,
noder under 1 Mt til «Others», anslått/modellert del blek, tegnes på nytt ved
ny vindusbredde), eksport per måned etter produsent og import etter kjøper
(stablede søyler, foreløpige måneder bleke, klikk velger måned), kontroll mot
EI og revisjonslogg (`lngRevisions`: søyler med endring i prosent siden
månedens første anslag i loggen, og stablede kildeandeler — rapportert av
importør, speilet fra eksportør, årstall/12, modellert fra JODI — i siste
anslag; absolutte nivåer skjulte revisjonene på noen få prosent). Lenken: `lm` måned (utelatt for siste ikke-foreløpige),
`ls` periode (1/3/12 måneder), `lu` enhet (`mt`/`bcm`).

#### Macro → EU gas

Fanen (id `storage`, tidligere «EU storage») viser gasslagre og LNG-utsendelse
som før, og under dem to grafer fra `gassimport.html` i eia-repoet:
**Imports by origin** (daglig gass inn i EU per leverandør — Norge, Russland,
Algerie, Aserbajdsjan, andre rør — og LNG, snitt per døgn per dag/uke/måned,
1 år/2 år/alt, GWh/d eller mcm/d; `qa`, `qr`, `qu` i lenken) og **Russian gas
by route** (russisk rørgass per rute, månedssnitt), pluss et kort med andelene
siste 30 dager mot samme periode i fjor. Data: `data/eu_gas_flows.json`, bygget
av `gas_flows()` i `fetch_eugas.py` fra eia-repoets `data/gas_flows.json`
(ENTSOG og GIE ALSI) med samme gruppering og dagsutvalg som `gassimport.html`.
Tegnes av `drawGasFlowCards`; begge grafene er med i PowerPoint-eksporten.

**DCS → Valuation: slutt i 2050.** Danmark har vedtatt at olje- og
gassproduksjonen opphører i 2050 (`DCS_LAST_YEAR`). `dcsFitEnd` tester hver
feltprognose: ender den etter 2050 (eller rekker ikke å produsere alle
reservene), presses den sammen. Produserende felt starter fra fjorårets nivå
med et lavere årlig fall, funnet ved halvering, så hele R er produsert i 2050;
holder ikke flat produksjon på fjorårets nivå (N × P < R), beholdes det
opprinnelige fallet og kurven løftes. Nye felt får høyere platånivå
(`cfNewField` tar nå platåraten som valgfritt argument). Feltene merkes * i
felttabellen, og horisonten er 2050.

## Valuation BETA: glideskala for oljepris og WACC

Prisknappene (USD 60/80/100) er erstattet av to glideskalaer (`cfControls`) i
alle verdsettelsene: Company, Hub, Field, DCS og Analytics. Oljepris USD 0–200
(`hubCfPrice`, `hubCfSet`) og diskonteringsrente (WACC) 0–20 % med én desimal (step 0,1; komma godtas i tallfeltet). Prosentene i verdsettelsene skrives med `cfPct` (7 %, 7.5 %)
(`hubCfRate`, `hubCfSetRate`). Hver skala har et tallfelt der verdien kan
skrives inn eksakt (Enter eller klikk utenfor) eller justeres med pilene. Verdier
utenfor området kuttes (`cfApply`). Tallfeltet følger skalaen mens man drar, men
siden tegnes på nytt først når skalaen slippes eller tallfeltet endres. Ellers
ville omtegningen fjerne skalaen midt i bevegelsen. Skalaen får fokus igjen
etter omtegningen, så piltastene virker videre.

`CF_RATES` er nå `let` og har alltid to satser: den valgte først (hovedtallet),
så 10 % til sammenligning (7 % når 10 % er valgt). Mye kode regner med nøyaktig to
satser (blant annet `anValZero`/`anValPlus` i Analytics), så lengden må ikke
endres. `hubCfSetRate` tømmer `anValCache`, som husker NPV per felt og pris.
Sensitivitetstabellene viser `CF_PRICES` pluss den valgte prisen (`cfPrices()`).
Valgene lagres ikke i lenken.

## Company → Valuation BETA: selskapets egen produksjonskostnad

For Aker BP, Vår Energi og OKEA erstatter selskapets rapporterte
produksjonskostnad per fat den generelle `OPEX_USD` (10 USD/boe) i `valCompute`
(`valOpex`). Tallene ligger under `opex` i `data/company_financials.json`:
nominelle USD per produsert fat per år, med lenke til kilden. Aker BP har tall fra
2020, Vår Energi fra 2022 (børsnotert 2022) og OKEA fra 2020. OKEA rapporterte i
NOK til og med 2023; de årene er regnet om med Norges Banks årssnitt.

- **Historikk:** rapportert kostnad for årene som finnes, ellers `OPEX_USD`
  deflatert som før.
- **Prognose:** snittet av de `VAL_OPEX_YEARS` (2) siste hele årene før
  verdsettelsesåret, regnet om til `OPEX_BASE`-dollar med US KPI og inflatert
  med `CF_INFL` videre. Per 2026: Aker BP 7,05, Vår Energi 12,51, OKEA 23,04.
- **Definisjonene er ulike:** Aker BP har med drift, frakt og miljøavgifter. Vår
  Energi har i tillegg transport/prosessering og forsikring. OKEA trekker fra
  tariffinntekter. Tallet gjelder hele porteføljen og brukes på alle feltene.
- **Kort og antakelser:** kortet «Production cost per boe» viser tallene per år,
  og antakelsestabellen viser grunnlaget.
- **Analytics** bruker `valCompute` per selskap og får samme kostnad. Kjøpte og
  solgte andeler (`anValNcsField`) bruker fortsatt `OPEX_USD`. `valFinLoad`
  tømmer `anValCache` når filen er lastet. Company → Valuation venter på filen
  før den regner.
- **Hub- og feltverdsettelsene** bruker fortsatt `OPEX_USD`.

## Company → Valuation BETA: verdi per aksje

Kortet «From portfolio value to value per share» (`valEquityCard`, rett under
verdikortet) trekker netto gjeld fra den indikative verdien etter skatt (felt +
funn) og deler på antall aksjer, i USD og NOK. Bare for de rene NCS-selskapene i
`data/company_financials.json` (nøkkel = Sodirs selskapsgruppe som `VAL_TICKERS`:
`AKER BP`, `VÅR`, `OKEA`). Konsern med virksomhet utenfor sokkelen (Equinor, DNO,
Harbour …) får ikke kortet: konsernbalansen passer ikke til en verdi av bare den
norske delen.

- **Balansedato:** 31.12. året før, samme dato som NPV-en (1.1. i år)
  (`valBalancePeriod`). Mangler den, brukes siste balanse før, med merknad.
- **Netto gjeld** (`valNetDebt`) = rentebærende gjeld + betalbar skatt −
  kontanter − finansielle plasseringer − justeringer. Leasingforpliktelser tas
  ikke med: de har en motpost (bruksrett) i balansen. Betalbar skatt er fjorårets
  skatt som betales i år; modellen skattlegger bare kontantstrømmen fra 1.1.
  Fjerningsforpliktelser og utsatt skatt trekkes ikke fra: fjerning er i
  kontantstrømmen, og skatten regnes direkte på den.
- **Justeringer** (`adjustments`): Vår Energis hybridkapital (EUR 750 mill.,
  bokført som egenkapital) trekkes fra som gjeld. OKEAs refusjonsrett for
  fjerning (selgerne av eiendeler OKEA kjøpte betaler deler av fjerningen) legges
  til × (1 − `CF_TAX`), fordi modellen trekker fjerningen etter skatt (`taxed: true`).
- **Kurs:** Norges Banks USDNOK på balansedagen, lagret i filen (`usdnok`), så
  `fx.json` ikke må lastes.
- **Kilde:** kvartalsrapportene via Quartr, kontrollert post for post mot
  balansen i rapporten (lenke per post). Quartrs standardiserte tall
  (`get_financials`) er ikke pålitelige nok til å brukes direkte: for Aker BP
  manglet langsiktig gjeld i kvartalstallene og betalbar skatt var 1 i årstallene,
  Vår Energi hadde egenkapital 1 i Q2 2026, og OKEA ble oppgitt i tusen i
  årstallene. Quartrs offentlige REST-API (`QUARTR_API_KEY`) har ikke regnskapstall,
  bare selskaper, hendelser og dokumenter, så filen oppdateres for hånd én gang i
  året, etter Q4-rapportene i februar.

## Field → Valuation BETA

Samme sjablongmodell og kort som Hubs → Valuation BETA (`hubCashFlowCard`,
`drawHubCashFlow`, `drawHubProdChart`), kjørt på ett felt alene
(`drawFieldValuation`). Teksten sier «field» i stedet for «hub» (`noun`-parameteren).
Feltet regnes uten de andre feltene i huben, så hubens felles fall gjelder ikke.
Krever ett valgt felt og samme passord som de andre BETA-fanene.

**Unge felt** (første produksjonsår i år, i fjor eller året før, `CF_YOUNG_YEARS`)
faller ikke fra fjorårets produksjon, som da ofte bare er noen måneder med
opptrapping (Verdande: 2 mill. fat i 2025 ga flat produksjon til 2065). De følger
`cfYoungField`: platå på det høyeste av 12 % av de opprinnelige reservene
(gjenværende + produsert), fjorårets produksjon og årstakten hittil i år, til en
tredjedel av de opprinnelige reservene er produsert, så det vanlige fallet. Regelen
ligger i `cfHubForecast`, som Field, Hub, Company og Analytics bygger på, og i
`dcsValFields` for Danmark, så alle verdsettelsene følger samme prinsipp. Effekt
2026-11-27 (USD 80, NPV10 etter skatt): Verdande 0,11 → 0,51 mrd. USD, Johan
Castberg 4,14 → 5,90, Norne-huben 0,80 → 1,05, Equinor (NPV7) 43,80 → 44,68.
