#!/usr/bin/env python3
"""Argentina: produksjon per brønn (Capítulo IV) og frakkingdata (Adjunto IV)
fra Secretaría de Energía (SE), for argentina.html.

Kjøres av update-argentina.yml og kan også kjøres for hånd. SEs portal
datos.energia.gob.ar har ikke svart fra noe sted siden sommeren 2026; da
hentes SEs egne årsfiler fra arkivkopiene i Internet Archives Wayback
Machine (web.archive.org, nyeste kopi med status 200). År uten arkivkopi
hoppes over; mangler måneder midt i serien, stopper kjøringen. År uten
en fullstendig, ordinær årsfil (også kopier tatt før mars året etter) hentes
fra PetroDB på Hugging Face (sumpalabs/petrodb, CC BY 4.0), som har SEs
Capítulo IV per brønn og måned; krever pyarrow, og kontrolleres mot SEs egen
årsfil og SEs serie per basseng. Filene
lastes ned til et mellomlager utenfor repoet, og skriptet regner ut
sammendrag og skriver tre små filer:

  data/argentina_se.json          landet, bassenger, provinser, ressurstype,
                                  selskaper og konsesjoner per måned; typekurver
                                  for Vaca Muerta; frakking per år; kontroller
  data/argentina_se_wells.json    brønner i Neuquén og Vaca Muerta: årlig
                                  produksjon, kumulativt, siste 12 måneder
  data/argentina_se_catalog.json  alle datasettene på portalen (for neste steg:
                                  konsesjoner og reserver)

Bruk (fra repoets rotmappe):

  python3 -m pip install requests pyarrow  # én gang
  python3 fetch_argentina_se.py --list     # test tilgang, skriv katalogen
  python3 fetch_argentina_se.py            # last ned og bygg (første gang lenge)

Valg: --from ÅR (første år med brønnproduksjon, standard 2012), --cache MAPPE
(standard ~/.cache/ncs-argentina-se), --offline (bruk bare mellomlageret),
--refresh (last ned alt på nytt), --out MAPPE (standard data).

Kontroller: SEs sum per måned mot landets serie (datos.gob.ar) og Neuquéns
sum mot provinsens rapporter (begge fra data/argentina.json), duplikater,
ufullstendig siste måned, og hvor mange brønner som finnes igjen på tvers
av kildene. Harde avvik (for eksempel feil enhet) stopper uten å skrive noe.
Kolonnene finnes ved navn med alternativer; mangler en nødvendig kolonne,
skriver skriptet ut kolonnene filen faktisk har og stopper.

Data: Secretaría de Energía, datos.energia.gob.ar, CC BY 4.0.
"""

import argparse
import array
import collections
import csv
import functools
import io
import json
import os
import re
import statistics
import sys
import time
import unicodedata
import zipfile

try:
    import requests
except ImportError:
    sys.exit('Mangler requests: kjør  python3 -m pip install requests  og prøv igjen.')

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fetch_argentina as FA  # noqa: E402  (felles navn på selskaper, serier, kontroller)

PORTALS = ['http://datos.energia.gob.ar', 'https://datos.energia.gob.ar']
UA = 'Mozilla/5.0 (compatible; ncs-insight data fetch)'
ARGENTINA_JSON = 'data/argentina.json'
NQN_WELLS_JSON = 'data/argentina_wells.json'
CATALOG_JSON = 'data/argentina_se_catalog.json'
AREA_FROM = '201501'       # konsesjoner per måned fra og med
CURVE_MONTHS = 48          # lengden på typekurvene
TOP_WELLS = 200

# Windows-terminalen bruker ofte et tegnsett uten alle tegnene i utskriften
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(errors='replace')
    except (AttributeError, ValueError):
        pass

S = requests.Session()
S.headers['User-Agent'] = UA
CACHE = None
OFFLINE = False
REFRESH = False


def log(*a):
    print(*a, flush=True)


class SchemaError(Exception):
    pass


# ── PORTALEN (CKAN) ──────────────────────────────────────────────────────────
MIRROR = 'https://datos.gob.ar'   # landets felles portal speiler SEs katalog (ikke filene)


def ckan(base, action, tries=2, timeout=30, **params):
    last = None
    for i in range(tries):
        try:
            r = S.get(f'{base}/api/3/action/{action}', params=params, timeout=timeout)
            r.raise_for_status()
            return r.json()['result']
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2 * (i + 1))
    raise ConnectionError(last)


def catalog():
    """SEs katalog. Svarer ikke SEs portal, brukes speilet på datos.gob.ar,
    så vi ser om det bare er nedlastingsserveren som er stengt."""
    for base in PORTALS:
        try:
            out, start = [], 0
            while True:
                res = ckan(base, 'package_search', rows=500, start=start)
                out += res['results']
                start += 500
                if start >= res['count']:
                    break
            log(f'Portalen ({base}): {len(out)} datasett')
            return out
        except ConnectionError as e:
            log(f'  {base} svarer ikke ({str(e)[:120]})')
    try:
        res = ckan(MIRROR, 'package_search', tries=3, timeout=90, q='name:energia-*', rows=1000)
    except ConnectionError:
        try:
            saved = json.load(open(CATALOG_JSON, encoding='utf-8'))
        except (OSError, ValueError):
            raise SystemExit('Får verken kontakt med SEs portal eller datos.gob.ar. Sjekk internettilkoblingen.')
        log(f'Verken SEs portal eller datos.gob.ar svarer; bruker katalogen i {CATALOG_JSON} (hentet {saved.get("fetched")}).')
        return [{**p, 'metadata_modified': p.get('modified'),
                 'resources': [{**r, 'last_modified': r.get('modified')} for r in p.get('resources', [])]}
                for p in saved['datasets']]
    log(f'Katalogen hentet fra speilet {MIRROR}: {len(res["results"])} datasett.')
    log('Filene ligger likevel på datos.energia.gob.ar; nedlastingen nedenfor viser om den serveren slipper deg inn.')
    return res['results']


def reachable(url):
    try:
        r = S.get(url, timeout=25, stream=True, headers={'Range': 'bytes=0-1023'})
        ok = r.status_code < 400
        r.close()
        return ok
    except Exception:  # noqa: BLE001
        return False


WAYBACK = 'https://web.archive.org'
USE_WAYBACK = False   # settes når SEs nedlastingsserver ikke svarer
MIN_ARCHIVED = 20000  # kortere arkivposter er tomme filer eller feilsider


def wayback(url):
    """Arkivkopiene (status 200, ikke «revisit») av en SE-fil i Internet
    Archives Wayback Machine, nyeste først: [(tidsstempel, lengde, original)]."""
    key = url.split('://', 1)[-1]
    for attempt in range(5):
        try:
            r = S.get(f'{WAYBACK}/cdx/search/cdx', timeout=90,
                      params=[('url', key), ('filter', 'statuscode:200'), ('filter', '!mimetype:warc/revisit'),
                              ('fl', 'timestamp,length,original'), ('output', 'json'), ('limit', '-25')])
            if r.status_code == 429 or r.status_code >= 500:
                raise ConnectionError(f'HTTP {r.status_code}')
            r.raise_for_status()
            rows = r.json()[1:] if r.text.strip() else []
            return sorted(((t, int(n) if str(n).isdigit() else 0, o) for t, n, o in rows), reverse=True)
        except Exception as e:  # noqa: BLE001
            if attempt == 4:
                log(f'    Wayback Machine svarer ikke ({e})')
                return []
            time.sleep(20 * (attempt + 1))


def wayback_prefix(prefix):
    """Alle arkivkopiene (status 200) under en adresse, f.eks. hele SE-datasettet:
    [(tidsstempel, lengde, original)]. Finner også filer som ikke lenger står i katalogen."""
    key = prefix.split('://', 1)[-1]
    for attempt in range(5):
        try:
            r = S.get(f'{WAYBACK}/cdx/search/cdx', timeout=180,
                      params=[('url', key), ('matchType', 'prefix'), ('filter', 'statuscode:200'),
                              ('filter', '!mimetype:warc/revisit'), ('fl', 'timestamp,length,original'),
                              ('output', 'json'), ('limit', '20000')])
            if r.status_code == 429 or r.status_code >= 500:
                raise ConnectionError(f'HTTP {r.status_code}')
            r.raise_for_status()
            rows = r.json()[1:] if r.text.strip() else []
            return [(t, int(n) if str(n).isdigit() else 0, o) for t, n, o in rows]
        except Exception as e:  # noqa: BLE001
            if attempt == 4:
                log(f'    Wayback Machine svarer ikke på søket ({e})')
                return []
            time.sleep(20 * (attempt + 1))


CAP4_SKIP = ('no-convencional', 'no convencional', 'serie', 'agrupad', 'padron', 'padrn', 'listado', 'antig', 'shapefile')


def archived_cap4(cap4):
    """Capítulo IV-filer i arkivet under datasettene i katalogen, per år:
    {år: [(tidsstempel, lengde, original, ddjj)]}."""
    prefixes = {r['url'].split('/resource/')[0] + '/resource/' for _, (p, r) in cap4.items() if '/resource/' in r['url']}
    out = collections.defaultdict(list)
    for pre in sorted(prefixes):
        caps = wayback_prefix(pre)
        log(f'  Wayback Machine: {len(caps)} arkivkopier under {pre.split("://")[-1][:60]}…')
        for t, n, o in caps:
            name = fold(o.rsplit('/', 1)[-1])
            if not name.endswith('.csv') or 'pozo' not in name or 'produc' not in name or any(k in name for k in CAP4_SKIP):
                continue
            m = re.search(r'(19|20)\d\d', name)
            if m:
                out[int(m.group(0))].append((t, n, 'http://' + o.split('://', 1)[-1], 'ddjj' in name or 'abiertas' in name))
    return out


