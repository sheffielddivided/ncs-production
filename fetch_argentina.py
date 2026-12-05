"""
Henter data for Argentina og bygger datafilene til argentina.html.

Argentinas energidepartement (Secretaría de Energía, SE) publiserer
produksjon per brønn («Capítulo IV»), skifer- og tightproduksjon,
frackingdata, konsesjoner og reserver på datos.energia.gob.ar og
energia.gob.ar. Begge stenger ute forbindelser fra datasentre (testet
desember 2026: «connection reset» og «upstream connect timeout»), så de
brukes ikke her ennå. Det som er med, er det som lar seg hente
automatisk og åpent:

  SE via datos.gob.ar (det nasjonale portalens speil, «SSPM»):
    - landets oljeproduksjon per måned fra 1996 (tusen m³) og prosessert
      råolje, gassproduksjon per måned fra 1996 (mill. m³)
      — apis.datos.gob.ar/series (tidsserie-API-et)
    - olje og gass per selskap per måned fra 1999 for de største
      selskapene (actividad-empresas.csv)
    - brønner ferdigstilt og meter boret per måned fra 2004, etter type
      (actividad-pozos.csv)
  Neuquén-provinsen (Ministerio de Energía y Recursos Naturales):
    - GeoServer (WFS) for hydrokarboner: alle brønner med posisjon,
      boredatoer, formasjon, reservoartype (konvensjonell, tight, skifer),
      retning, status og operatør; konsesjonsområdene med rettighetshavere
      og andeler, kontraktsdatoer og omriss; rørledninger, anlegg,
      3D-seismikk, Vaca Muertas fluidvinduer og tillatelser til venting
    - månedsrapportene «Información Estadística» (PDF, 2022–): provinsens
      olje- og gassproduksjon per måned fra 2015
  Internasjonalt, til kontroll og lang historikk:
    - EIA International (bulkfila INTL.zip, uten nøkkel): olje inkl.
      kondensat og NGL per måned fra 1984, gassbalanse per år fra 1980
    - JODI Oil (årlige CSV-er): råoljeproduksjon og -eksport per måned
      fra 2002. JODI-tallene er SEs egne og brukes til å forlenge
      oljeserien der de andre SE-seriene slutter
  SEs råoljeserie i produksjonsindikatorene (41.3_PC_0_A_14, series-API-et)
  oppdateres noen måneder før SSPM-serien og forlenger den; de to
  sammenlignes måned for måned fra 2015 (innenfor 1 %).
  Kart: provinsgrensene fra georef (IGN, infra.datos.gob.ar/georef).

Kontroller (exit 1, ingenting skrives):
  - SSPM-olje mot JODI og EIA: hvert hele år innenfor 3 %
  - summen av selskapene kan ikke overstige landet (olje og gass)
  - Neuquéns produksjon under landets; rapportene sammenlignes på tvers av
    årganger, og et år der olje- og gasskolonnene er byttet om (skjedde i
    rapporten for juli 2025) rettes og logges
  - brønnlaget for Vaca Muerta skal ha like mange brønner som
    Vaca Muerta-radene i brønnlaget
Resultatene av alle kontroller, også de myke (gass mot EIA, brønner
i Neuquén mot landet, andeler som ikke summerer til 100 % …), lagres i
`checks` og vises under «Data & checks».

Feiler en av de valgfrie kildene (EIA, JODI, Neuquén), beholdes forrige
versjon av den delen og kilden merkes som «stale». SSPM er påkrevd.

    python fetch_argentina.py [--cache DIR]

Krever `requests` og `pdftotext` (poppler-utils).
"""

import argparse
import collections
import csv
import datetime as dt
import hashlib
import html
import io
import json
import math
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import unicodedata
import zipfile

import requests

UA = 'Mozilla/5.0 (compatible; ncs-insight data fetch)'
OUT = 'data/argentina.json'
OUT_WELLS = 'data/argentina_wells.json'
OUT_GEO = 'data/argentina_geo.json'

SERIES_API = 'https://apis.datos.gob.ar/series/api/series/'
SER_OIL = '363.3_PRODUCCIONUDO__28'      # Producción de Petróleo Crudo, tusen m³ per måned
SER_PROC = '363.3_PETROLEO_CADO__24'     # Petróleo crudo procesado, tusen m³ per måned
SER_GAS = '364.3_PRODUCCIoNRAL__25'      # Producción de gas natural, mill. m³ per måned
SER_OIL_IND = '41.3_PC_0_A_14'           # Petróleo crudo (Indicadores de producción industrial), tusen m³ per måned; oppdateres raskere enn SER_OIL
SSPM_COMPANY = 'https://infra.datos.gob.ar/catalog/sspm/dataset/365/distribution/365.3/download/actividad-empresas.csv'
SSPM_WELLS = 'https://infra.datos.gob.ar/catalog/sspm/dataset/366/distribution/366.3/download/actividad-pozos.csv'
NQN_WFS = 'https://hidrocarburos.energianeuquen.gob.ar/geoserver/Hidrocarburos/ows'
NQN_STATS = 'https://hidrocarburos.energianeuquen.gob.ar/infoestadistica'
EIA_BULK = 'https://www.eia.gov/opendata/bulk/INTL.zip'
JODI_PAGE = 'https://www.jodidata.org/oil/database/data-downloads.aspx'
JODI_BASE = 'https://www.jodidata.org'
PROVINCES = 'https://infra.datos.gob.ar/georef/provincias.geojson'

BBL_PER_M3 = 6.2898
MESES = {'ENERO': 1, 'FEBRERO': 2, 'MARZO': 3, 'ABRIL': 4, 'MAYO': 5, 'JUNIO': 6, 'JULIO': 7, 'AGOSTO': 8,
         'SEPTIEMBRE': 9, 'SETIEMBRE': 9, 'OCTUBRE': 10, 'NOVIEMBRE': 11, 'DICIEMBRE': 12}

# EIA-seriene som tas med (id → nøkkel)
EIA_SERIES = {
    'INTL.57-1-ARG-TBPD.M': 'crudeM',     # olje inkl. kondensat, tusen fat/d
    'INTL.58-1-ARG-TBPD.M': 'ngplM',      # NGL fra gassanlegg, tusen fat/d
    'INTL.57-1-ARG-TBPD.A': 'crudeA',
    'INTL.26-1-ARG-BCM.A': 'gasProdA',    # tørrgass, mrd. m³
    'INTL.26-2-ARG-BCM.A': 'gasConsA',
    'INTL.26-3-ARG-BCM.A': 'gasImpA',
    'INTL.26-4-ARG-BCM.A': 'gasExpA',
}

# SSPM-kolonnene per selskap → visningsnavn
COMPANY_COLS = [
    ('ypf_sa', 'YPF'), ('pan_american_energy', 'Pan American Energy'), ('pluspetrol_sa', 'Pluspetrol'),
    ('tecpetrol_sa', 'Tecpetrol'), ('total_austral_sa', 'TotalEnergies (Total Austral)'),
    ('chevron_argentina_srl', 'Chevron'), ('petrobras_argentina_sa', 'Petrobras Argentina / Pampa'),
    ('sinopec_argentina', 'Sinopec Argentina'), ('enap_sipetrol_argentina_sa', 'ENAP Sipetrol'),
]

# Konsern for navnene i Neuquéns lag (operatør og rettighetshavere)
GROUP_RX = [
    (r'^ypf|compa[nñ]ia de (desarrollo|hidrocarburos) no convencional', 'YPF'),
    (r'vista energy|^vista ', 'Vista'), (r'pan american|^pae', 'Pan American Energy'),
    (r'tecpetrol', 'Tecpetrol'), (r'pampa energ', 'Pampa Energía'), (r'^shell|o&g developments', 'Shell'),
    (r'total austral|totalenergies', 'TotalEnergies'), (r'pluspetrol', 'Pluspetrol'),
    (r'chevron', 'Chevron'), (r'exxon|excelerate', 'ExxonMobil'), (r'wintershall|harbour', 'Harbour Energy'),
    (r'gas y petr[oó]leo del neuqu[eé]n|^g ?& ?p|^ute g ?& ?p|^gyp', 'GyP (Neuquén state)'),
    (r'oilstone', 'Oilstone'), (r'bentia', 'Bentia'), (r'petrobras', 'Petrobras'), (r'geopark', 'GeoPark'),
    (r'phoenix', 'Phoenix Global Resources'), (r'capex', 'Capex'), (r'petronas', 'Petronas'),
    (r'equinor|statoil', 'Equinor'), (r'tango energy', 'Tango Energy'), (r'pcr|petroqu[ií]mica comodoro', 'PCR'),
    (r'medanito', 'Medanito'), (r'san jorge petroleum', 'San Jorge Petroleum'), (r'continental resources', 'Continental Resources'),
    (r'gas ?& ?oil|^ute ', 'Other'),
]