def months_in(path, year):
    """Månedene i en årsfil som hører til året (for å se om fila er komplett)."""
    try:
        cols, rd = open_csv(path)
        c = resolve(cols, {k: CAP4[k] for k in ('year', 'month')}, 'månedssjekk')
    except (SchemaError, StopIteration, OSError, zipfile.BadZipFile) as e:
        log(f'    kopien er ikke en brukbar årsfil ({str(e).splitlines()[0][:100]}); hoppes over')
        return set()
    ms = set()
    for row in rd:
        try:
            if int(float(row[c['year']])) == year:
                ms.add(int(float(row[c['month']])))
        except (ValueError, IndexError):
            continue
    return ms


def compact_catalog(pkgs):
    return [{'name': p.get('name'), 'title': p.get('title'), 'modified': (p.get('metadata_modified') or '')[:10],
             'license': p.get('license_id'), 'org': (p.get('organization') or {}).get('title'),
             'resources': [{'name': r.get('name'), 'format': (r.get('format') or '').upper(), 'url': r.get('url'),
                            'size': r.get('size'), 'modified': (r.get('last_modified') or r.get('created') or '')[:10]}
                           for r in p.get('resources', [])]}
            for p in sorted(pkgs, key=lambda p: p.get('name') or '')]


def fold(s):
    return unicodedata.normalize('NFD', str(s or '')).encode('ascii', 'ignore').decode().lower()


def is_csv(r):
    f = (r.get('format') or '').lower()
    u = (r.get('url') or '').lower()
    return f in ('csv', 'zip', 'csv.zip') or u.endswith('.csv') or u.endswith('.zip')


def pick_cap4(pkgs, first_year):
    """Årsfilene med produksjon per brønn (Capítulo IV): ett CSV per år."""
    cands = {}
    for p in pkgs:
        t = fold(p.get('title')) + ' ' + fold(p.get('name'))
        if not ('pozo' in t and 'produc' in t):
            continue
        if any(k in t for k in ('no convencional', 'no-convencional', 'tabla', 'dinamic', 'sesco', 'fractura')):
            continue   # særdatasett; årsfilene dekker alle brønner
        for r in p.get('resources', []):
            if not is_csv(r):
                continue
            # Datasettet har også varianter med åpne erklæringer («DDJJ abiertas y
            # cerradas»), ukonvensjonelle brønner, ferdige serier, brønnlister o.l.:
            # bare de vanlige årsfilene brukes
            rn = fold(r.get('name')) + ' ' + fold(r.get('url'))
            if any(k in rn for k in ('ddjj', 'abiertas', 'no convencional', 'no-convencional', 'serie', 'agrupad', 'padron', 'padrn',
                                     'listado', 'antig', 'shapefile')):
                continue
            m = re.search(r'(19|20)\d\d', fold(r.get('name')) + ' ' + fold(r.get('url')))
            if not m:
                continue
            y = int(m.group(0))
            if y < first_year:
                continue
            cands.setdefault(y, []).append((p, r))
    out = {}
    for y, lst in sorted(cands.items()):
        lst.sort(key=lambda pr: pr[1].get('last_modified') or '', reverse=True)
        p, r = lst[0]
        out[y] = (p, {**r, '_alt': [x[1] for x in lst[1:]]})
    return out


def pick_frac(pkgs):
    best = None
    for p in pkgs:
        t = fold(p.get('title')) + ' ' + fold(p.get('name'))
        if 'fractura' not in t:
            continue
        for r in p.get('resources', []):
            if is_csv(r) and (best is None or (r.get('last_modified') or '') > (best[1].get('last_modified') or '')):
                best = (p, r)
    return best


# ── NEDLASTING MED MELLOMLAGER ───────────────────────────────────────────────
def index_path():
    return os.path.join(CACHE, 'index.json')


def load_index():
    try:
        return json.load(open(index_path()))
    except (OSError, ValueError):
        return {}


def download(res, label, always_check=True):
    """Laster ned en ressurs til mellomlageret og gir stien. Hopper over når
    portalens dato og størrelse er uendret siden forrige gang."""
    url = res['url']
    idx = load_index()
    name = re.sub(r'[^A-Za-z0-9._-]+', '_', url.split('/')[-1])[-120:] or 'file'
    if any(v.get('file') == name for u, v in idx.items() if u != url) and '/resource/' in url:
        name = url.split('/resource/')[1].split('/')[0][:8] + '_' + name
    path = os.path.join(CACHE, name)
    stamp = f"{res.get('last_modified') or res.get('created') or ''}|{res.get('size') or ''}"
    src = url
    if USE_WAYBACK and not OFFLINE and os.path.exists(path) and idx.get(url) and not always_check and not REFRESH:
        log(f'  {label}: bruker mellomlageret')
        return path
    if USE_WAYBACK and not OFFLINE:
        snap = res.get('_wayback')
        if not snap:
            caps = [c for c in wayback(url) if c[1] >= MIN_ARCHIVED]
            if not caps:
                return None
            snap = res['_wayback'] = (caps[0][0], f'{WAYBACK}/web/{caps[0][0]}id_/{caps[0][2]}')
        stamp, src = f'wayback:{snap[0]}', snap[1]
    have = os.path.exists(path) and idx.get(url, {}).get('stamp')
    if OFFLINE:
        if not os.path.exists(path):
            raise SystemExit(f'--offline: {label} finnes ikke i mellomlageret ({path}).')
        return path
    if have and not REFRESH and (have == stamp and stamp != '|' or not always_check):
        log(f'  {label}: uendret, bruker mellomlageret')
        return path
    log(f'  {label}: laster ned {src}')
    t0, n, last = time.time(), 0, 0
    for attempt in range(4):
        try:
            with S.get(src, stream=True, timeout=180) as r:
                r.raise_for_status()
                with open(path + '.part', 'wb') as fh:
                    for chunk in r.iter_content(1 << 20):
                        fh.write(chunk)
                        n += len(chunk)
                        if n - last > 20 << 20:
                            log(f'    {n / 1e6:.0f} MB …')
                            last = n
            break
        except Exception as e:  # noqa: BLE001
            n = last = 0
            code = getattr(getattr(e, 'response', None), 'status_code', None)
            if USE_WAYBACK and code in (403, 404, 410):
                log(f'    Wayback Machine: {code}, prøver neste kopi')
                return None
            if attempt == 3:
                if USE_WAYBACK:
                    log(f'    Nedlastingen fra Wayback Machine feilet: {e}')
                    return None
                raise SystemExit(f'Nedlastingen av {label} feilet: {e}')
            log(f'    feil ({e}), prøver igjen')
            time.sleep((30 if USE_WAYBACK else 5) * (attempt + 1))
    os.replace(path + '.part', path)
    idx = load_index()
    idx[url] = {'stamp': stamp, 'file': name, 'bytes': n, 'at': time.strftime('%Y-%m-%d')}
    json.dump(idx, open(index_path(), 'w'), indent=1)
    log(f'    {n / 1e6:.1f} MB på {time.time() - t0:.0f} s')
    return path


# ── CSV ──────────────────────────────────────────────────────────────────────
def key_of(h):
    return re.sub(r'[^a-z0-9]+', '_', fold(h)).strip('_')


def open_csv(path):
    """Gir (kolonner, rader) for en CSV, også inni en zip. Tegnsett og
    skilletegn gjettes fra starten av filen; så åpnes den på nytt."""
    with open(path, 'rb') as fh:
        is_zip = fh.read(2) == b'PK'

    def raw():
        if not is_zip:
            return open(path, 'rb')
        z = zipfile.ZipFile(path)
        member = next((n for n in z.namelist() if n.lower().endswith('.csv')), z.namelist()[0])
        return z.open(member)
    with raw() as fh:
        sample = fh.read(1 << 20)
    try:
        sample.decode('utf-8')
        enc = 'utf-8-sig'
    except UnicodeDecodeError as e:
        enc = 'utf-8-sig' if e.start > len(sample) - 4 else 'latin-1'   # brudd midt i et tegn helt i slutten er greit
    first = sample.split(b'\n', 1)[0].decode('latin-1')
    delim = ';' if first.count(';') > first.count(',') else ','
    text = io.TextIOWrapper(raw(), encoding=enc, errors='replace', newline='')
    rd = csv.reader(text, delimiter=delim)
    cols = [key_of(c) for c in next(rd)]
    return cols, rd


def resolve(cols, spec, label):
    """spec: {nøkkel: (påkrevd, [alternative kolonnenavn])} → {nøkkel: indeks}."""
    out, missing = {}, []
    for k, (req, names) in spec.items():
        i = next((cols.index(n) for n in names if n in cols), None)
        if i is None and req:
            missing.append(f'{k} ({" / ".join(names)})')
        out[k] = i
    if missing:
        raise SchemaError(f'{label}: finner ikke kolonnene {", ".join(missing)}.\nKolonnene i filen er:\n  ' + ', '.join(cols))
    return out


def num(v):
    if v is None:
        return 0.0
    v = v.strip()
    if not v:
        return 0.0
    if ',' in v and '.' not in v:
        v = v.replace(',', '.')
    elif ',' in v and '.' in v:
        v = v.replace('.', '').replace(',', '.') if v.rfind(',') > v.rfind('.') else v.replace(',', '')
    try:
        x = float(v)
    except ValueError:
        return 0.0
    return x if x == x else 0.0


def date8(v):
    v = (v or '').strip()
    m = re.match(r'(\d{4})-(\d{2})-(\d{2})', v)
    if m:
        return ''.join(m.groups())
    m = re.match(r'(\d{1,2})/(\d{1,2})/(\d{4})', v)
    if m:
        return f'{m.group(3)}{int(m.group(2)):02d}{int(m.group(1)):02d}'
    return ''