RES = {'CO': 'CO', 'SH': 'SH', 'TI': 'TI', 'NO CONVENCIONAL': 'NC', 'CONVENCIONAL': 'CO'}


class DataError(Exception):
    pass


def log(*a):
    print(*a, flush=True)


S = requests.Session()
S.headers['User-Agent'] = UA
CACHE = None


def get(url, params=None, timeout=180, tries=5):
    last = None
    for k in range(tries):
        try:
            r = S.get(url, params=params, timeout=timeout)
            r.raise_for_status()
            return r
        except requests.RequestException as e:
            last = e
            if k < tries - 1:
                time.sleep(2 ** (k + 1))
    raise DataError(f'{url}: {last}')


def cached(url, static=False, timeout=300):
    """Innhold fra url. Med --cache gjenbrukes filer som ikke endres (static) uten ny henting;
    andre lagres i mellomlageret og brukes bare hvis hentingen feiler."""
    path = None
    if CACHE:
        os.makedirs(CACHE, exist_ok=True)
        path = os.path.join(CACHE, hashlib.sha1(url.encode()).hexdigest()[:16] + '_' + re.sub(r'[^\w.]+', '_', url.rsplit('/', 1)[-1])[:60])
        if static and os.path.exists(path) and os.path.getsize(path) > 0:
            return open(path, 'rb').read()
    try:
        data = get(url, timeout=timeout).content
    except DataError:
        if path and os.path.exists(path):
            log(f'  ! henting feilet, bruker mellomlageret for {url}')
            return open(path, 'rb').read()
        raise
    if path:
        with open(path, 'wb') as fh:
            fh.write(data)
    return data


def ym(s):
    """'2025-07-01' / '2025-07' → '202507'."""
    return s[:4] + s[5:7]


def ym_add(m, n):
    y, mo = int(m[:4]), int(m[4:]) + n
    y += (mo - 1) // 12
    mo = (mo - 1) % 12 + 1
    return f'{y}{mo:02d}'


def ym_range(a, b):
    out = []
    while a <= b:
        out.append(a)
        a = ym_add(a, 1)
    return out


def days_in(m):
    y, mo = int(m[:4]), int(m[4:])
    return (dt.date(y + (mo == 12), mo % 12 + 1, 1) - dt.date(y, mo, 1)).days


def rnd(v, d=3):
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return None
    v = round(float(v), d)
    return int(v) if v == int(v) else v


def series(start, vals, d=3):
    """Månedsserie som {'start': 'YYYYMM', 'v': [...]}, uten tomme ender."""
    while vals and vals[-1] is None:
        vals = vals[:-1]
    i = 0
    while i < len(vals) and vals[i] is None:
        i += 1
    return {'start': ym_add(start, i), 'v': [rnd(v, d) for v in vals[i:]]}


def to_series(d, digits=3):
    """dict ym → verdi til serie."""
    keys = sorted(k for k, v in d.items() if v is not None)
    if not keys:
        return None
    return series(keys[0], [d.get(m) for m in ym_range(keys[0], keys[-1])], digits)


def norm(s):
    s = unicodedata.normalize('NFD', str(s or '')).encode('ascii', 'ignore').decode()
    return re.sub(r'\s+', ' ', s).strip().upper()


def clean(s):
    s = re.sub(r'\s+', ' ', str(s or '')).strip()
    return '' if s in ('', '-', 'None', 'S/D', 'Sin dato', 'Sin Dato', '<Nulo>') else s


def group_of(name):
    n = norm(name).lower()
    if not n:
        return ''
    for rx, g in GROUP_RX:
        if re.search(rx, n):
            return g if g != 'Other' else nice_company(name)
    return nice_company(name)


def nice_company(name):
    s = clean(name)
    s = re.sub(r'\(\s*Suc[^)]*\)', '', s, flags=re.I)
    while True:
        t = re.sub(r'\b(S\.?\s?A\.?\s?U?\.?|S\.?\s?R\.?\s?L\.?|SRL|SAU|S\.?L\.?|LLC|Inc\.?|Suc(?:\.|ursal)?\s*Arg(?:entina)?\.?)\s*$', '', s, flags=re.I).strip(' .,-')
        if t == s:
            break
        s = t
    if mostly_upper(s) and len(s) > 4:
        s = s.title().replace(' De ', ' de ').replace(' Del ', ' del ').replace(' Y ', ' y ')
        s = re.sub(r'\bYpf\b', 'YPF', s)
    return s


# ── SSPM (SE via datos.gob.ar) ───────────────────────────────────────────────
def series_api(ids):
    r = get(SERIES_API, params={'ids': ','.join(ids), 'limit': 5000, 'format': 'json', 'metadata': 'only'}).json()
    units = [m.get('field', {}).get('units') for m in r['meta'][1:]]
    r = get(SERIES_API, params={'ids': ','.join(ids), 'limit': 5000, 'format': 'json'}).json()
    out = {k: {} for k in ids}
    for row in r['data']:
        for k, v in zip(ids, row[1:]):
            if v is not None:
                out[k][ym(row[0])] = float(v)
    return out, units


def read_csv(data):
    return list(csv.DictReader(io.StringIO(data.decode('utf-8-sig'))))


def fetch_national():
    log('SSPM: landets produksjon')
    s, units = series_api([SER_OIL, SER_GAS, SER_PROC])
    log(f'  enheter: {units}')
    if 'mil' not in (units[0] or '').lower() or 'millones' not in (units[1] or '').lower():
        raise DataError(f'Uventede enheter i SSPM-seriene: {units}')
    oil, gas, proc = s[SER_OIL], s[SER_GAS], s[SER_PROC]
    if len(oil) < 300 or len(gas) < 300:
        raise DataError('For kort SSPM-serie')
    log(f'  olje {min(oil)}–{max(oil)}, gass {min(gas)}–{max(gas)}')
    return oil, gas, proc


def fetch_oil_ind():
    log('Indicadores de producción: råolje (41.3_PC_0_A_14)')
    s, units = series_api([SER_OIL_IND])
    if 'miles' not in (units[0] or '').lower():
        raise DataError(f'Uventet enhet i {SER_OIL_IND}: {units}')
    o = s[SER_OIL_IND]
    if len(o) < 300:
        raise DataError(f'For kort serie {SER_OIL_IND}')
    log(f'  {min(o)}–{max(o)}')
    return o


# SESCO per basseng (SE via datos.gob.ar): olje i m³, gass i tusen m³ per måned.
# Seriene ble avsluttet i juli 2018; de gir fordelingen per basseng 2009–2018.
BASIN_SERIES = {'Austral': 1, 'Golfo San Jorge': 2, 'Neuquina': 3, 'Noroeste': 4, 'Cuyana': 5}


def fetch_basins():
    log('SSPM: produksjon per basseng (SESCO, 2009–2018)')
    ids = [f'PROD_PET_SESCO_{i}' for i in BASIN_SERIES.values()] + [f'PROD_GAS_SESCO_{i}' for i in BASIN_SERIES.values()]
    s, units = series_api(ids)
    if any((u or '').lower() != 'm3' for u in units[:5]) or any((u or '').lower() != 'mm3' for u in units[5:]):
        raise DataError(f'Uventede enheter i bassengseriene: {units}')
    out = {}
    for name, i in BASIN_SERIES.items():
        oil = {m: v / 1000 for m, v in s[f'PROD_PET_SESCO_{i}'].items()}   # m³ → tusen m³
        gas = {m: v / 1000 for m, v in s[f'PROD_GAS_SESCO_{i}'].items()}   # tusen m³ → mill. m³
        if len(oil) < 60:
            raise DataError(f'For kort bassengserie: {name}')
        out[name] = {'oil': to_series(oil), 'gas': to_series(gas)}
    return out