# ── CAPÍTULO IV: PRODUKSJON PER BRØNN ────────────────────────────────────────
CAP4 = {
    'year': (True, ['anio', 'ano', 'year']),
    'month': (True, ['mes', 'month']),
    'well': (True, ['idpozo', 'id_pozo']),
    'sigla': (False, ['sigla', 'sigla_pozo']),
    'company': (True, ['empresa', 'empresa_informante', 'operadora']),
    'area': (True, ['areapermisoconcesion', 'area_permiso_concesion', 'area_permiso_de_concesion', 'areapermiso']),
    'field': (False, ['areayacimiento', 'area_yacimiento', 'yacimiento']),
    'basin': (True, ['cuenca']),
    'province': (True, ['provincia']),
    'oil': (True, ['prod_pet', 'produccion_petroleo', 'prod_petroleo']),
    'gas': (True, ['prod_gas', 'produccion_gas']),
    'water': (False, ['prod_agua', 'produccion_agua']),
    'res': (False, ['tipo_de_recurso', 'tipo_recurso', 'tiporecurso']),
    'sub': (False, ['sub_tipo_recurso', 'subtipo_recurso', 'subtiporecurso', 'sub_tipo_de_recurso']),
    'form': (False, ['formacion', 'formprod', 'formacion_productiva']),
    'wtype': (False, ['tipopozo', 'tipo_pozo']),
    'lift': (False, ['tipoextraccion', 'tipo_extraccion']),
    'state': (False, ['tipoestado', 'tipo_estado']),
    'x': (False, ['coordenadax', 'coordenada_x', 'longitud']),
    'y': (False, ['coordenaday', 'coordenada_y', 'latitud']),
    'tef': (False, ['tef']),
}
VM_RX = re.compile(r'vaca\s*muerta|^vmut$|^vm$', re.I)

# Navn gjentas millioner av ganger: normaliseringen mellomlagres
title_es = functools.lru_cache(maxsize=None)(FA.title_es)
group_of = functools.lru_cache(maxsize=None)(FA.group_of)
clean = functools.lru_cache(maxsize=None)(FA.clean)
normc = functools.lru_cache(maxsize=None)(FA.norm)


@functools.lru_cache(maxsize=None)
def res_class(res, sub):
    r, s = fold(res), fold(sub)
    if 'shale' in s or 'shale' in r:
        return 'SH'
    if 'tight' in s or 'tight' in r:
        return 'TI'
    if 'no conv' in r:
        return 'NC'
    return 'CO' if r else ''


class Agg:
    def __init__(self, first_ym, last_ym):
        self.y0 = first_ym
        self.months = FA.ym_range(first_ym, last_ym)
        self.mi = {m: i for i, m in enumerate(self.months)}
        n = len(self.months)
        self.n = n
        mk = lambda: [array.array('d', [0.0]) * n, array.array('d', [0.0]) * n]  # noqa: E731
        self.nat = mk() + [array.array('d', [0.0]) * n]
        self.reporting = [0] * n
        self.other_year = 0
        self.by = {k: collections.defaultdict(mk) for k in ('basin', 'province', 'resource', 'company', 'area')}
        self.area_meta = {}
        self.field_year = collections.defaultdict(lambda: collections.defaultdict(lambda: [0.0, 0.0]))
        self.wells = {}
        self.dupes = 0
        self.rows = 0
        self.seen_months = set()

    def well(self, wid):
        w = self.wells.get(wid)
        if w is None:
            w = self.wells[wid] = {'oil': array.array('f', [0.0]) * self.n, 'gas': array.array('f', [0.0]) * self.n, 'meta': None, 'months': 0}
        return w


def read_cap4(path, label, agg, year=None):
    """Leser én årsfil. Med year tas bare rader for det året med: noen filer
    (særlig DDJJ-variantene) har også sene erklæringer for året før, som
    ellers ville blitt telt to ganger."""
    cols, rd = open_csv(path)
    c = resolve(cols, CAP4, label)
    g = lambda row, k: row[c[k]] if c[k] is not None and c[k] < len(row) else ''  # noqa: E731
    seen = set()
    n = other = 0
    for row in rd:
        if not row or len(row) < 5:
            continue
        try:
            ymk = f'{int(float(g(row, "year"))):04d}{int(float(g(row, "month"))):02d}'
        except ValueError:
            continue
        if year and ymk[:4] != str(year):
            other += 1
            continue
        i = agg.mi.get(ymk)
        if i is None:
            continue
        wid = g(row, 'well').strip()
        if (wid, ymk) in seen:
            agg.dupes += 1
            continue
        seen.add((wid, ymk))
        n += 1
        add_row(agg, i, ymk, wid, num(g(row, 'oil')), num(g(row, 'gas')), num(g(row, 'water')), lambda k: g(row, k))
    agg.rows += n
    agg.other_year += other
    log(f'    {n:,} rader' + (f' ({other:,} rader for andre år hoppet over)' if other else ''))
    return n


def add_row(agg, i, ymk, wid, oil_m3, gas_e3m3, water_m3, g):
    """Én brønn og måned inn i sammendragene. g(nøkkel) gir rå tekst for CAP4-nøklene."""
    oil = oil_m3 / 1000.0     # m³ → tusen m³
    gas = gas_e3m3 / 1000.0   # tusen m³ → millioner m³
    wat = water_m3 / 1000.0
    agg.seen_months.add(ymk)
    agg.nat[0][i] += oil
    agg.nat[1][i] += gas
    agg.nat[2][i] += wat
    if oil > 0 or gas > 0:
        agg.reporting[i] += 1
    rc = res_class(g('res'), g('sub'))
    prov = title_es(g('province')) or 'Not stated'
    area = title_es(g('area')) or 'Not stated'
    comp = clean(g('company'))
    grp = group_of(comp) or 'Not stated'
    akey = f'{normc(prov)}|{normc(area)}'
    for k, v in (('basin', title_es(g('basin')) or 'Not stated'), ('province', prov), ('resource', rc or 'NA'),
                 ('company', grp), ('area', akey)):
        a = agg.by[k][v]
        a[0][i] += oil
        a[1][i] += gas
    am = agg.area_meta.get(akey)
    if am is None or ymk >= am['ym']:
        agg.area_meta[akey] = {'ym': ymk, 'name': area, 'province': prov, 'basin': title_es(g('basin')), 'op': grp}
    fy = agg.field_year[(prov, title_es(g('field')) or area)][ymk[:4]]
    fy[0] += oil
    fy[1] += gas
    if oil > 0 or gas > 0:
        w = agg.well(wid)
        w['oil'][i] += oil * 1000   # brønner i m³ og tusen m³
        w['gas'][i] += gas * 1000
        w['months'] += 1
        if w['meta'] is None or ymk >= w['meta']['ym']:
            old = w['meta'] or {}
            form = clean(g('form'))
            w['meta'] = {'ym': ymk, 'sigla': clean(g('sigla')), 'company': grp, 'area': area, 'akey': akey,
                         'field': title_es(g('field')), 'province': prov, 'basin': title_es(g('basin')),
                         'form': form, 'res': rc, 'vm': bool(VM_RX.search(form)), 'wtype': clean(g('wtype')) or old.get('wtype', ''),
                         'lift': clean(g('lift')) or old.get('lift', ''), 'state': clean(g('state')) or old.get('state', ''),
                         'x': num(g('x')) or None, 'y': num(g('y')) or None}


# ── ADJUNTO IV: FRAKKING ─────────────────────────────────────────────────────
FRAC = {
    'well': (True, ['idpozo', 'id_pozo']),
    'sigla': (False, ['sigla', 'sigla_pozo']),
    'company': (False, ['empresa_informante', 'empresa', 'operadora']),
    'area': (False, ['area_permiso_concesion', 'areapermisoconcesion', 'area_permiso_de_concesion']),
    'field': (False, ['yacimiento', 'areayacimiento']),
    'basin': (False, ['cuenca']),
    'form': (False, ['formacion_productiva', 'formacion', 'formprod']),
    'res': (False, ['tipo_reservorio', 'tipo_de_reservorio', 'tipo_recurso']),
    'sub': (False, ['subtipo_reservorio', 'sub_tipo_reservorio', 'subtipo_recurso']),
    'lateral': (False, ['longitud_rama_horizontal_m', 'longitud_rama_horizontal', 'long_rama_horizontal_m', 'longitud_rama_m']),
    'stages': (False, ['cantidad_fracturas', 'cant_fracturas', 'numero_fracturas', 'cantidad_etapas']),
    'sand_nat': (False, ['arena_bombeada_nacional_tn', 'arena_nacional_tn', 'arena_bombeada_nacional']),
    'sand_imp': (False, ['arena_bombeada_importada_tn', 'arena_importada_tn', 'arena_bombeada_importada']),
    'sand': (False, ['arena_bombeada_tn', 'arena_total_tn', 'arena_tn']),
    'water': (False, ['agua_inyectada_m3', 'agua_m3', 'agua_inyectada']),
    'co2': (False, ['co2_inyectado_m3', 'co2_m3']),
    'psi': (False, ['presion_maxima_psi', 'presion_max_psi']),
    'hp': (False, ['potencia_equipos_fractura_hp', 'potencia_hp']),
    'start': (False, ['fecha_inicio_fractura', 'fecha_inicio']),
    'end': (False, ['fecha_fin_fractura', 'fecha_fin']),
    'y_if': (False, ['anio_if', 'ano_if', 'anio_inicio']),
    'm_if': (False, ['mes_if', 'mes_inicio']),
}
FRAC_COLS = ['well', 'sigla', 'company', 'area', 'field', 'basin', 'form', 'res', 'vm', 'start', 'lateral', 'stages', 'sand', 'water', 'co2', 'psi', 'hp']


def read_frac(path):
    cols, rd = open_csv(path)
    c = resolve(cols, FRAC, 'Adjunto IV')
    if c['start'] is None and c['y_if'] is None:
        raise SchemaError('Adjunto IV: finner verken startdato eller startår for frakkingen.\nKolonnene: ' + ', '.join(cols))
    g = lambda row, k: row[c[k]] if c[k] is not None and c[k] < len(row) else ''  # noqa: E731
    out = []
    for row in rd:
        if not row or len(row) < 4:
            continue
        start = date8(g(row, 'start'))
        if not start and g(row, 'y_if'):
            try:
                start = f'{int(float(g(row, "y_if"))):04d}{int(float(g(row, "m_if") or 1)):02d}01'
            except ValueError:
                start = ''
        sand = num(g(row, 'sand')) or (num(g(row, 'sand_nat')) + num(g(row, 'sand_imp')))
        form = FA.clean(g(row, 'form'))
        out.append([g(row, 'well').strip(), FA.clean(g(row, 'sigla')), FA.group_of(g(row, 'company')) or '', FA.title_es(g(row, 'area')),
                    FA.title_es(g(row, 'field')), FA.title_es(g(row, 'basin')), form,
                    res_class(g(row, 'res'), g(row, 'sub')) or FA.clean(g(row, 'res')), 1 if VM_RX.search(form) else 0, start,
                    FA.rnd(num(g(row, 'lateral')), 0), FA.rnd(num(g(row, 'stages')), 0), FA.rnd(sand, 1), FA.rnd(num(g(row, 'water')), 0),
                    FA.rnd(num(g(row, 'co2')), 0), FA.rnd(num(g(row, 'psi')), 0), FA.rnd(num(g(row, 'hp')), 0)])
    log(f'    {len(out):,} frakkinger')
    return out


def frac_summary(rows):
    F = {k: i for i, k in enumerate(FRAC_COLS)}
    med = lambda a: FA.rnd(statistics.median(a), 0) if a else None  # noqa: E731

    def year_stats(sel):
        by = collections.defaultdict(list)
        for r in sel:
            if r[F['start']][:4] >= '2010':
                by[r[F['start']][:4]].append(r)
        out = []
        for y in sorted(by):
            rs = by[y]
            hz = [r for r in rs if (r[F['lateral']] or 0) >= 300]
            both = [r for r in hz if r[F['sand']] and r[F['lateral']]]
            out.append([y, len(rs), len({r[F['well']] for r in rs}), len(hz), med([r[F['lateral']] for r in hz]),
                        med([r[F['stages']] for r in hz if r[F['stages']]]), med([r[F['sand']] for r in hz if r[F['sand']]]),
                        med([r[F['water']] for r in hz if r[F['water']]]),
                        FA.rnd(sum(r[F['sand']] for r in both) / sum(r[F['lateral']] for r in both), 2) if both else None,
                        FA.rnd(sum(r[F['stages']] or 0 for r in hz) / sum(r[F['lateral']] for r in hz) * 1000, 1) if hz else None])
        return out
    ops = collections.defaultdict(collections.Counter)
    for r in rows:
        if r[F['vm']] and r[F['start']][:4] >= '2012':
            ops[r[F['company']] or 'Not stated'][r[F['start']][:4]] += 1
    top = sorted(ops, key=lambda k: -sum(ops[k].values()))
    return {'yearCols': ['year', 'jobs', 'wells', 'hz', 'lateral', 'stages', 'sandPerWell', 'waterPerWell', 'sandPerM', 'stagesPerKm'],
            'all': year_stats(rows), 'vm': year_stats([r for r in rows if r[F['vm']]]),
            'ops': {k: dict(sorted(ops[k].items())) for k in top[:12]},
            'cols': FRAC_COLS, 'rows': sorted([r for r in rows if r[F['vm']] or r[F['start']][:4] >= str(time.localtime().tm_year - 3)],
                                              key=lambda r: r[F['start']], reverse=True)[:6000]}


# ── SAMMENDRAG ───────────────────────────────────────────────────────────────
def ser(a, months, last):
    d = {m: a[i] for i, m in enumerate(months) if m <= last}
    return FA.to_series(d, 3)


def type_curves(agg, last, lateral_of, hz_names):
    """Snitt-rater for Vaca Muerta skifer etter måneder i produksjon, per årskull.
    Bare brønner som startet etter vinduets første måned (ellers kuttet start)."""
    out = {}
    for fluid, key, gas_well in (('oil', 'oil', False), ('gas', 'gas', True)):
        cohorts = collections.defaultdict(list)
        for wid, w in agg.wells.items():
            m = w['meta']
            if not m or not m['vm'] or m['res'] not in ('SH', 'NC'):
                continue
            sig = (m['sigla'] or '').upper()
            if not ('(H)' in sig.replace(' ', '') or norm_sigla(sig) in hz_names):
                continue
            o, gsum = sum(w['oil']), sum(w['gas'])
            is_gas = gsum > 0 and (o == 0 or gsum * 1000 / o > 3000)   # GOR over 3000 m³/m³ = gassbrønn
            if is_gas != gas_well:
                continue
            arr = w[key]
            i0 = next((i for i, v in enumerate(arr) if v > 0), None)
            if i0 is None or i0 == 0:
                continue
            first = agg.months[i0]
            cohorts[first[:4]].append((wid, i0))
        curves = {}
        for y, ws in sorted(cohorts.items()):
            if y < '2013' or len(ws) < 5:
                continue
            rates, ns = [], []
            for k in range(CURVE_MONTHS):
                vals = []
                for wid, i0 in ws:
                    i = i0 + k
                    if i >= agg.n or agg.months[i] > last:
                        continue
                    vals.append(agg.wells[wid][key][i] / FA.days_in(agg.months[i]))
                if len(vals) < 5:
                    break
                rates.append(FA.rnd(sum(vals) / len(vals), 2))
                ns.append(len(vals))
            c12 = []
            per_km = []
            for wid, i0 in ws:
                if i0 + 11 < agg.n and agg.months[i0 + 11] <= last:
                    cum = sum(agg.wells[wid][key][i0:i0 + 12])
                    c12.append(cum)
                    lat = lateral_of.get(wid)
                    if lat and lat >= 500:
                        per_km.append(cum / lat * 1000)
            curves[y] = {'wells': len(ws), 'rate': rates, 'n': ns,
                         'cum12': FA.rnd(statistics.mean(c12), 0) if len(c12) >= 5 else None, 'cum12n': len(c12),
                         'cum12PerKm': FA.rnd(statistics.mean(per_km), 0) if len(per_km) >= 5 else None, 'perKmN': len(per_km)}
        out[fluid] = curves
    return out


def norm_sigla(s):
    return re.sub(r'\s+|\((H|D|V)\)$', '', str(s or '').upper())


WELL_COLS = ['id', 'sigla', 'company', 'area', 'field', 'province', 'basin', 'form', 'res', 'vm', 'wtype', 'lift', 'state', 'first', 'last',
             'cumOil', 'cumGas', 'l12Oil', 'l12Gas', 'peakOil', 'peakGas', 'y0', 'oilY', 'gasY', 'lon', 'lat']


def well_rows(agg, last, keep):
    li = agg.mi[last]
    rows = []
    for wid, w in agg.wells.items():
        m = w['meta']
        if not m or not keep(m):
            continue
        idx = [i for i in range(li + 1) if w['oil'][i] > 0 or w['gas'][i] > 0]
        if not idx:
            continue
        years = sorted({agg.months[i][:4] for i in idx})
        y0 = years[0]
        oy = collections.defaultdict(float)
        gy = collections.defaultdict(float)
        for i in idx:
            oy[agg.months[i][:4]] += w['oil'][i]
            gy[agg.months[i][:4]] += w['gas'][i]
        yr = [str(y) for y in range(int(y0), int(years[-1]) + 1)]
        lon, lat = m['x'], m['y']
        if lon is not None and lat is not None and not (-76 < lon < -52 and -56 < lat < -20):
            lon = lat = None     # bare gradkoordinater; projiserte verdier droppes
        rows.append([wid, m['sigla'], m['company'], m['area'], m['field'], m['province'], m['basin'], m['form'], m['res'], 1 if m['vm'] else 0,
                     m['wtype'], m['lift'], m['state'], agg.months[idx[0]], agg.months[idx[-1]],
                     FA.rnd(sum(w['oil'][:li + 1]), 0), FA.rnd(sum(w['gas'][:li + 1]), 0),
                     FA.rnd(sum(w['oil'][max(0, li - 11):li + 1]), 0), FA.rnd(sum(w['gas'][max(0, li - 11):li + 1]), 0),
                     FA.rnd(max(w['oil'][i] / FA.days_in(agg.months[i]) for i in idx), 1),
                     FA.rnd(max(w['gas'][i] / FA.days_in(agg.months[i]) for i in idx), 1),
                     y0, [FA.rnd(oy[y], 0) for y in yr], [FA.rnd(gy[y], 0) for y in yr],
                     FA.rnd(lon, 5), FA.rnd(lat, 5)])
    return rows


def annual(series_dict):
    by = collections.defaultdict(lambda: [0.0, 0])
    for m, v in series_dict.items():
        if v is not None:
            by[m[:4]][0] += v
            by[m[:4]][1] += 1
    return {y: s for y, (s, n) in by.items() if n == 12}


def ser_dict(s):
    if not s:
        return {}
    return {FA.ym_add(s['start'], i): v for i, v in enumerate(s['v'])}