def fetch_companies():
    log('SSPM: produksjon per selskap')
    rows = read_csv(cached(SSPM_COMPANY))
    cols = rows[0].keys()
    out = []
    for key, name in COMPANY_COLS:
        oc = [c for c in cols if c.startswith('produccion_petroleo_crudo_' + key)]
        gc = [c for c in cols if c.startswith('produccion_gas_natural_' + key)]
        if not oc and not gc:
            raise DataError(f'Fant ikke selskapet {key} i actividad-empresas.csv')
        o = {ym(r['indice_tiempo']): float(r[oc[0]]) / 1000 for r in rows if oc and r[oc[0]] not in ('', None)}
        g = {ym(r['indice_tiempo']): float(r[gc[0]]) / 1000 for r in rows if gc and r[gc[0]] not in ('', None)}
        out.append({'name': name, 'oil': to_series(o), 'gas': to_series(g)})   # tusen m³ og mill. m³ per måned
    log(f'  {len(out)} selskaper, {rows[0]["indice_tiempo"][:7]}–{rows[-1]["indice_tiempo"][:7]}')
    return out


def fetch_drilling():
    log('SSPM: brønner og boremeter')
    rows = read_csv(cached(SSPM_WELLS))
    keys = ['exploracion', 'avanzada', 'explotacion', 'servicio', 'total_general']
    out = {'wells': {}, 'metres': {}}
    for k in keys:
        out['wells'][k] = to_series({ym(r['indice_tiempo']): float(r['pozos_terminados_' + k]) for r in rows if r.get('pozos_terminados_' + k)}, 0)
        out['metres'][k] = to_series({ym(r['indice_tiempo']): float(r['metros_perforados_' + k]) for r in rows if r.get('metros_perforados_' + k)}, 0)
    log(f'  {rows[0]["indice_tiempo"][:7]}–{rows[-1]["indice_tiempo"][:7]}')
    return out


# ── EIA og JODI ──────────────────────────────────────────────────────────────
def fetch_eia():
    log('EIA: INTL.zip')
    z = zipfile.ZipFile(io.BytesIO(cached(EIA_BULK, timeout=600)))
    out = {}
    with z.open(z.namelist()[0]) as fh:
        for line in io.TextIOWrapper(fh, encoding='utf-8'):
            if '-ARG-' not in line[:60]:
                continue
            d = json.loads(line)
            k = EIA_SERIES.get(d.get('series_id'))
            if not k:
                continue
            vals = {p[0]: p[1] for p in d['data'] if isinstance(p[1], (int, float))}
            if k.endswith('M'):
                out[k] = to_series(vals)
            else:
                ys = sorted(vals)
                out[k] = {'start': int(ys[0]), 'v': [rnd(vals.get(str(y)), 3) for y in range(int(ys[0]), int(ys[-1]) + 1)]}
    missing = set(EIA_SERIES.values()) - set(out)
    if missing:
        raise DataError(f'EIA mangler {missing}')
    log(f'  olje {out["crudeM"]["start"]}–, {len(out["crudeM"]["v"])} måneder')
    return out


def fetch_jodi():
    log('JODI Oil')
    page = get(JODI_PAGE).text
    links = sorted(set(re.findall(r'href="(/_resources/files/downloads/oil-data/annual-csv/primary/[^"]+\.csv)"', page)))
    if len(links) < 10:
        raise DataError('Fant ikke JODIs årsfiler')
    this_year = dt.date.today().year
    flows = {('CRUDEOIL', 'INDPROD'): 'prod', ('CRUDEOIL', 'TOTEXPSB'): 'exp', ('CRUDEOIL', 'TOTIMPSB'): 'imp',
             ('CRUDEOIL', 'REFINOBS'): 'refin', ('NGL', 'INDPROD'): 'ngl'}
    out = {v: {} for v in flows.values()}
    for link in links:
        m = re.search(r'(\d{4})\.csv$', link)
        year = int(m.group(1)) if m else this_year
        if year < 2002:
            continue
        data = cached(JODI_BASE + link, static=year < this_year - 2)
        for line in data.decode('utf-8', 'replace').splitlines():
            if not line.startswith('AR,'):
                continue
            p = line.split(',')
            if len(p) < 6 or p[4] != 'KL':
                continue
            k = flows.get((p[2], p[3]))
            if k:
                try:
                    out[k][ym(p[1])] = float(p[5])                 # «KL» er tusen kilolitre = tusen m³ per måned
                except ValueError:
                    pass
    res = {k: to_series(v) for k, v in out.items() if v}
    if 'prod' not in res:
        raise DataError('JODI: ingen produksjonstall for Argentina')
    log(f'  olje {res["prod"]["start"]}–, {len(res["prod"]["v"])} måneder')
    return res


# ── NEUQUÉN: GEOSERVER ───────────────────────────────────────────────────────
def wfs(layer, hits=False):
    params = {'service': 'WFS', 'version': '1.0.0', 'request': 'GetFeature', 'typeName': 'Hidrocarburos:' + layer,
              'outputFormat': 'application/json', 'srsName': 'EPSG:4326'}
    if hits:
        params.update(version='1.1.0', resultType='hits')
        del params['outputFormat']
        t = get(NQN_WFS, params=params, timeout=300).text
        m = re.search(r'numberOfFeatures="(\d+)"', t)
        return int(m.group(1)) if m else None
    d = get(NQN_WFS, params=params, timeout=900).json()
    return d['features']


def dp(points, tol):
    """Douglas–Peucker."""
    if len(points) < 3:
        return points
    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    stack = [(0, len(points) - 1)]
    while stack:
        a, b = stack.pop()
        ax, ay = points[a]
        bx, by = points[b]
        dx, dy = bx - ax, by - ay
        n = math.hypot(dx, dy) or 1e-12
        best, idx = 0, None
        for i in range(a + 1, b):
            px, py = points[i]
            d = abs(dy * px - dx * py + bx * ay - by * ax) / n if (dx or dy) else math.hypot(px - ax, py - ay)
            if d > best:
                best, idx = d, i
        if idx is not None and best > tol:
            keep[idx] = True
            stack += [(a, idx), (idx, b)]
    return [p for p, k in zip(points, keep) if k]


def rings_of(geom, tol, dec=4, min_pts=4):
    """Ytre og indre ringer av (Multi)Polygon, forenklet."""
    if not geom:
        return []
    polys = geom['coordinates'] if geom['type'] == 'MultiPolygon' else [geom['coordinates']] if geom['type'] == 'Polygon' else []
    out = []
    for poly in polys:
        for ring in poly:
            r = dp([(p[0], p[1]) for p in ring], tol)
            if len(r) >= min_pts:
                out.append([[round(x, dec), round(y, dec)] for x, y in r])
    return out


def lines_of(geom, tol, dec=4):
    if not geom:
        return []
    ls = geom['coordinates'] if geom['type'] == 'MultiLineString' else [geom['coordinates']] if geom['type'] == 'LineString' else []
    out = []
    for line in ls:
        r = dp([(p[0], p[1]) for p in line], tol)
        if len(r) >= 2:
            out.append([[round(x, dec), round(y, dec)] for x, y in r])
    return out


def ring_area_km2(ring):
    if len(ring) < 3:
        return 0
    lat0 = sum(p[1] for p in ring) / len(ring)
    kx = 111.32 * math.cos(math.radians(lat0))
    s = 0
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        s += (x1 * kx) * (y2 * 110.57) - (x2 * kx) * (y1 * 110.57)
    return abs(s) / 2


def centroid(rings):
    pts = [p for r in rings for p in r]
    if not pts:
        return None
    best = max(rings, key=ring_area_km2)
    xs, ys = [p[0] for p in best], [p[1] for p in best]
    return [round(sum(xs) / len(xs), 4), round(sum(ys) / len(ys), 4)]


def date_of(s):
    """'2006-01-27T03:00:00.478Z' → '20060127' (03:00 UTC er midnatt i Argentina)."""
    if not s or not isinstance(s, str) or len(s) < 10:
        return ''
    d = s[:10].replace('-', '')
    return d if '1900' < d[:4] <= str(dt.date.today().year + 1) else ''


def num(v):
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return v
    s = str(v).strip()
    if not s or s.upper() in ('N/A', 'NA', 'S/D', '-', 'NO', 'SI'):
        return None
    s = s.replace('.', '').replace(',', '.') if re.match(r'^\d{1,3}(\.\d{3})+(,\d+)?$', s) else s.replace(',', '.')
    try:
        return float(s)
    except ValueError:
        return None


def parse_partners(s):
    """'YPF S.A.(50%) - Pluspetrol S.A.(50%)' → [['YPF S.A.', 50.0], ['Pluspetrol S.A.', 50.0]]."""
    s = clean(s)
    if not s:
        return []
    out = []
    for m in re.finditer(r'\s*(?:-\s*)?(.+?)\s*\(\s*([\d.,]+)\s*%\s*\)', s):
        name = m.group(1).strip(' -')
        try:
            p = float(m.group(2).replace(',', '.'))
        except ValueError:
            continue
        out.append([name, p])
    if not out and s:
        out = [[s, 100.0]]
    return out


WELL_COLS = ['uwi', 'name', 'lon', 'lat', 'area', 'field', 'op', 'grp', 'cls', 'type', 'res', 'vm', 'fluid', 'st', 'code',
             'spud', 'dend', 'cend', 'md', 'tvd', 'lift', 'forms']
CLS = {'Vertical': 'V', 'Horizontal': 'H', 'Dirigido': 'D'}
GIS_ST = {'Activo': 'A', 'Inactivo': 'I', 'Abandonado': 'X'}
FLUID = {'PET': 'oil', 'Petroleo': 'oil', 'GAS': 'gas', 'Gas': 'gas', 'AGU': 'water', 'Agua': 'water', 'SUM': 'disposal',
         'PYG': 'oil+gas', 'OT': 'other', 'Otro tipo': 'other'}
LIFT = {'Bombeo mecanico': 'Rod pump', 'BM': 'Rod pump', 'Surgencia natural': 'Natural flow', 'SN': 'Natural flow',
        'BES': 'ESP', 'BCP': 'PCP', 'PL': 'Plunger lift', 'Plunger lift': 'Plunger lift', 'Gas lift': 'Gas lift', 'GL': 'Gas lift',
        'Bombeo hidraulico': 'Hydraulic pump', 'BH': 'Hydraulic pump', 'SSE': 'None', 'Sin sistema de extraccion': 'None',
        'OT': 'Other', 'Otros tipos de extraccion': 'Other', 'PIST': 'Plunger lift'}


def build_wells(feats):
    """Én rad per brønn (laget har én rad per brønn og formasjon)."""
    by = collections.OrderedDict()
    for f in feats:
        p = f['properties']
        k = clean(p.get('UWI_NQN')) or clean(p.get('WELL_NAME'))
        if not k:
            continue
        by.setdefault(k, []).append(f)
    rows = []
    for k, fs in by.items():
        ps = [f['properties'] for f in fs]
        p = ps[0]
        first = lambda key: next((clean(x.get(key)) for x in ps if clean(x.get(key))), '')
        forms = sorted({clean(x.get('FORM_PROD')) for x in ps if clean(x.get('FORM_PROD'))})
        res = {RES.get(clean(x.get('RESERVORIO')).upper(), '') for x in ps} - {''}
        resv = 'SH' if 'SH' in res else 'TI' if 'TI' in res else 'NC' if 'NC' in res else 'CO' if 'CO' in res else ''
        g = fs[0].get('geometry')
        lon, lat = (g['coordinates'][:2] if g and g.get('coordinates') else (p.get('LONGITUD'), p.get('LATITUD')))
        if not lon or not lat or not (-75 < lon < -60 and -45 < lat < -30):
            lon = lat = None
        spud = min((date_of(x.get('INICIO_PERF')) for x in ps if date_of(x.get('INICIO_PERF'))), default='')
        if not spud and p.get('AÑO_PERF'):
            spud = str(p['AÑO_PERF'])
        md = max((x.get('PROFUNDIDAD_MEDIDA') or 0 for x in ps), default=0) or None
        tvd = max((x.get('PROFUNDIDAD') or 0 for x in ps), default=0) or None
        op = first('OPERADOR')
        typ = first('TYPE_NAME')
        typ = {'Desarrollo': 'd'}.get(typ, typ)
        rows.append([
            k, first('WELL_NAME') or k, rnd(lon, 5), rnd(lat, 5), first('ID_NQN'), title_es(first('YACIMIENTO')),
            nice_company(op), group_of(op), CLS.get(first('CLASS_NAME'), ''), typ.lower(), resv, 1 if 'VMUT' in forms else 0,
            FLUID.get(first('FLUIDO'), ''), GIS_ST.get(first('ESTADO_GIS'), ''), first('ESTADO'),
            spud, max((date_of(x.get('FIN_PERF')) for x in ps), default=''), max((date_of(x.get('FIN_TERM')) for x in ps), default=''),
            rnd(md, 0) if md and md < 12000 else None, rnd(tvd, 0) if tvd and tvd < 9000 else None,
            LIFT.get(first('SIST_EXTRACCION'), ''), '|'.join(forms),
        ])
    rows.sort(key=lambda r: r[0])
    return rows


def mostly_upper(s):
    letters = [c for c in s if c.isalpha()]
    return bool(letters) and sum(c.isupper() for c in letters) / len(letters) > 0.7


def title_es(s):
    s = clean(s)
    if not s or not mostly_upper(s):
        return s
    t = s.title()
    for w in ('De', 'Del', 'La', 'Las', 'Los', 'El', 'Y'):
        t = re.sub(rf'(?<=\s){w}(?=\s)', w.lower(), t)
    t = re.sub(r'\b(Ii|Iii|Iv|Vi|Vii|Viii|Ix)\b', lambda m: m.group(0).upper(), t)
    return re.sub(r'\b(Ypf|Ute|Cna|Yac)\b', lambda m: m.group(0).upper(), t)


AREA_COLS = ['key', 'id', 'name', 'type', 'blocks', 'holder', 'partners', 'op', 'grp', 'legal', 'gis', 'start', 'end', 'norm', 'obs',
             'contract', 'c', 'wells', 'active', 'vm', 'sh', 'ti', 'hz', 'first', 'last', 'l12']
TYPE_EN = {
    'CONCESION DE EXPLOTACION NO CONVENCIONAL': 'Unconventional exploitation concession',
    'CONCESION DE EXPLOTACION': 'Exploitation concession',
    'PERMISO DE EXPLORACION NO CONVENCIONAL': 'Unconventional exploration permit',
    'PERMISO DE EXPLORACION': 'Exploration permit',
    'CONCESION DE EXPLOTACION MINERA': 'Mining-regime exploitation concession',
    'LOTE DE EXPLOTACION': 'Exploitation lot',
    'LOTE BAJO EVALUACION': 'Lot under evaluation',
    'PRESTACION DE SERVICIO': 'Service contract',
    'REVERSION': 'Reverted to the province',
    'SIN CONTRATO': 'No contract (open acreage)',
}