def compare(cid, title, a_name, b_name, a, b, hard, soft, checks, note, recent=3):
    ya, yb = annual(a), annual(b)
    years = sorted(set(ya) & set(yb))
    if not years:
        checks.append(FA.chk(cid, title, a_name, b_name, '', None, None, None, 'missing', 'No overlapping full years.'))
        return
    rows = [[y, FA.rnd(ya[y], 1), FA.rnd(yb[y], 1)] for y in years]
    diffs = {y: ya[y] / yb[y] - 1 for y in years if yb[y]}
    last = years[-recent:]
    worst = max((abs(diffs[y]) for y in last), default=0)
    status = 'hard' if worst > hard else 'soft' if worst > soft else 'ok'
    y = years[-1]
    c = FA.chk(cid, title, a_name, b_name, f'{years[0]}–{y}', ya[y], yb[y], diffs.get(y), status,
               note + f' Largest difference in the last {len(last)} full years: {worst * 100:.1f} %.')
    c['years'] = rows
    c['unit'] = 'thousand m³ (oil) / million m³ (gas) per year'
    checks.append(c)


# ── PETRODB: SEs BRØNNPRODUKSJON 2024– NÅR SEs ÅRSFILER MANGLER ──────────────
# SEs portal stenger ute skytjenere. Datasettet «PetroDB» på Hugging Face
# (sumpalabs/petrodb, CC BY 4.0) har SEs Capítulo IV per brønn og måned med SEs
# egne kolonnenavn, delt per år, og SEs brønnregister. Det fyller årene der vi
# ikke har en fullstendig årsfil fra SE, og kontrolleres mot SEs egen årsfil for
# et år begge har og mot SEs serie per basseng (speilet). Prosjektet
# Buggy69/argentina-oil-gas bygger på det samme datasettet.
PETRODB = 'https://huggingface.co/datasets/sumpalabs/petrodb/resolve/main/argentina/'
PETRODB_PAGE = 'https://huggingface.co/datasets/sumpalabs/petrodb'
PDB_MAX_AGE = 6 * 86400
PDB_META = {'sigla': 'sigla', 'company': 'empresa', 'area': 'area', 'field': 'yacimiento', 'basin': 'cuenca', 'province': 'provincia',
            'res': 'tipo_recurso', 'sub': 'sub_tipo_recurso', 'form': 'formacion', 'x': 'coordenadax', 'y': 'coordenaday'}


def pdb_get(rel, label):
    """Laster ned en fil fra PetroDB til mellomlageret (gjenbrukes i seks dager)."""
    path = os.path.join(CACHE, 'petrodb_' + re.sub(r'[^A-Za-z0-9_.=-]+', '_', rel))
    if os.path.exists(path) and (OFFLINE or time.time() - os.path.getmtime(path) < PDB_MAX_AGE):
        return path
    if OFFLINE:
        return None
    for k in range(4):
        try:
            r = S.get(PETRODB + rel, timeout=180, stream=True, headers={'User-Agent': UA})
            if r.status_code == 200:
                tmp = path + '.part'
                with open(tmp, 'wb') as fh:
                    for chunk in r.iter_content(1 << 20):
                        fh.write(chunk)
                os.replace(tmp, path)
                log(f'  PetroDB {label}: {os.path.getsize(path) / 1e6:.1f} MB')
                return path
            log(f'  PetroDB {label}: HTTP {r.status_code}')
            if r.status_code not in (429, 500, 502, 503, 504):
                break
        except Exception as e:  # noqa: BLE001
            log(f'  PetroDB {label}: {str(e)[:120]}')
        time.sleep(20 * (k + 1))
    return path if os.path.exists(path) else None


def pdb_years():
    """År som finnes i PetroDB (tom liste hvis pyarrow mangler eller nettstedet ikke svarer)."""
    try:
        import pyarrow  # noqa: F401
    except ImportError:
        log('  PetroDB: pyarrow mangler (python3 -m pip install pyarrow); hopper over.')
        return []
    p = pdb_get('monthly_production/_files.json', 'filliste')
    if not p:
        return []
    try:
        return sorted(int(m.group(1)) for f in json.load(open(p)) if (m := re.match(r'anio=(\d{4})/', f)))
    except (ValueError, OSError):
        return []


def pdb_wells():
    """idpozo → rå tekst for CAP4-nøklene, fra PetroDBs brønnregister og (hvis
    mellomlagret) SEs brønnregister fra speilet for type, løftemetode og status."""
    import pyarrow.parquet as pq
    p = pdb_get('wells.parquet', 'brønnregister')
    if not p:
        return None
    t = pq.read_table(p, columns=['idpozo'] + list(PDB_META.values())).to_pydict()
    meta = {}
    for j, wid in enumerate(t['idpozo']):
        meta[str(wid)] = {k: ('' if t[c][j] is None else str(t[c][j])) for k, c in PDB_META.items()}
    reg = os.path.join(CACHE, 'mirror_capitulo_iv_pozos.csv.gz')
    if os.path.exists(reg):
        import gzip
        with gzip.open(reg, 'rt', encoding='utf-8-sig', errors='replace') as fh:
            for r in csv.DictReader(fh):
                m = meta.get((r.get('idpozo') or '').strip())
                if m is not None:
                    m['wtype'], m['lift'], m['state'] = r.get('tipopozo', ''), r.get('tipoextraccion', ''), r.get('tipoestado', '')
    return meta


def pdb_year(y):
    """Én årsfil fra PetroDB som kolonner (idpozo, ÅÅÅÅMM, olje m³, gass tusen m³, vann m³)."""
    import pyarrow.parquet as pq
    p = pdb_get(f'monthly_production/anio={y}/data.parquet', str(y))
    if not p:
        return None
    t = pq.read_table(p, columns=['idpozo', 'fecha', 'prod_pet', 'prod_gas', 'prod_agua']).to_pydict()
    return ([str(w) for w in t['idpozo']], [f'{d.year:04d}{d.month:02d}' for d in t['fecha']],
            t['prod_pet'], t['prod_gas'], t['prod_agua'])


def read_pdb(cols, meta, agg, y):
    seen = set()
    n = 0
    blank = {}
    for wid, ymk, o, g_, w_ in zip(*cols):
        if ymk[:4] != str(y):
            continue
        i = agg.mi.get(ymk)
        if i is None:
            continue
        if (wid, ymk) in seen:
            agg.dupes += 1
            continue
        seen.add((wid, ymk))
        n += 1
        m = meta.get(wid, blank)
        add_row(agg, i, ymk, wid, o or 0.0, g_ or 0.0, w_ or 0.0, lambda k, m=m: m.get(k, ''))
    agg.rows += n
    log(f'    {n:,} rader (PetroDB)')
    return n


def pdb_totals(cols, y):
    """Sum olje og gass per måned (tusen m³ / millioner m³) og antall brønner med produksjon."""
    o, g, w = collections.Counter(), collections.Counter(), collections.defaultdict(set)
    for wid, ymk, a, b, _ in zip(*cols):
        if ymk[:4] == str(y):
            o[ymk] += (a or 0) / 1000
            g[ymk] += (b or 0) / 1000
            if (a or 0) > 0 or (b or 0) > 0:
                w[ymk].add(wid)
    return o, g, {m: len(v) for m, v in w.items()}


def pdb_gaps(agg, years):
    """Måneder i PetroDB-årene der hele konsesjoner mangler: produksjon måneden
    før og etter, ingenting i måneden. Gir {måned: [(nøkkel, anslag olje, anslag gass)]}.
    Anslagene brukes bare i kontrollene, aldri i dataene."""
    out = {}
    for i in range(1, agg.n - 1):
        m = agg.months[i]
        if int(m[:4]) not in years:
            continue
        for k, (o, g) in agg.by['area'].items():
            if o[i] == 0 and g[i] == 0 and (o[i - 1] > 0 or g[i - 1] > 0) and (o[i + 1] > 0 or g[i + 1] > 0):
                eo, eg = (o[i - 1] + o[i + 1]) / 2, (g[i - 1] + g[i + 1]) / 2
                if eo * 6.29 + eg > 1:        # bare konsesjoner av betydning
                    out.setdefault(m, []).append((k, eo, eg))
    return out