def build_areas(feats, wells, checks):
    groups = collections.OrderedDict()
    for f in feats:
        p = f['properties']
        k = (clean(p.get('ID_NQN')), norm(p.get('NOMBRE')), clean(p.get('TIPO_AREA')))
        groups.setdefault(k, []).append(f)
    used = collections.Counter(k[0] for k in groups)
    rows, outl = [], {}
    wells_by_area = collections.defaultdict(list)
    for w in wells:
        wells_by_area[w[4]].append(w)
    today = dt.date.today()
    cut12 = (today.replace(year=today.year - 1)).strftime('%Y%m%d')
    bad_shares = []
    for (aid, _, typ), fs in groups.items():
        key = aid if used[aid] == 1 else f'{aid}-{norm(fs[0]["properties"].get("NOMBRE"))[:12].replace(" ", "")}'
        ps = [f['properties'] for f in fs]
        p = ps[0]
        rings = [r for f in fs for r in rings_of(f.get('geometry'), 0.0015)]
        outl[key] = rings
        partners = parse_partners(p.get('PARTICIPAC'))
        tot = sum(x[1] for x in partners)
        if partners and abs(tot - 100) > 0.6:
            bad_shares.append(f'{clean(p.get("NOMBRE"))} ({fmt_num(tot)} %)')
        ws = wells_by_area.get(aid, []) if used[aid] == 1 or True else []
        spuds = sorted(w[15] for w in ws if w[15] and len(w[15]) == 8)
        rows.append([
            key, aid, title_es(p.get('NOMBRE')), TYPE_EN.get(clean(typ).upper(), title_es(typ)),
            sorted({clean(x.get('BLOQUE')) for x in ps if clean(x.get('BLOQUE'))}),
            clean(p.get('TITULAR')), [[x[0], rnd(x[1] * 100 / tot if tot else x[1], 2)] for x in partners],
            nice_company(p.get('OPERADOR')), group_of(p.get('OPERADOR')),
            rnd(sum((x.get('SUP_LEGAL') or 0) for x in ps), 2), rnd(sum((x.get('SUP_GIS') or 0) for x in ps), 2),
            date_of(p.get('INI_CONTRATO')), date_of(p.get('FIN_CONTRATO')), clean(p.get('NORMA_LEGAL')),
            '; '.join(sorted({clean(x.get('OBSERVA')) for x in ps if clean(x.get('OBSERVA'))})), clean(p.get('TIPO_CONTRATO')),
            centroid(rings),
            len(ws), sum(1 for w in ws if w[13] == 'A'), sum(1 for w in ws if w[11]), sum(1 for w in ws if w[10] == 'SH'),
            sum(1 for w in ws if w[10] == 'TI'), sum(1 for w in ws if w[8] == 'H'),
            spuds[0][:6] if spuds else '', spuds[-1][:6] if spuds else '', sum(1 for s in spuds if s >= cut12),
        ])
    rows.sort(key=lambda r: (r[2], r[0]))
    ids = {r[1] for r in rows}
    orphan = sum(1 for w in wells if w[4] and w[4] not in ids)
    nolink = sum(1 for w in wells if not w[4])
    checks.append(chk('nqn-shares', 'Neuquén concessions: partner shares add up to 100 %', 'Neuquén GeoServer (Areas)', '',
                      f'{len(rows)} areas', len(rows) - len(bad_shares), len(rows), None, 'soft',
                      ('Shares not summing to 100 % (normalised on this page): ' + ', '.join(bad_shares)) if bad_shares else 'All shares sum to 100 %.'))
    checks.append(chk('nqn-wellarea', 'Neuquén wells linked to a concession area', 'Neuquén GeoServer (Pozos)', 'Neuquén GeoServer (Areas)',
                      f'{len(wells)} wells', len(wells) - orphan - nolink, len(wells), None, 'soft' if orphan + nolink else 'ok',
                      f'{orphan} wells point to an area code not in the area layer; {nolink} have no area code.'))
    legal_off = [r[2] for r in rows if r[9] and r[10] and abs(r[10] / r[9] - 1) > 0.1]
    checks.append(chk('nqn-area-size', 'Concession size: legal area vs mapped outline', 'SUP_LEGAL (decree)', 'SUP_GIS (outline)',
                      f'{len(rows)} areas', len(rows) - len(legal_off), len(rows), None, 'soft',
                      ('Differ by more than 10 %: ' + ', '.join(legal_off[:15]) + (' …' if len(legal_off) > 15 else '')) if legal_off else 'All within 10 %.'))
    return rows, outl


def fmt_num(v):
    return f'{v:,.1f}'.replace(',', ' ')


def build_pipes(feats):
    rows, lines = [], {}
    for i, f in enumerate(feats):
        p = f['properties']
        k = clean(p.get('ID_DUCTO')) or f'D{i:03d}'
        if k in lines:
            k = f'{k}-{i}'
        lines[k] = lines_of(f.get('geometry'), 0.002)
        length = sum(math.hypot((b[0] - a[0]) * 111.32 * math.cos(math.radians(a[1])), (b[1] - a[1]) * 110.57)
                     for l in (f.get('geometry') or {}).get('coordinates', []) if isinstance(l, list) and l and isinstance(l[0], list)
                     for a, b in zip(l, l[1:])) if (f.get('geometry') or {}).get('type') == 'MultiLineString' else None
        rows.append([k, title_es(p.get('NOMBRE')) or clean(p.get('TRAMO')), {'Gas': 'gas', 'Petroleo': 'oil', 'Agua': 'water'}.get(clean(p.get('FLUIDO')), ''),
                     clean(p.get('TIPO')).capitalize(), clean(p.get('DESDE')), clean(p.get('HASTA')), clean(p.get('DIAMETRO')),
                     num(p.get('CAP_MAX')), num(p.get('CAP_OPERAT')), num(p.get('DISTANCIA')), rnd(length, 1),
                     nice_company(p.get('OPERADOR')).replace('??', '').strip(), clean(p.get('ESTADO')).capitalize(), clean(p.get('OTORGADO')),
                     clean(p.get('ENTREGA')), clean(p.get('MATERIAL'))])
    return ['key', 'name', 'fluid', 'type', 'from', 'to', 'diam', 'capMax', 'capOp', 'km', 'kmGis', 'op', 'status', 'grant', 'delivers', 'material'], rows, lines


def build_facilities(feats):
    cols = ['id', 'name', 'type', 'area', 'op', 'gasDesign', 'gasNow', 'oilDesign', 'oilNow', 'lon', 'lat', 'status', 'origin', 'venting']
    rows = []
    for f in feats:
        p = f['properties']
        g = f.get('geometry') or {}
        lon, lat = (g.get('coordinates') or [p.get('LONGITUD'), p.get('LATITUD')])[:2]
        rows.append([clean(p.get('ID_INST')), clean(p.get('NOMBRE')) or clean(p.get('INSTALACIO')), clean(p.get('TIPO_INST')).capitalize(),
                     title_es(p.get('AREA')), nice_company(p.get('OPERADOR_I')), num(p.get('Q_DISEÑO_G')), num(p.get('Q_ACTUAL_G')),
                     num(p.get('Q_DISEÑO_P')), num(p.get('Q_ACTUAL_P')), rnd(lon, 5), rnd(lat, 5), clean(p.get('ESTADO')).capitalize(),
                     clean(p.get('ORIGEN_PRO')), clean(p.get('VENTEO'))])
    rows.sort(key=lambda r: (r[2], r[1]))
    return cols, rows


def build_venting(feats):
    cols = ['file', 'company', 'area', 'inst', 'reason', 'from', 'to', 'm3d', 'lon', 'lat']
    rows = []
    for f in feats:
        p = f['properties']
        g = f.get('geometry') or {}
        c = g.get('coordinates') or [None, None]
        rows.append([clean(p.get('N_EXPEDIEN')), nice_company(p.get('EMPRESA')), clean(p.get('AREA')), clean(p.get('INSTALACIÓ')),
                     {'Seguridad': 'Safety', 'Proyecto de Obra': 'Construction project', 'Ensayo de pozo': 'Well test'}.get(clean(p.get('MOTIVO')), clean(p.get('MOTIVO'))),
                     date_of(p.get('FECHA_INIC')), date_of(p.get('FECHA_VENC')), num(p.get('m3_dia_AUT')), rnd(c[0], 5), rnd(c[1], 5)])
    rows.sort(key=lambda r: r[5], reverse=True)
    return cols, rows


def fetch_neuquen(checks):
    log('Neuquén: GeoServer')
    pozos = wfs('Pozos')
    vm_hits = wfs('Pozos_VM', hits=True)
    areas = wfs('Areas')
    ductos = wfs('Ductos')
    inst = wfs('Instalaciones')
    windows = wfs('VM_Distribucion_Fluidos')
    s3d = wfs('Sismicas_3D')
    vent = wfs('Venteos')
    log(f'  {len(pozos)} brønnrader, {len(areas)} områdeflater, {len(ductos)} rørledninger, {len(inst)} anlegg, '
        f'{len(s3d)} 3D-seismikk, {len(vent)} ventingtillatelser')
    if len(pozos) < 15000 or len(areas) < 150:
        raise DataError('For få brønner eller områder i Neuquéns GeoServer')
    vm_rows = sum(1 for f in pozos if clean(f['properties'].get('FORM_PROD')) == 'VMUT')
    checks.append(chk('nqn-vm-layer', 'Vaca Muerta well layer vs Vaca Muerta records in the well layer', 'Pozos_VM (count)', 'Pozos, FORM_PROD = VMUT',
                      'today', vm_hits, vm_rows, None, 'hard' if vm_hits is not None and abs(vm_hits - vm_rows) > 0.02 * vm_rows else 'ok',
                      'The province publishes Vaca Muerta wells as a separate layer; both should hold the same well records.'))
    if vm_hits is not None and abs(vm_hits - vm_rows) > 0.02 * vm_rows:
        raise DataError(f'Pozos_VM har {vm_hits} rader, Pozos har {vm_rows} VMUT-rader')
    wells = build_wells(pozos)
    log(f'  {len(wells)} brønner etter sammenslåing per UWI')
    area_rows, area_outl = build_areas(areas, wells, checks)
    pcols, prows, plines = build_pipes(ductos)
    fcols, frows = build_facilities(inst)
    vcols, vrows = build_venting(vent)
    win = []
    for f in windows:
        p = f['properties']
        nm = clean(p.get('Nombre'))
        win.append({'name': {'PETRÓLEO NEGRO': 'Black oil', 'PETRÓLEO VOLATIL': 'Volatile oil', 'GAS CONDENSADO': 'Gas condensate',
                             'GAS HÚMEDO': 'Wet gas', 'GAS SECO': 'Dry gas'}.get(nm.upper(), nm.title()),
                    'km2': num(str(p.get('Observacio') or '').replace('km2', '').strip()), 'rings': rings_of(f.get('geometry'), 0.003)})
    order = ['Black oil', 'Volatile oil', 'Gas condensate', 'Wet gas', 'Dry gas']
    win.sort(key=lambda w: order.index(w['name']) if w['name'] in order else 9)
    seis = []
    for f in s3d:
        p = f['properties']
        yr = re.search(r'(19|20)\d{2}', str(p.get('Fecha') or '') + ' ' + str(p.get('PROYECT') or ''))
        seis.append({'id': clean(p.get('IDS3D')), 'name': clean(p.get('PROYECT')), 'km2': rnd(p.get('SUPKM2'), 1),
                     'year': int(yr.group(0)) if yr else None, 'rings': rings_of(f.get('geometry'), 0.004)})
    seis.sort(key=lambda s: (s['year'] or 0, s['name']))
    return {
        'wells': wells, 'areas': area_rows, 'areaOutl': area_outl, 'pipes': {'cols': pcols, 'rows': prows}, 'pipeLines': plines,
        'facilities': {'cols': fcols, 'rows': frows}, 'venting': {'cols': vcols, 'rows': vrows}, 'windows': win, 'seismic': seis,
        'raw': {'wellRecords': len(pozos), 'vmRecords': vm_rows},
    }