def build(first_year, out_dir):
    pkgs = catalog()
    cat = compact_catalog(pkgs)
    cap4 = pick_cap4(pkgs, first_year)
    frac = pick_frac(pkgs)
    if not cap4:
        raise SystemExit('Fant ikke årsfilene for produksjon per brønn (Capítulo IV) i katalogen.\n'
                         f'Katalogen er skrevet til {out_dir}/argentina_se_catalog.json; send den til meg.')
    log('Capítulo IV: ' + ', '.join(f'{y} ({p["name"]})' for y, (p, r) in cap4.items()))
    log('Adjunto IV: ' + (f'{frac[0]["name"]} / {frac[1].get("name")}' if frac else 'ikke funnet'))
    this_year = time.localtime().tm_year
    global USE_WAYBACK
    if not OFFLINE and not reachable(next(iter(cap4.values()))[1]['url']):
        USE_WAYBACK = True
        log('Nedlastingsserveren datos.energia.gob.ar svarer ikke; henter SEs filer fra arkivkopiene i Wayback Machine (web.archive.org).')
    paths, missing, partial, used_ddjj = {}, [], [], []
    extra = archived_cap4(cap4) if USE_WAYBACK and not OFFLINE else {}
    for y, (p, r) in list(cap4.items()):
        got = None
        alts = [r] + r.get('_alt', [])
        if USE_WAYBACK and not OFFLINE:
            idx = load_index()
            fresh = y >= this_year - 2 or REFRESH
            cached = [a for a in alts if a['url'] in idx and os.path.exists(os.path.join(CACHE, idx[a['url']]['file']))]
            if cached and not fresh:
                got, alt = download(cached[0], f'Capítulo IV {y}', always_check=False), cached[0]
            else:
                # alle arkivkopiene av alle filene for året: katalogens filer og det som
                # ellers finnes i arkivet under datasettet; vanlige filer før DDJJ-variantene,
                # nyeste kopi først. Et år må ha alle tolv månedene (unntatt det siste).
                caps = [(t, n, o, False, a) for a in alts for t, n, o in wayback(a['url'])]
                known = {(c[0], c[2].split('://')[-1]) for c in caps}
                caps += [(t, n, o, dd, {'url': o, 'name': o.rsplit('/', 1)[-1]}) for t, n, o, dd in extra.get(y, [])
                         if (t, o.split('://')[-1]) not in known]
                caps = sorted((c for c in caps if c[1] >= MIN_ARCHIVED), key=lambda c: (c[3], -int(c[0])))
                best = None
                for t, n, o, dd, a in caps[:12]:
                    a = dict(a, _wayback=(t, f'{WAYBACK}/web/{t}id_/{o}'))
                    f = download(a, f'Capítulo IV {y}' + (' (DDJJ)' if dd else ''), always_check=True)
                    if not f or os.path.getsize(f) < 100_000:
                        continue
                    ms = months_in(f, y)
                    log(f'    {len(ms)} måneder av {y} i kopien fra {t[:8]}')
                    if not ms:
                        continue
                    if not best or len(ms) > best[0]:
                        best = (len(ms), f, a, dd)
                    if len(ms) == 12:
                        break
                if best:
                    got, alt = best[1], best[2]
                    if best[0] < 12:
                        partial.append(y)
                    if best[3]:
                        used_ddjj.append(y)
            if got:
                cap4[y] = (p, alt)
        else:
            for alt in alts:
                got = download(alt, f'Capítulo IV {y}', always_check=y >= this_year - 2)
                if got:
                    cap4[y] = (p, alt)
                    break
        if got:
            paths[y] = got
        else:
            log(f'  Capítulo IV {y}: ingen brukbar arkivkopi i Wayback Machine')
            missing.append(y)
            del cap4[y]
    # PetroDB fyller årene uten en fullstendig, ordinær årsfil fra SE
    pdb, pdb_meta = {}, None
    avail = [y for y in pdb_years() if y >= first_year]
    if avail:
        # En arkivkopi tatt før mars året etter mangler ofte sene erklæringer for
        # årets siste måneder; da er PetroDB mer fullstendig
        def settled(y):
            d = wb_date(cap4[y][1]) if y in cap4 else None
            return not d or d >= f'{y + 1}-03-01'
        se_ok = {y for y in paths if y not in partial and y not in used_ddjj and settled(y)}
        want = [y for y in avail if y not in se_ok]
        if want:
            pdb_meta = pdb_wells()
        if pdb_meta:
            for y in want:
                if pdb_get(f'monthly_production/anio={y}/data.parquet', str(y)):
                    pdb[y] = True
            for y in pdb:
                if y in paths:
                    del paths[y]
                    cap4.pop(y, None)
                partial[:] = [x for x in partial if x != y]
                used_ddjj[:] = [x for x in used_ddjj if x != y]
                missing[:] = [x for x in missing if x != y]
            if pdb:
                log(f'  PetroDB fyller {", ".join(map(str, sorted(pdb)))}')
    if not paths and not pdb:
        raise SystemExit('Fant ingen av årsfilene, verken på SEs server eller i Wayback Machine.')
    # Bare sammenhengende år: mangler et år, brukes årene før det
    allp = {**paths, **pdb}
    years = sorted(allp)
    cut = next((y for y in range(years[0], years[-1] + 1) if y not in allp), None)
    first_partial = min((y for y in partial if y < years[-1]), default=None)
    if first_partial and (not cut or first_partial + 1 < cut):
        cut = first_partial + 1   # et ufullstendig år kan bare være det siste
    dropped_years = [y for y in years if cut and y >= cut and y in allp]
    for y in dropped_years:
        paths.pop(y, None)
        cap4.pop(y, None)
        pdb.pop(y, None)
        allp.pop(y, None)
    if cut and cut <= years[-1]:
        log(f'  Capítulo IV: bruker sammenhengende {min(allp)}–{max(allp)}' + (f' (hopper over {dropped_years})' if dropped_years else ''))
    frac_path = download(frac[1], 'Adjunto IV') if frac else None

    first_ym = f'{min(allp)}01'
    agg = Agg(first_ym, f'{max(allp)}12')
    for y in sorted(allp):
        log(f'  leser {y}')
        if y in paths:
            read_cap4(paths[y], f'Capítulo IV {y}', agg, y)
        else:
            cols = pdb_year(y)    # ett år om gangen (rundt en million rader)
            if not cols:
                raise SystemExit(f'PetroDB {y}: filen kunne ikke leses. Ingenting er skrevet.')
            read_pdb(cols, pdb_meta, agg, y)
            del cols
    if not agg.rows:
        raise SystemExit('Ingen rader lest fra Capítulo IV.')
    last_seen = max(agg.seen_months)
    holes = [m for i, m in enumerate(agg.months) if m < last_seen and not agg.reporting[i]]
    if holes:
        raise SystemExit(f'Månedene {", ".join(holes[:12])}{" …" if len(holes) > 12 else ""} mangler i årsfilene '
                         '(en arkivkopi kan være tatt før året var ferdig). Ingenting er skrevet.')

    # Siste måned er ofte ufullstendig: færre brønner har rapportert
    checks = []
    li = agg.mi[last_seen]
    prev = [agg.reporting[i] for i in range(max(0, li - 6), li) if agg.reporting[i]]
    last = last_seen
    dropped = []
    while prev and agg.reporting[agg.mi[last]] < 0.9 * statistics.median(prev) and len(dropped) < 3:
        dropped.append(last)
        last = FA.ym_add(last, -1)
    checks.append(FA.chk('cap4-lastmonth', 'Capítulo IV: is the latest month complete?', 'Wells reporting in the latest month',
                         'Median of the six months before', last_seen, agg.reporting[li], FA.rnd(statistics.median(prev), 0) if prev else None,
                         None, 'fixed' if dropped else 'ok',
                         (f'Fewer wells reported in {", ".join(dropped)} than usual; those months are left out until the operators have reported.'
                          if dropped else 'The latest month has a normal number of reporting wells.')))
    if used_ddjj:
        checks.append(FA.chk('cap4-ddjj', 'Capítulo IV: files with open declarations', 'SE yearly files', '', ', '.join(map(str, used_ddjj)),
                             len(used_ddjj), None, None, 'soft',
                             'No archived copy of the ordinary yearly file was found for these years, so SE\'s variant that also includes '
                             'declarations still open («DDJJ abiertas y cerradas») is used. Figures may be revised when the declarations close.'))
    if missing or dropped_years:
        checks.append(FA.chk('cap4-archive', 'Capítulo IV: yearly files available', 'SE yearly files (portal or Wayback Machine)', '',
                             f'{min(allp)}–{max(allp)}', len(allp), None, None, 'soft',
                             (f'No usable copy of the {", ".join(map(str, missing))} file{"s" if len(missing) > 1 else ""} could be fetched '
                              f'(SE\'s portal is down and the Wayback Machine has none). ' if missing else '')
                             + f'The well data end in {max(allp)}.'
                             + (f' Later years ({", ".join(map(str, dropped_years))}) are left out so the series has no gap.' if dropped_years else '')))
    if agg.other_year:
        checks.append(FA.chk('cap4-otheryear', 'Capítulo IV: rows for another year in a yearly file', 'Rows skipped', '', '', agg.other_year,
                             None, None, 'fixed', 'Some yearly files also hold late declarations for other years. Each file is only used '
                             'for its own year, so those months are not counted twice.'))
    gaps = pdb_gaps(agg, set(pdb)) if pdb else {}
    gap_o = {m: sum(x[1] for x in v) for m, v in gaps.items()}
    gap_g = {m: sum(x[2] for x in v) for m, v in gaps.items()}
    # PetroDB: samme år fra begge kilder, og mot SEs serie per basseng (speilet)
    if pdb:
        both = sorted(y for y in paths if y in avail and y not in partial and y not in used_ddjj and settled(y))
        if both:
            yo = both[-1]
            cols = pdb_year(yo)
            if cols:
                po, pg, pw = pdb_totals(cols, yo)
                ms = [m for m in agg.months if m[:4] == str(yo)]
                rows = []
                worst = 0.0
                for m in ms:
                    i = agg.mi[m]
                    a_o, a_g = agg.nat[0][i], agg.nat[1][i]
                    d = max(abs(po[m] / a_o - 1) if a_o else 0, abs(pg[m] / a_g - 1) if a_g else 0)
                    worst = max(worst, d)
                    rows.append([m, FA.rnd(a_o, 1), FA.rnd(po[m], 1), agg.reporting[i], pw.get(m, 0)])
                c = FA.chk('pdb-overlap', f'PetroDB vs SE\'s own yearly file ({yo})', 'PetroDB, sum of wells', f'SE Capítulo IV {yo} (Wayback Machine)',
                           str(yo), FA.rnd(sum(po[m] for m in ms), 1), FA.rnd(sum(agg.nat[0][agg.mi[m]] for m in ms), 1), worst,
                           'ok' if worst < 0.005 else 'soft' if worst < 0.02 else 'hard',
                           f'Both should hold SE\'s declarations for {yo}. Largest monthly difference (oil or gas) {worst * 100:.2f} %; '
                           f'wells with production in December: SE {rows[-1][3]:,}, PetroDB {rows[-1][4]:,}.')
                c['rows'] = rows
                checks.append(c)
        try:
            MRJ = json.load(open('data/argentina_se_mirror.json', encoding='utf-8'))
            so, sg = ser_dict(MRJ['total']['oil']), ser_dict(MRJ['total']['gas'])
        except (OSError, ValueError, KeyError):
            so = sg = {}
        ms = [m for m in agg.months if int(m[:4]) in pdb and m in so]
        if ms:
            # Avviket etter at konsesjonene som mangler en måned er lagt til (anslag)
            diffs = {m: max(abs((agg.nat[0][agg.mi[m]] + gap_o.get(m, 0)) / so[m] - 1),
                            abs((agg.nat[1][agg.mi[m]] + gap_g.get(m, 0)) / sg[m] - 1) if sg.get(m) else 0) for m in ms}
            raw = {m: abs(agg.nat[0][agg.mi[m]] / so[m] - 1) for m in ms}
            bad = [m for m, d in diffs.items() if d > 0.03]
            worst_m = max(diffs, key=diffs.get)
            c = FA.chk('pdb-series', 'PetroDB vs SE\'s monthly series by basin', 'PetroDB, sum of wells (+ missing concessions)', 'SE series by basin (mirror)',
                       f'{ms[0]}–{ms[-1]}', None, None, diffs[worst_m],
                       'hard' if bad else 'soft' if diffs[worst_m] > 0.01 else 'ok',
                       f'Once the concessions missing in single months (below) are added back as an estimate, the largest monthly difference is '
                       f'{diffs[worst_m] * 100:.2f} % ({worst_m}); without them {max(raw.values()) * 100:.1f} % ({max(raw, key=raw.get)}). '
                       'The estimate is only used for this check, not in the data.')
            c['rows'] = [[m, FA.rnd(agg.nat[0][agg.mi[m]], 1), FA.rnd(so[m], 1), FA.rnd(gap_o.get(m, 0), 1)] for m in ms]
            checks.append(c)
        if gaps:
            big = {m: v for m, v in gaps.items() if gap_o[m] * 6.29 + gap_g[m] > 0.005 * (agg.nat[0][agg.mi[m]] * 6.29 + agg.nat[1][agg.mi[m]])}
            txt = '; '.join(f'{m}: ' + ', '.join(f'{agg.area_meta[k]["name"]} ({agg.area_meta[k]["op"]})' for k, _, _ in sorted(v, key=lambda x: -x[1])[:5])
                            + f' ≈ {gap_o[m] / (agg.nat[0][agg.mi[m]] + gap_o[m]) * 100:.1f} % of oil' for m, v in sorted(big.items())[-6:])
            if len(big) > 6:
                txt = f'{len(big) - 6} earlier months, and ' + txt
            checks.append(FA.chk('pdb-gaps', 'PetroDB: concessions missing in single months', 'Months where whole concessions are missing',
                                 'More than 0.5 % of production', '', len(gaps), len(big), None, 'soft' if big else 'ok',
                                 ('Some declarations are missing in PetroDB (they reached SE after the copy was made). The months are kept as they are, '
                                  'so these concessions and their owners show a dip: ' + txt + '.') if big else
                                 'Only small concessions are missing in single months.'))
        checks.append(FA.chk('pdb-years', 'Capítulo IV: years taken from PetroDB', 'Years', '', ', '.join(map(str, sorted(pdb))), len(pdb),
                             None, None, 'soft',
                             'SE\'s portal does not answer cloud servers, and the Wayback Machine has no complete copy of these yearly files. '
                             'They are taken from PetroDB (Hugging Face, CC BY 4.0), which republishes SE\'s Capítulo IV per well and month with SE\'s '
                             'own field names; checked against SE\'s own file for a year both have and against SE\'s monthly series by basin. '
                             'Owner, concession and field are the ones in SE\'s well register today, not month by month.'))
    checks.append(FA.chk('cap4-dupes', 'Capítulo IV: duplicate rows', 'Rows with the same well and month', '', '', agg.dupes, None, None,
                         'ok' if agg.dupes == 0 else 'soft', 'Duplicates are counted once (the first row is kept).' if agg.dupes else 'No duplicates.'))

    # Mot landets serie og Neuquéns rapporter
    try:
        D = json.load(open(ARGENTINA_JSON, encoding='utf-8'))
    except (OSError, ValueError):
        D = {}
    # Arkivkopier tatt kort etter et årsskifte mangler sene erklæringer, også
    # midt i serien (desember i en kopi fra januar). Serien kuttes før første
    # måned de siste fire årene der summen av brønnene avviker over 3 % fra
    # landets serie, så ingen ufullstendig måned lagres.
    if D.get('national'):
        no, ng = ser_dict(D['national']['oil']), ser_dict(D['national']['gas'])
        li0 = agg.mi[last]
        bad = None
        for i in range(max(0, li0 - 47), li0 + 1):
            m = agg.months[i]
            if no.get(m) and ng.get(m) and (abs((agg.nat[0][i] + gap_o.get(m, 0)) / no[m] - 1) > 0.03
                                            or abs((agg.nat[1][i] + gap_g.get(m, 0)) / ng[m] - 1) > 0.03):
                bad = m
                break
        if bad:
            cut_to = FA.ym_add(bad, -1)
            i = agg.mi[bad]
            checks.append(FA.chk('cap4-incomplete', 'Capítulo IV: months with incomplete declarations', 'Sum of wells', 'SE national series',
                                 f'{bad}–{last}', FA.rnd(agg.nat[0][i], 1), FA.rnd(no[bad], 1), agg.nat[0][i] / no[bad] - 1, 'fixed',
                                 f'From {bad} the sum of the wells differs by more than 3 % from SE\'s national series '
                                 f'(oil {(agg.nat[0][i] / no[bad] - 1) * 100:+.1f} %, gas {(agg.nat[1][i] / ng[bad] - 1) * 100:+.1f} %): '
                                 f'the archived file was copied before all operators had reported. The well data stop at {cut_to}.'))
            log(f'  {bad}: summen av brønnene avviker fra landets serie; bruker data til {cut_to}')
            last = cut_to
    nat_oil = {m: agg.nat[0][i] for i, m in enumerate(agg.months) if m <= last}
    nat_gas = {m: agg.nat[1][i] for i, m in enumerate(agg.months) if m <= last}
    if D.get('national'):
        compare('cap4-sspm-oil', 'Oil: sum of all wells vs the national series', 'Capítulo IV (sum of wells)', 'SE national series (datos.gob.ar)',
                nat_oil, ser_dict(D['national']['oil']), 0.05, 0.015, checks,
                'Both come from SE; the national series is compiled from the same well declarations, so they should agree closely.')
        compare('cap4-sspm-gas', 'Gas: sum of all wells vs the national series', 'Capítulo IV (sum of wells)', 'SE national series (datos.gob.ar)',
                nat_gas, ser_dict(D['national']['gas']), 0.05, 0.015, checks, '')
    nq = agg.by['province'].get('Neuquén') or agg.by['province'].get('Neuquen')
    if nq and D.get('neuquenProd'):
        compare('cap4-nqn-oil', 'Neuquén oil: SE wells vs the provincial reports', 'Capítulo IV, Neuquén', 'Neuquén monthly reports',
                {m: nq[0][i] for i, m in enumerate(agg.months) if m <= last}, ser_dict(D['neuquenProd']['oil']), 0.10, 0.03, checks,
                'The province counts condensate and natural gasoline with oil; small differences are expected.')
        compare('cap4-nqn-gas', 'Neuquén gas: SE wells vs the provincial reports', 'Capítulo IV, Neuquén', 'Neuquén monthly reports',
                {m: nq[1][i] for i, m in enumerate(agg.months) if m <= last}, ser_dict(D['neuquenProd']['gas']), 0.10, 0.03, checks, '')

    # Neuquéns brønnregister: navn (sigla) og bane
    hz_names, reg_vm = set(), []
    try:
        W = json.load(open(NQN_WELLS_JSON, encoding='utf-8'))
        ci = {k: i for i, k in enumerate(W['cols'])}
        for r in W['wells']:
            if r[ci['cls']] == 'H':
                hz_names.add(norm_sigla(r[ci['name']]))
            if r[ci['vm']] and r[ci['spud']] and '2013' <= r[ci['spud']][:4] <= str(this_year - 2):
                reg_vm.append(norm_sigla(r[ci['name']]))
    except (OSError, ValueError, KeyError):
        pass
    cap_names = {norm_sigla(w['meta']['sigla']) for w in agg.wells.values() if w['meta'] and w['meta']['sigla']}
    if reg_vm:
        hit = sum(1 for s in reg_vm if s in cap_names)
        share = hit / len(reg_vm)
        checks.append(FA.chk('cap4-register', 'Neuquén well register found in SE production data', 'Vaca Muerta wells in the Neuquén register (spudded 2013 to two years ago)',
                             'Wells in Capítulo IV with the same name', f'2013–{this_year - 2}', len(reg_vm), hit, share - 1,
                             'ok' if share >= 0.8 else 'soft',
                             f'{share * 100:.0f} % of the register\'s Vaca Muerta wells are found by name in SE\'s production data. '
                             'The rest are dry, suspended, not yet producing or written differently.'))

    # Frakking
    frac_rows, lateral_of = [], {}
    if frac_path:
        frac_rows = read_frac(frac_path)
        for r in frac_rows:
            if r[10]:
                lateral_of[r[0]] = max(lateral_of.get(r[0], 0), r[10])
        ids = {r[0] for r in frac_rows if r[9][:4] >= '2012' and r[9] <= last + '31'}
        hit = sum(1 for i in ids if i in agg.wells)
        if ids:
            share = hit / len(ids)
            checks.append(FA.chk('frac-cap4', 'Fractured wells found in the production data', 'Wells in Adjunto IV (fractured since 2012)',
                                 'Same well id in Capítulo IV with production', '2012–', len(ids), hit, share - 1,
                                 'ok' if share >= 0.8 else 'soft',
                                 f'{share * 100:.0f} % of the fractured wells have reported production. Recently fractured wells are often not yet on production.'))
        vm_lat = [r[10] for r in frac_rows if r[8] and r[10]]
        if vm_lat and statistics.median(vm_lat) > 8000:
            checks.append(FA.chk('frac-units', 'Fracturing: lateral length in metres', 'Median Vaca Muerta lateral', '', '', statistics.median(vm_lat), None,
                                 None, 'hard', 'Median lateral is over 8,000 m; the unit is probably not metres.'))

    hard = [c for c in checks if c['status'] == 'hard']
    for c in checks:
        log(f'  [{c["status"]:>7}] {c["title"]}: {c["note"]}')
    if hard:
        raise SystemExit('Harde avvik i kontrollene: ingenting er skrevet. Send utskriften over til meg.')

    # Serier
    months = agg.months
    def group(kind, top=None, min_share=0.0):
        items = [(k, v) for k, v in agg.by[kind].items()]
        tot = lambda v: sum(v[0][:agg.mi[last] + 1]) * 6.29 + sum(v[1][:agg.mi[last] + 1])  # noqa: E731
        items.sort(key=lambda kv: -tot(kv[1]))
        out, rest = {}, None
        for n, (k, v) in enumerate(items):
            if top and n >= top:
                rest = rest or [array.array('d', [0.0]) * agg.n, array.array('d', [0.0]) * agg.n]
                for j in range(agg.n):
                    rest[0][j] += v[0][j]
                    rest[1][j] += v[1][j]
                continue
            out[k] = {'oil': ser(v[0], months, last), 'gas': ser(v[1], months, last)}
        if rest:
            out['Other'] = {'oil': ser(rest[0], months, last), 'gas': ser(rest[1], months, last)}
        return out

    li = agg.mi[last]
    ai = agg.mi.get(AREA_FROM, 0)
    area_rows = []
    wells_in = collections.defaultdict(lambda: [0, 0, 0])
    for w in agg.wells.values():
        m = w['meta']
        if not m:
            continue
        a = wells_in[m['akey']]
        a[0] += 1
        if w['oil'][li] > 0 or w['gas'][li] > 0:
            a[1] += 1
        if m['vm']:
            a[2] += 1
    for k, v in agg.by['area'].items():
        m = agg.area_meta[k]
        cum_o, cum_g = sum(v[0][:li + 1]), sum(v[1][:li + 1])
        if cum_o + cum_g <= 0:
            continue
        sub = lambda a: {months[i]: a[i] for i in range(ai, li + 1)}  # noqa: E731
        area_rows.append([k, m['name'], m['province'], m['basin'], m['op'], FA.rnd(sum(v[0][max(0, li - 11):li + 1]), 3),
                          FA.rnd(sum(v[1][max(0, li - 11):li + 1]), 3), FA.rnd(cum_o, 1), FA.rnd(cum_g, 1),
                          wells_in[k][0], wells_in[k][1], wells_in[k][2], FA.to_series(sub(v[0]), 3), FA.to_series(sub(v[1]), 3)])
    area_rows.sort(key=lambda r: -((r[5] or 0) * 6.29 + (r[6] or 0)))

    fields = []
    for (prov, f), ys in agg.field_year.items():
        tot = sum(o * 6.29 + g for o, g in ys.values())
        if tot > 0:
            fields.append([f, prov, {y: [FA.rnd(o, 2), FA.rnd(g, 2)] for y, (o, g) in sorted(ys.items()) if y <= last[:4]}])
    fields.sort(key=lambda r: -sum(v[0] * 6.29 + v[1] for v in r[2].values() if v[0] is not None))

    wl = well_rows(agg, last, lambda m: True)
    by_l12 = lambda i: sorted([r for r in wl if r[i]], key=lambda r: -r[i])[:TOP_WELLS]  # noqa: E731

    payload = {
        'fetched': time.strftime('%Y-%m-%d'),
        'source': {'capIV': {y: {'dataset': p['name'], 'resource': r.get('name'), 'modified': (r.get('last_modified') or '')[:10],
                                 'archived': wb_date(r)}
                             for y, (p, r) in cap4.items()},
                   'fracIV': {'dataset': frac[0]['name'], 'resource': frac[1].get('name'), 'modified': (frac[1].get('last_modified') or '')[:10],
                              'archived': wb_date(frac[1])} if frac and frac_path else None,
                   'portal': PORTALS[0], 'license': 'CC BY 4.0', 'via': 'wayback' if USE_WAYBACK else 'portal',
                   'petrodb': {'years': sorted(pdb), 'url': PETRODB_PAGE} if pdb else None},
        'first': first_ym, 'last': last, 'lastSeen': last_seen,
        'nat': {'oil': ser(agg.nat[0], months, last), 'gas': ser(agg.nat[1], months, last), 'water': ser(agg.nat[2], months, last)},
        'reporting': FA.to_series({m: agg.reporting[i] for i, m in enumerate(months) if m <= last}, 0),
        'basin': group('basin'), 'province': group('province'), 'resource': group('resource'), 'company': group('company', top=20),
        'areaCols': ['key', 'name', 'province', 'basin', 'op', 'l12Oil', 'l12Gas', 'cumOil', 'cumGas', 'wells', 'producing', 'vmWells', 'oil', 'gas'],
        'areas': area_rows,
        'fieldCols': ['name', 'province', 'years'], 'fields': fields[:300],
        'wellCols': WELL_COLS, 'topOil': by_l12(17), 'topGas': by_l12(18),
        'typeCurves': type_curves(agg, last, lateral_of, hz_names),
        'frac': frac_summary(frac_rows) if frac_rows else None,
        'checks': checks,
    }
    wells_payload = {'fetched': payload['fetched'], 'cols': WELL_COLS,
                     'wells': sorted([r for r in wl if r[9] or FA.norm(r[5]) == 'NEUQUEN'], key=lambda r: r[1] or r[0])}
    os.makedirs(out_dir, exist_ok=True)
    write(os.path.join(out_dir, 'argentina_se.json'), payload)
    write(os.path.join(out_dir, 'argentina_se_wells.json'), wells_payload)
    write(os.path.join(out_dir, 'argentina_se_catalog.json'), {'fetched': payload['fetched'], 'datasets': cat})
    log(f'\nFerdig: {agg.rows:,} rader, {len(agg.wells):,} brønner med produksjon, {first_ym}–{last}.')


def wb_date(r):
    """Datoen for arkivkopien i Wayback Machine (ÅÅÅÅ-MM-DD), eller None."""
    ts = (r.get('_wayback') or [None])[0]
    if not ts:
        idx = load_index().get(r.get('url'), {}).get('stamp', '')
        ts = idx[8:] if idx.startswith('wayback:') else None
    return f'{ts[:4]}-{ts[4:6]}-{ts[6:8]}' if ts else None


def write(path, payload):
    try:
        old = json.load(open(path, encoding='utf-8'))
        if {**old, 'fetched': None} == {**json.loads(json.dumps(payload)), 'fetched': None}:
            payload['fetched'] = old['fetched']
    except (OSError, ValueError):
        pass
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(payload, fh, ensure_ascii=False, separators=(',', ':'), sort_keys=True)
        fh.write('\n')
    log(f'Skrev {path} ({os.path.getsize(path) / 1024:.0f} KB)')


def main():
    global CACHE, OFFLINE, REFRESH
    ap = argparse.ArgumentParser(description='Henter SEs brønnproduksjon og frakkingdata (kjøres på egen maskin).')
    ap.add_argument('--from', dest='first', type=int, default=2012, help='første år med brønnproduksjon (standard 2012)')
    ap.add_argument('--cache', default=os.path.expanduser('~/.cache/ncs-argentina-se'), help='mellomlager for nedlastingene')
    ap.add_argument('--out', default='data', help='mappe for de ferdige filene (standard data)')
    ap.add_argument('--list', action='store_true', help='bare test tilgangen og skriv katalogen')
    ap.add_argument('--offline', action='store_true', help='bruk bare mellomlageret')
    ap.add_argument('--refresh', action='store_true', help='last ned alle filene på nytt')
    ap.add_argument('--skip-if-down', action='store_true', help='(for workflowen) beholdes for bakoverkompatibilitet; når portalen ikke svarer, brukes Wayback Machine')
    a = ap.parse_args()
    if not os.path.exists(ARGENTINA_JSON):
        sys.exit('Kjør skriptet fra repoets rotmappe (der data/argentina.json ligger).')
    CACHE, OFFLINE, REFRESH = a.cache, a.offline, a.refresh
    os.makedirs(CACHE, exist_ok=True)
    t0 = time.time()
    try:
        if a.list:
            pkgs = catalog()
            os.makedirs(a.out, exist_ok=True)
            write(os.path.join(a.out, 'argentina_se_catalog.json'), {'fetched': time.strftime('%Y-%m-%d'), 'datasets': compact_catalog(pkgs)})
            cap4, frac = pick_cap4(pkgs, a.first), pick_frac(pkgs)
            log(f'Capítulo IV: {len(cap4)} årsfiler ({", ".join(map(str, cap4)) or "ingen funnet"})')
            for y, (p, r) in cap4.items():
                log(f'  {y}: {r.get("name")} · {r.get("format")} · {r.get("size") or "?"} B · {r.get("url")}')
            log(f'Adjunto IV: {frac[1].get("url") if frac else "ikke funnet"}')
            if cap4 and not reachable(next(iter(cap4.values()))[1]['url']):
                sys.exit('\nNedlastingsserveren datos.energia.gob.ar svarer ikke fra denne tilkoblingen. Prøv et annet nett (hjemme, mobil).')
            log('Tilgangen virker. Kjør nå uten --list for å laste ned og bygge.')
            return
        build(a.first, a.out)
    except SchemaError as e:
        sys.exit(f'\n{e}\n\nFilformatet er annerledes enn skriptet venter. Send utskriften over til meg, så retter jeg det.')
    log(f'Tid: {time.time() - t0:.0f} s')


if __name__ == '__main__':
    main()