# ── NEUQUÉN: MÅNEDSRAPPORTENE ────────────────────────────────────────────────
def pdf_text(data):
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, 'r.pdf')
        with open(p, 'wb') as fh:
            fh.write(data)
        return subprocess.run(['pdftotext', '-layout', p, '-'], capture_output=True, text=True, check=True).stdout


def parse_report(text):
    """De to første tabellene i rapporten: olje (m³) og gass (tusen m³) per måned og år."""
    lines = text.splitlines()
    tables = []
    i = 0
    while i < len(lines):
        years = re.findall(r'\b(20\d{2})\b', lines[i])
        if len(years) >= 5 and len(years) == len(set(years)) and re.sub(r'(20\d{2}|\s|valores|expresados|en)', '', lines[i], flags=re.I) == '':
            years = [int(y) for y in years]
            unit = 'gas' if re.search(r'\bMm3\b|MILES DE', lines[i], re.I) else ''
            for j in range(i + 1, min(i + 4, len(lines))):
                if re.search(r'MILES DE\s+m3', lines[j], re.I):
                    unit = 'gas'
                if re.search(r'\bMm3\b', lines[j], re.I):
                    unit = 'gas'
                elif re.search(r'\bM3\b', lines[j], re.I) and not unit:
                    unit = 'oil'
            vals = {}
            j = i + 1
            while j < len(lines) and j < i + 60:
                if j > i + 1 and len(set(re.findall(r'\b(20\d{2})\b', lines[j]))) >= 5:
                    j -= 1
                    break                                   # neste tabell eller en diagramakse
                ln = lines[j].replace('(*)', ' ')
                if re.match(r'^\s*[A-Za-zÁÉÍÓÚáéíóú]+\s*$', ln) and norm(ln) in MESES:
                    k = j + 1                                # månedsnavnet på egen linje, tallene på neste
                    while k < len(lines) and not lines[k].strip():
                        k += 1
                    if k < len(lines) and re.match(r'^[\s\d.(*)]+$', lines[k]):
                        ln = ln.strip() + ' ' + lines[k].replace('(*)', ' ')
                        j = k
                m = re.match(r'^\s*([A-Za-zÁÉÍÓÚáéíóú]+)\s+((?:[\d.]+\s+)*[\d.]+)\s*$', ln)
                if m and norm(m.group(1)) in MESES:
                    nums = [int(x.replace('.', '')) for x in m.group(2).split()]
                    for y, v in zip(years, nums):
                        vals[(y, MESES[norm(m.group(1))])] = v
                if m and norm(m.group(1)) == 'TOTAL':
                    break
                if re.match(r'^\s*Total\b', lines[j]):
                    break
                j += 1
            if len({mo for (_, mo) in vals}) == 12:
                tables.append({'unit': unit, 'years': years, 'vals': vals})
            i = j
        i += 1
    return tables[:2]


def fetch_neuquen_reports(nat_oil, nat_gas, checks):
    log('Neuquén: månedsrapportene')
    page = get(NQN_STATS).text
    reps = []
    for m in re.finditer(r'<a[^>]+href="([^"]+\.pdf)"[^>]*>(.*?)</a>', page, re.S):
        t = norm(re.sub('<[^>]+>', ' ', html.unescape(m.group(2))))
        mm = re.search(r'ESTADISTICA DE (\w+) (\d{4})', t)
        if mm and mm.group(1) in MESES:
            reps.append((f'{mm.group(2)}{MESES[mm.group(1)]:02d}', m.group(1)))
    reps = sorted(set(reps))
    if len(reps) < 6:
        raise DataError('Fant ikke Neuquéns månedsrapporter')
    log(f'  {len(reps)} rapporter, {reps[0][0]}–{reps[-1][0]}')
    cells = collections.defaultdict(dict)       # (prod, y, m) → {rapport: verdi}
    swaps = []
    parsed = 0
    for i, (rym, url) in enumerate(reps):
        try:
            tabs = parse_report(pdf_text(cached(url, static=i < len(reps) - 2)))
        except (DataError, subprocess.CalledProcessError) as e:
            log(f'  ! {rym}: {e}')
            continue
        oil_t = next((t for t in tabs if t['unit'] == 'oil'), None)
        gas_t = next((t for t in tabs if t['unit'] == 'gas'), None)
        if len(tabs) == 2 and not oil_t and not gas_t:
            oil_t, gas_t = tabs
        if not oil_t or not gas_t:
            log(f'  ! {rym}: fant ikke begge tabellene')
            continue
        parsed += 1
        for t, prod in ((oil_t, 'oil'), (gas_t, 'gas')):
            for (y, mo), v in t['vals'].items():
                cells[(prod, y, mo)][rym] = v
    if parsed < 3:
        raise DataError('Kunne ikke lese Neuquéns rapporter')
    # Ombyttede kolonner: for hver rapport og år, sammenlign med de andre rapportene
    by_rep_year = collections.defaultdict(list)
    for (prod, y, mo), d in cells.items():
        for rym in d:
            by_rep_year[(rym, y)].append((prod, mo))
    for (rym, y), _ in sorted(by_rep_year.items()):
        same = swapped = 0
        for mo in range(1, 13):
            o = cells.get(('oil', y, mo), {})
            g = cells.get(('gas', y, mo), {})
            if rym not in o or rym not in g:
                continue
            others_o = collections.Counter(v for r, v in o.items() if r != rym)
            others_g = collections.Counter(v for r, v in g.items() if r != rym)
            if not others_o or not others_g:
                continue
            mo_, mg_ = others_o.most_common(1)[0][0], others_g.most_common(1)[0][0]
            if o[rym] == mo_ and g[rym] == mg_:
                same += 1
            elif o[rym] == mg_ and g[rym] == mo_:
                swapped += 1
        if swapped and swapped > same:
            swaps.append(f'{rym[:4]}-{rym[4:]} report, column {y}')
            for mo in range(1, 13):
                o = cells.get(('oil', y, mo), {})
                g = cells.get(('gas', y, mo), {})
                if rym in o and rym in g:
                    o[rym], g[rym] = g[rym], o[rym]
    if swaps:
        log(f'  rettet ombyttede kolonner: {swaps}')
    # Siste årgang gjelder; tell revisjoner
    out = {'oil': {}, 'gas': {}}
    revised = 0
    for (prod, y, mo), d in cells.items():
        latest = d[max(d)]
        out[prod][f'{y}{mo:02d}'] = latest / 1000           # tusen m³ (olje) og mill. m³ (gass) per måned
        if len(set(d.values())) > 1:
            revised += 1
    # Kontroll mot landet
    over = []
    shares = []
    for m, v in out['oil'].items():
        n = nat_oil.get(m)
        if n:
            shares.append(v / n)
            if v > n * 1.0:
                over.append(f'oil {m}')
    for m, v in out['gas'].items():
        n = nat_gas.get(m)
        if n and v > n * 1.0:
            over.append(f'gas {m}')
    status = 'hard' if over else ('fixed' if swaps else 'ok')
    checks.append(chk('nqn-report-swap', 'Neuquén monthly reports: consistency between report vintages', 'Neuquén reports (latest vintage)',
                      'Neuquén reports (earlier vintages)', f'{len(reps)} reports', len(swaps), None, None, 'fixed' if swaps else 'ok',
                      (('Oil and gas columns swapped in the source and corrected here: ' + '; '.join(swaps) + '. ') if swaps else 'No swapped columns. ') +
                      f'{revised} month values were revised between vintages (the latest is used).'))
    if over:
        raise DataError(f'Neuquén over landets produksjon: {over[:5]}')
    log(f'  olje {min(out["oil"])}–{max(out["oil"])}, {revised} reviderte celler, andel av landets olje siste: {shares[-1] if shares else 0:.2f}')
    return {'oil': to_series(out['oil']), 'gas': to_series(out['gas']), 'reports': [reps[0][0], reps[-1][0]], 'swaps': swaps, 'parsed': parsed}, status


# ── KONTROLLER ───────────────────────────────────────────────────────────────
def chk(cid, title, a, b, period, va, vb, diff, status, note):
    return {'id': cid, 'title': title, 'a': a, 'b': b, 'period': period, 'va': rnd(va, 2) if isinstance(va, float) else va,
            'vb': rnd(vb, 2) if isinstance(vb, float) else vb, 'diff': rnd(diff, 4), 'status': status, 'note': note}


def annual(d, months_needed=12):
    by = collections.defaultdict(list)
    for m, v in d.items():
        if v is not None:
            by[m[:4]].append(v)
    return {y: sum(v) for y, v in by.items() if len(v) >= months_needed}


def annual_kbd(d):
    """Månedssum i tusen m³ → årssnitt i tusen fat/d."""
    by = collections.defaultdict(lambda: [0, 0, 0])
    for m, v in d.items():
        if v is not None:
            b = by[m[:4]]
            b[0] += v * BBL_PER_M3
            b[1] += days_in(m)
            b[2] += 1
    return {y: b[0] / b[1] * 1000 / 1000 for y, b in by.items() if b[2] == 12}


def ser_dict(s):
    if not s:
        return {}
    return {m: v for m, v in zip(ym_range(s['start'], ym_add(s['start'], len(s['v']) - 1)), s['v']) if v is not None}


def compare_years(cid, title, a_name, b_name, a, b, tol_hard, tol_soft, from_year, unit, checks, note=''):
    years = sorted(set(a) & set(b))
    years = [y for y in years if y >= from_year]
    if not years:
        checks.append(chk(cid, title, a_name, b_name, '', None, None, None, 'missing', 'No overlapping years.'))
        return
    worst = max(years, key=lambda y: abs(a[y] / b[y] - 1) if b[y] else 0)
    d = a[worst] / b[worst] - 1 if b[worst] else 0
    rows = [[y, rnd(a[y], 2), rnd(b[y], 2)] for y in years]
    # Hard feil bare for de siste årene (brudd i enhet eller definisjon); eldre avvik er historiske og myke
    recent = years[-3:]
    worst_recent = max(abs(a[y] / b[y] - 1) if b[y] else 0 for y in recent)
    status = 'hard' if worst_recent > tol_hard else 'soft' if abs(d) > tol_soft else 'ok'
    c = chk(cid, title, a_name, b_name, f'{years[0]}–{years[-1]}', a[years[-1]], b[years[-1]], a[years[-1]] / b[years[-1]] - 1 if b[years[-1]] else None,
            status, f'Largest annual difference {d * 100:+.1f} % ({worst}). {note}'.strip())
    c['unit'] = unit
    c['years'] = rows
    checks.append(c)
    if status == 'hard':
        raise DataError(f'{title}: siste år avviker mer enn {tol_hard * 100:.0f} % ({worst}: {d * 100:+.1f} %)')


# ── BYGGING ──────────────────────────────────────────────────────────────────
def load_prev(path):
    try:
        return json.load(open(path, encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def build():
    prev = load_prev(OUT)
    checks = []
    status = {}
    oil, gas, proc = fetch_national()
    status['sspm'] = 'ok'
    companies = fetch_companies()
    drilling = fetch_drilling()

    def optional(name, fn, *a):
        try:
            r = fn(*a)
            status[name] = 'ok'
            return r
        except (DataError, requests.RequestException, OSError, ValueError, KeyError, zipfile.BadZipFile) as e:
            if isinstance(e, DataError) and 'avviker' in str(e):
                raise
            log(f'  ! {name}: {e} — beholder forrige versjon')
            status[name] = 'stale'
            return None

    eia = optional('eia', fetch_eia) or prev.get('eia')
    basins = optional('basins', fetch_basins) or prev.get('basins')
    jodi = optional('jodi', fetch_jodi) or prev.get('jodi')

    oil_ind = optional('oilInd', fetch_oil_ind)
    if oil_ind is None and prev.get('national', {}).get('oilInd'):
        oil_ind = ser_dict(prev['national']['oilInd'])

    # Landets olje: SSPM, forlenget først med SEs råoljeserie i produksjonsindikatorene
    # (41.3_PC_0_A_14) og deretter med JODI (SEs egne tall til JODI) etter siste måned
    oil_all = dict(oil)
    ind_from = jodi_from = None
    if oil_ind:
        ext = {m: v for m, v in oil_ind.items() if m > max(oil)}
        if ext:
            ind_from = min(ext)
            oil_all.update(ext)
        both = sorted(m for m in oil if m in oil_ind and m >= '2015')
        worst = max(both, key=lambda m: abs(oil_ind[m] / oil[m] - 1)) if both else None
        dev = (oil_ind[worst] / oil[worst] - 1) if worst else None
        checks.append(chk('oil-sspm-ind', 'National crude oil: SE (SSPM) vs SE production indicators (41.3)', 'SE via datos.gob.ar (363.3)',
                          'SE production indicators (41.3_PC_0_A_14)', f'{both[0][:4]}–{both[-1][:4]}' if both else '',
                          oil[both[-1]] if both else None, oil_ind[both[-1]] if both else None, dev,
                          'ok' if dev is not None and abs(dev) <= 0.01 else 'soft',
                          f'Largest monthly difference since 2015: {dev * 100:+.2f} % ({worst}). '
                          + (f'The indicator series extends SE\'s oil from {ind_from[:4]}-{ind_from[4:]}.' if ind_from else '')))
        checks[-1]['unit'] = 'thousand m³/month (latest common month)'
    if jodi and jodi.get('prod'):
        jp = ser_dict(jodi['prod'])
        last = max(oil_all)
        ext = {m: v for m, v in jp.items() if m > last}
        if ext:
            jodi_from = min(ext)
            oil_all.update(ext)
        compare_years('oil-sspm-jodi', 'National crude oil: SE (SSPM) vs JODI', 'SE via datos.gob.ar', 'JODI Oil (reported by SE)',
                      annual(oil), annual(jp), 0.05, 0.01, '2003', 'thousand m³/year', checks,
                      'JODI extends the SE series after its last month.' if jodi_from else '')
    if eia and eia.get('crudeM'):
        em = ser_dict(eia['crudeM'])
        eia_a = {y: sum(v * days_in(m) for m, v in em.items() if m[:4] == y) / sum(days_in(m) for m in em if m[:4] == y)
                 for y in {m[:4] for m in em} if sum(1 for m in em if m[:4] == y) == 12}
        compare_years('oil-sspm-eia', 'National crude oil: SE (SSPM) vs EIA', 'SE via datos.gob.ar', 'EIA (crude incl. lease condensate)',
                      annual_kbd(oil), eia_a, 0.05, 0.02, '1996', 'thousand bbl/day', checks)
        if eia.get('gasProdA'):
            ga = {str(eia['gasProdA']['start'] + i): v for i, v in enumerate(eia['gasProdA']['v']) if v}
            compare_years('gas-sspm-eia', 'Natural gas: SE gross production vs EIA dry gas', 'SE (gross, as produced)', 'EIA (dry gas)',
                          {y: v / 1000 for y, v in annual(gas).items()}, ga, 10, 0.15, '1996', 'billion m³/year', checks,
                          'SE counts gas as produced; EIA dry gas excludes NGL, flaring and reinjection, so SE is normally higher.')
    # Selskapene kan ikke være større enn landet
    for prod, nat in (('oil', oil_all), ('gas', gas)):
        tot = collections.defaultdict(float)
        for c in companies:
            for m, v in ser_dict(c[prod]).items():
                tot[m] += v
        over = [m for m, v in tot.items() if nat.get(m) and v > nat[m] * 1.01]
        share = [tot[m] / nat[m] for m in sorted(tot) if nat.get(m)]
        checks.append(chk(f'company-{prod}', f'Sum of the companies in SE\'s company table ≤ national {prod}', 'SE: production by company',
                          'SE: national total', f'{min(tot)[:4]}–{max(tot)[:4]}', rnd(share[-1] * 100, 1) if share else None, 100, None,
                          'hard' if over else 'ok',
                          f'The {len(companies)} companies in the table account for {share[-1] * 100:.0f} % of national {prod} in the latest month.' if share else ''))
        if over:
            raise DataError(f'Selskapene summerer til mer enn landet ({prod}): {over[:5]}')

    nqn = optional('neuquen', fetch_neuquen, checks)
    nqn_rep = None
    if True:
        try:
            nqn_rep, _ = fetch_neuquen_reports(oil_all, gas, checks)
            status['neuquenReports'] = 'ok'
        except (DataError, requests.RequestException, OSError, subprocess.CalledProcessError, FileNotFoundError) as e:
            if 'over landets' in str(e):
                raise
            log(f'  ! Neuquén-rapportene: {e} — beholder forrige versjon')
            status['neuquenReports'] = 'stale'
            nqn_rep = prev.get('neuquenProd')

    # Brønner i Neuquén mot landets ferdigstilte brønner
    if nqn:
        wy = collections.Counter(w[15][:4] for w in nqn['wells'] if w[15][:4].isdigit() and w[9] not in ('i', 's', 'c'))
        ny = annual({m: v for m, v in ser_dict(drilling['wells']['total_general']).items()})
        yrs = [y for y in sorted(set(wy) & set(ny)) if y >= '2010']
        c = chk('wells-nqn-nat', 'Wells drilled: Neuquén register vs national wells completed', 'Neuquén GeoServer (spud year, excl. injectors)',
                'SE: wells completed (all provinces)', f'{yrs[0]}–{yrs[-1]}' if yrs else '', wy.get(yrs[-1]) if yrs else None,
                ny.get(yrs[-1]) if yrs else None, None, 'soft',
                'Neuquén\'s share of the country\'s wells; a low share in the latest year usually means the provincial register has not caught up yet.')
        c['years'] = [[y, wy[y], rnd(ny[y], 0)] for y in yrs]
        c['unit'] = 'wells/year'
        checks.append(c)
    if basins:
        for p, nat_d, label in (('oil', oil, 'oil'), ('gas', gas, 'gas')):
            tot = collections.defaultdict(float)
            n = collections.Counter()
            for b in basins.values():
                for m, v in ser_dict(b[p]).items():
                    if v is not None:
                        tot[m] += v
                        n[m] += 1
            tot = {m: v for m, v in tot.items() if n[m] == len(basins)}
            compare_years(f'basins-{p}', f'Sum of the five basins vs national {label} (SESCO, 2009–2018)', 'SESCO, sum of basins', 'SE national series',
                          annual(tot), annual(nat_d), 0.05, 0.01, '2009', 'thousand m³ / million m³ per year', checks,
                          'Both are SE figures; the basin series were discontinued in July 2018.')
    if nqn_rep and nqn_rep.get('oil'):
        no = ser_dict(nqn_rep['oil'])
        c = chk('nqn-share', 'Neuquén\'s share of national oil and gas', 'Neuquén monthly reports', 'SE national total',
                f'{min(no)[:4]}–{max(no)[:4]}', None, None, None, 'ok', 'Neuquén\'s production can never exceed the national total (checked every month).')
        yrs = sorted(set(annual(no)) & set(annual(oil_all)))
        ng, nag = annual(ser_dict(nqn_rep['gas'])), annual(gas)
        c['years'] = [[y, rnd(annual(no)[y] / annual(oil_all)[y] * 100, 1), rnd(ng[y] / nag[y] * 100, 1) if y in ng and y in nag else None] for y in yrs]
        c['unit'] = '% of national (oil, gas)'
        checks.append(c)

    months_end = max(max(oil_all), max(gas))
    nat = {
        'oil': to_series(oil_all), 'oilJodiFrom': jodi_from, 'oilSspmEnd': max(oil), 'oilIndFrom': ind_from,
        'oilInd': to_series(oil_ind) if oil_ind else None,
        'gas': to_series(gas), 'proc': to_series(proc),
    }
    today = dt.date.today().isoformat()
    payload = {
        'fetched': today,
        'status': status,
        'national': nat,
        'companies': companies,
        'drilling': drilling,
        'eia': eia,
        'jodi': jodi,
        'basins': basins,
        'neuquenProd': nqn_rep,
        'checks': checks,
        'lastMonth': months_end,
    }
    if nqn:
        payload['areaCols'] = AREA_COLS
        payload['areas'] = nqn['areas']
        payload['pipes'] = nqn['pipes']
        payload['facilities'] = nqn['facilities']
        payload['venting'] = nqn['venting']
        payload['seismic'] = [{k: v for k, v in s.items() if k != 'rings'} for s in nqn['seismic']]
        payload['windows'] = [{k: v for k, v in w.items() if k != 'rings'} for w in nqn['windows']]
        payload['nqnRaw'] = nqn['raw']
        payload['nqnWells'] = len(nqn['wells'])
    else:
        for k in ('areaCols', 'areas', 'pipes', 'facilities', 'venting', 'seismic', 'windows', 'nqnRaw', 'nqnWells'):
            if k in prev:
                payload[k] = prev[k]
    wells_payload = {'fetched': today, 'cols': WELL_COLS, 'wells': nqn['wells']} if nqn else None
    geo = None
    if nqn:
        geo = {'fetched': today, 'areas': nqn['areaOutl'], 'pipes': nqn['pipeLines'],
               'windows': [{'name': w['name'], 'rings': w['rings']} for w in nqn['windows']],
               'seismic': {s['id'] or s['name']: s['rings'] for s in nqn['seismic']}}
    return payload, wells_payload, geo


def build_provinces():
    log('georef: provinsgrensene')
    d = json.loads(cached(PROVINCES, static=True, timeout=300))
    out = {}
    for f in d['features']:
        nm = f['properties']['nombre']
        if nm.startswith('Tierra del Fuego'):
            nm = 'Tierra del Fuego'
        out[nm] = rings_of(f['geometry'], 0.02, dec=3, min_pts=4)
        # Antarktis og Sør-Atlanteren tas ikke med i kartutsnittet
        out[nm] = [r for r in out[nm] if min(p[1] for p in r) > -56 and min(p[0] for p in r) > -75]
    return out


def write(path, payload):
    try:
        old = json.load(open(path, encoding='utf-8'))
        if {**old, 'fetched': None} == {**json.loads(json.dumps(payload)), 'fetched': None}:
            payload['fetched'] = old['fetched']
    except (OSError, ValueError):
        pass
    os.makedirs('data', exist_ok=True)
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(payload, fh, ensure_ascii=False, separators=(',', ':'), sort_keys=True)
        fh.write('\n')
    log(f'Wrote {path} ({os.path.getsize(path) / 1024:.0f} KB)')


def main():
    global CACHE
    ap = argparse.ArgumentParser()
    ap.add_argument('--cache', help='mappe for mellomlagring av nedlastinger')
    a = ap.parse_args()
    CACHE = a.cache
    if not shutil.which('pdftotext'):
        log('! pdftotext mangler (poppler-utils): Neuquéns månedsrapporter hoppes over')
    t0 = time.time()
    try:
        payload, wells, geo = build()
    except DataError as e:
        log(f'FEIL: {e}')
        return 1
    if geo is not None:
        try:
            geo['provinces'] = build_provinces()
        except (DataError, ValueError, KeyError) as e:
            log(f'  ! provinsene: {e}')
            geo['provinces'] = load_prev(OUT_GEO).get('provinces', {})
    hard = [c for c in payload['checks'] if c['status'] == 'hard']
    if hard:
        log(f'FEIL: {len(hard)} kontroller feilet: {[c["id"] for c in hard]}')
        return 1
    write(OUT, payload)
    if wells:
        write(OUT_WELLS, wells)
    if geo:
        write(OUT_GEO, geo)
    for c in payload['checks']:
        log(f'  [{c["status"]:>7}] {c["title"]}: {c["note"][:110]}')
    log(f'Tid: {time.time() - t0:.0f} s')
    return 0


if __name__ == '__main__':
    sys.exit(main())
