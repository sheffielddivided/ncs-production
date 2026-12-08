#!/usr/bin/env python3
"""Argentinas olje- og gassreserver og SEs kartlag for hele landet.

Henter fra Secretaría de Energía (SE), via portalen eller, når den er nede,
arkivkopiene i Wayback Machine (samme oppsett som fetch_argentina_se.py):

  * Reserver og ressurser per konsesjon og felt, hasta el final de la vida útil
    (FVU), årlig fra 2004. Fra 2017 én fil med konvensjonell/ukonvensjonell,
    P1/P2/P3 og betingede ressurser per felt; 2004–2016 én tabell per år med
    totaler per basseng og for landet.
  * Kartlag: konsesjoner (concesiones de explotación), felt (yacimientos) og
    letetillatelser (permisos de exploración) for hele landet, med operatør
    og andeler.

Skriver data/argentina_reserves.json og data/argentina_se_geo.json.
Enheter: olje tusen m³ (Mm3), gass millioner m³ (MMm3), som i SEs filer.

  python fetch_argentina_reserves.py [--cache DIR] [--offline] [--refresh]
"""
import argparse
import collections
import csv
import io
import json
import math
import os
import re
import sys
import time
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fetch_argentina as FA       # noqa: E402
import fetch_argentina_se as SE    # noqa: E402

RES_DATASET = 'energia-reservas-petroleo-gas'
RES_DIR = 'http://www.energia.gob.ar/contenidos/archivos/Reorganizacion/informacion_del_mercado/mercado_hidrocarburos/informacion_estadistica/reservas/'
GEO_SETS = {'conc': 'energia-produccion-hidrocarburos---concesiones-explotacion',
            'fields': 'energia-produccion-hidrocarburos---yacimientos',
            'permits': 'energia-exploracion-hidrocarburos---permisos-exploracion'}
OUT_RES = 'data/argentina_reserves.json'
OUT_GEO = 'data/argentina_se_geo.json'
PROV_GEO = 'data/argentina_geo.json'
COLS = ['p1o', 'p1g', 'p2o', 'p2g', 'p3o', 'p3g', 'ro', 'rg']   # P1, P2, P3, ressurser; olje Mm3 / gass MMm3
BASINS = [('NOROESTE', 'Noroeste'), ('CUYANA', 'Cuyana'), ('NEUQU', 'Neuquina'), ('SAN JORGE', 'Golfo San Jorge'),
          ('AUSTRAL', 'Austral'), ('NORESTE', 'Noreste')]
SIMPLIFY = 0.002   # grader (≈ 200 m), Douglas–Peucker
log = SE.log


class FormatError(Exception):
    pass


def basin_of(s):
    n = FA.norm(s)
    for k, v in BASINS:
        if k in n:
            return v
    return FA.title_es(s) or 'Not stated'


def num(v):
    if v is None or v == '':
        return 0.0
    if isinstance(v, (int, float)):
        return float(v) if math.isfinite(v) else 0.0
    s = str(v).strip().replace(' ', '')
    if s in ('', '-', '--'):
        return 0.0
    if ',' in s and '.' in s:
        s = s.replace('.', '').replace(',', '.')
    elif ',' in s:
        s = s.replace(',', '.')
    try:
        return float(s)
    except ValueError:
        return 0.0


def r3(x):
    return round(x, 3) if abs(x) >= 0.0005 else 0


# ── Regneark ─────────────────────────────────────────────────────────────────
def sheets(path):
    """Alle arkene i det første regnearket i en zip (eller selve regnearket): [(navn, rader)]."""
    data, name = open(path, 'rb').read(), os.path.basename(path)
    if data[:2] == b'PK' and not name.lower().endswith('.xlsx'):
        z = zipfile.ZipFile(io.BytesIO(data))
        books = [n for n in z.namelist() if n.lower().endswith(('.xlsx', '.xls')) and not n.split('/')[-1].startswith('~')]
        if not books:
            raise FormatError(f'{name}: ingen regneark i zip-filen ({z.namelist()[:5]})')
        name, data = books[0], z.read(books[0])
    try:
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        return name, [(w.title, [list(r) for r in w.iter_rows(values_only=True)]) for w in wb.worksheets]
    except Exception:  # noqa: BLE001  (gamle .xls)
        import xlrd
        b = xlrd.open_workbook(file_contents=data)
        return name, [(s.name, [s.row_values(i) for i in range(s.nrows)]) for s in b.sheets()]


def fvu_sheet(shs):
    """Arket med reservene til slutten av feltenes levetid (FVU). Har ingen ark
    det navnet (2005: Hoja1–3), brukes det første arket med en tabell der
    tittelen nevner «vida útil»."""
    for t, rows in shs:
        f = SE.fold(t)
        if 'vida' in f or 'fvu' in f:
            return t, rows
    for t, rows in shs:
        head = SE.fold(' '.join(txt(c) for r in rows[:12] for c in r))
        if 'vida util' in head and 'concesion' not in head.split('vida util')[0][-40:]:
            return t, rows
    return None


def txt(v):
    return re.sub(r'\s+', ' ', str(v if v is not None else '')).strip()


def parse_new(rows, year):
    """2017–: én rad per felt. Kolonner: operatør, basseng, provins, konsesjon,
    felt, så 8 tall for konvensjonell, ukonvensjonell og sum (P1, P2, P3, ressurser)."""
    h = next((i for i, r in enumerate(rows[:20]) if r and FA.norm(txt(r[0])) == 'OPERADOR' and 'CONCES' in FA.norm(txt(r[3] if len(r) > 3 else ''))), None)
    if h is None:
        return None
    hdr = [FA.norm(txt(c)) for c in rows[h - 4]] if h >= 4 else []
    if len(rows[h]) < 29 or not re.fullmatch(r'\(M+3\)', FA.norm(txt(rows[h][5]))) or (hdr and 'CONVENCIONAL' not in ' '.join(hdr[5:7])):
        raise FormatError(f'{year}: uventet overskrift {[txt(c)[:12] for c in rows[h][:8]]}')
    out, total = [], None
    for r in rows[h + 1:]:
        if not r or all(c in (None, '') for c in r[:8]):
            continue
        c0 = FA.norm(txt(r[0]))
        if c0.startswith('TOTAL') and not txt(r[3]):   # «TOTAL AUSTRAL» er også et operatørnavn
            total = [num(v) for v in r[5:29]]
            break
        if not txt(r[3]):
            continue
        out.append({'op': txt(r[0]), 'basin': basin_of(r[1]), 'prov': FA.title_es(txt(r[2])), 'conc': txt(r[3]), 'field': txt(r[4]),
                    'conv': [num(v) for v in r[5:13]], 'unc': [num(v) for v in r[13:21]], 'tot': [num(v) for v in r[21:29]]})
    return {'rows': out, 'total': total}


def parse_old(rows, year):
    """2004–2016: hierarkisk tabell (basseng, provins, konsesjon, felt) med
    delsummer. Vi tar landstotalen og bassengtotalene."""
    u = next((i for i, r in enumerate(rows[:20]) if sum(bool(re.fullmatch(r'\(M+3\)', FA.norm(txt(c)))) for c in r) >= 4), None)
    if u is None:
        raise FormatError(f'{year}: fant ikke enhetsraden (Mm3/MMm3) i den gamle tabellen')
    vcols = [j for j, c in enumerate(rows[u]) if re.fullmatch(r'\(M+3\)', FA.norm(txt(c)))]
    lab = next((j for r in rows[:u + 1] for j, c in enumerate(r) if 'CUENCA, PROV' in FA.norm(txt(c))), None)
    if lab is None:
        raise FormatError(f'{year}: fant ikke kolonnen med navnene (CUENCA, PROVINCIA …)')

    def vals(r):
        v = [num(r[j]) if j < len(r) else 0.0 for j in vcols]
        return (v + [None] * 8)[:8]
    nat, prev, basins = None, None, {}
    for r in rows[u + 1:]:
        if lab >= len(r):
            continue
        n = FA.norm(txt(r[lab]))
        if n.startswith('TOTAL PAIS'):
            yy = re.search(r'(19|20)\d\d', n)
            if nat is None and (not yy or int(yy.group(0)) == year):
                nat = vals(r)
            elif yy and int(yy.group(0)) == year - 1:
                prev = vals(r)
        elif n.startswith('TOTAL CUENCA') and nat is None:
            basins[basin_of(n[12:])] = vals(r)   # bassengets egen total kommer etter delsummene (f.eks. «Cuenca Marina Austral»)
    if not basins:
        raise FormatError(f'{year}: fant ingen bassengtotaler i den gamle tabellen')
    return {'nat': nat, 'prev': prev, 'basins': basins, 'ncols': len(vcols)}


# ── Kilder ───────────────────────────────────────────────────────────────────
def year_of(url):
    m = re.findall(r'(?:19|20)\d\d', url.rsplit('/', 1)[-1])
    return int(m[-1]) if m else None


def res_files(pkgs):
    """FVU-filene per år: {år: [res, ...]} (nyeste først). Katalogens filer, og
    i arkivmodus også det som finnes i arkivet under reservemappen."""
    p = next((p for p in pkgs if p.get('name') == RES_DATASET), None)
    found = collections.defaultdict(list)
    for r in (p or {}).get('resources', []):
        u, f = r.get('url') or '', SE.fold(r.get('url', '').rsplit('/', 1)[-1])
        if f.endswith('.zip') and 'reserv' in f and 'hfc' not in f and 'boletin' not in f and year_of(u):
            found[year_of(u)].append(dict(r))
    if SE.USE_WAYBACK and not SE.OFFLINE:
        caps = SE.wayback_prefix(RES_DIR)
        log(f'  Wayback Machine: {len(caps)} arkivkopier under reservemappen')
        known = {r['url'].split('://', 1)[-1] for rs in found.values() for r in rs}
        best = {}
        for t, n, o in caps:
            f = SE.fold(o.rsplit('/', 1)[-1])
            if n >= SE.MIN_ARCHIVED and f.endswith('.zip') and 'reserv' in f and 'hfc' not in f and 'boletin' not in f and year_of(o):
                k = o.split('://', 1)[-1]
                if k not in known and t > best.get(k, ('',))[0]:
                    best[k] = (t, o)
        for k, (t, o) in best.items():
            found[year_of(o)].append({'url': 'http://' + k, 'name': o.rsplit('/', 1)[-1], '_wayback': (t, f'{SE.WAYBACK}/web/{t}id_/{o}')})
    return dict(sorted(found.items()))


def via(r):
    d = SE.wb_date(r)
    return {'file': r['url'].rsplit('/', 1)[-1], 'via': 'wayback' if d else 'portal', **({'archived': d} if d else {})}


# ── Reserver ─────────────────────────────────────────────────────────────────
def add(a, b):
    return [x + (y or 0) for x, y in zip(a, b)]


def build_reserves(pkgs, checks, prod):
    files = res_files(pkgs)
    log('Reservefiler: ' + ', '.join(f'{y} ({len(v)})' for y, v in files.items()))
    nat, conv, unc, basin, prov, comp, src = {}, {}, {}, {}, {}, {}, {}
    conc = collections.defaultdict(dict)   # nøkkel → {år: rad}
    meta, prev_nat = {}, {}
    for y, rs in files.items():
        got = None
        for r in rs:
            path = SE.download(r, f'Reserver {y}', always_check=False)
            if not path:
                continue
            try:
                book, shs = sheets(path)
            except Exception as e:  # noqa: BLE001
                log(f'    {y}: kunne ikke lese {os.path.basename(path)} ({e})')
                continue
            sh = fvu_sheet(shs)
            if not sh:
                log(f'    {y}: fant ikke FVU-arket ({[t for t, _ in shs]})')
                continue
            got = (r, book, sh)
            break
        if not got:
            log(f'  {y}: ingen lesbar fil')
            continue
        r, book, (title, rows) = got
        new = parse_new(rows, y)
        src[str(y)] = {**via(r), 'sheet': title}
        if new:
            rw = new['rows']
            t = [0.0] * 8
            cv, un = [0.0] * 8, [0.0] * 8
            bad = 0
            for x in rw:
                t, cv, un = add(t, x['tot']), add(cv, x['conv']), add(un, x['unc'])
                if any(abs(a + b - c) > 0.5 + 0.001 * abs(c) for a, b, c in zip(x['conv'], x['unc'], x['tot'])):
                    bad += 1
            nat[str(y)], conv[str(y)], unc[str(y)] = t, cv, un
            bb, pp, cc = collections.defaultdict(lambda: [0.0] * 8), collections.defaultdict(lambda: [0.0] * 8), collections.defaultdict(lambda: [0.0] * 4)
            for x in rw:
                bb[x['basin']] = add(bb[x['basin']], x['tot'])
                pp[x['prov']] = add(pp[x['prov']], x['tot'])
                g = SE.group_of(x['op']) or 'Not stated'
                cc[g] = add(cc[g], [x['tot'][0], x['tot'][1], x['unc'][0], x['unc'][1]])
                k = f"{FA.norm(x['prov'])}|{FA.norm(x['conc'])}"
                e = conc[k].setdefault(y, {'tot': [0.0] * 8, 'unc': [0.0] * 8, 'ops': collections.Counter(), 'fields': 0})
                e['tot'], e['unc'] = add(e['tot'], x['tot']), add(e['unc'], x['unc'])
                e['ops'][g] += x['tot'][0] + x['tot'][1] + 1e-6
                e['fields'] += 1
                meta[k] = (FA.title_es(x['conc']), x['prov'], x['basin'])
            basin[str(y)], prov[str(y)], comp[str(y)] = dict(bb), dict(pp), dict(cc)
            msg = f'{len(rw)} felt'
            if new['total']:
                tt = new['total']
                worst = max(abs(a / b - 1) for a, b in zip(t[:2], tt[16:18]) if b) if any(tt[16:18]) else 0
                checks.append(FA.chk(f'res-total-{y}', f'Reserves {y}: sum of the fields vs the file\'s TOTAL row', 'Sum of field rows (P1 oil)',
                                     'TOTAL row', str(y), t[0], tt[16], (t[0] / tt[16] - 1) if tt[16] else None,
                                     'hard' if worst > 0.01 else 'soft' if worst > 0.001 else 'ok',
                                     f'Proved oil and gas summed over {len(rw)} field rows against the total SE prints at the bottom of the sheet. Largest difference (oil, gas): {worst * 100:.2f} %.'))
                if worst > 0.01:
                    raise FormatError(f'{y}: feltene summerer ikke til TOTAL-raden ({worst * 100:.1f} %)')
            if bad:
                checks.append(FA.chk(f'res-split-{y}', f'Reserves {y}: conventional + unconventional = total', 'Rows where the parts do not add up', 'Field rows',
                                     str(y), bad, len(rw), None, 'soft' if bad > len(rw) * 0.01 else 'ok',
                                     'Each field row has conventional, unconventional and total columns; rows where they disagree are shown as SE published them.'))
            log(f'  {y}: {book} · ark «{title}» · {msg} · P1 olje {t[0]:,.0f} Mm3, gass {t[1]:,.0f} MMm3')
        else:
            old = parse_old(rows, y)
            bs = old['basins']
            s = [0.0] * 8
            for v in bs.values():
                s = add(s, [x or 0 for x in v])
            n = old['nat'] or [v if i < old['ncols'] else None for i, v in enumerate(s)]
            nat[str(y)] = n
            basin[str(y)] = {k: v for k, v in bs.items()}
            if old['nat']:
                d = s[0] / n[0] - 1 if n[0] else 0
                checks.append(FA.chk(f'res-basins-{y}', f'Reserves {y}: basin totals vs TOTAL PAÍS', 'Sum of the basin totals (P1 oil)', 'TOTAL PAÍS row',
                                     str(y), s[0], n[0], d, 'hard' if abs(d) > 0.01 else 'ok',
                                     'The older tables are hierarchical (basin, province, concession, field) with subtotals; the basin totals must add up to the national row.'))
                if abs(d) > 0.01:
                    raise FormatError(f'{y}: bassengene summerer ikke til landstotalen ({d * 100:.1f} %)')
            if old['prev']:
                prev_nat[y - 1] = (old['prev'][0], y)
            log(f'  {y}: {book} · ark «{title}» · {len(bs)} basseng · P1 olje {n[0]:,.0f} Mm3, gass {n[1]:,.0f} MMm3')
    if not nat:
        return None
    # kontinuitet: forrige års landstall slik de står i neste års fil, mot årets egen fil
    rows = [[y, FA.rnd(v, 1), FA.rnd(nat[str(y)][0], 1)] for y, (v, _) in sorted(prev_nat.items()) if str(y) in nat]
    if rows:
        worst = max(abs(a / b - 1) for _, a, b in rows if b)
        c = FA.chk('res-continuity', 'Reserves: same year in two consecutive files', "Previous year's P1 oil as printed in the next year's file",
                   "That year's own file", f'{rows[0][0]}–{rows[-1][0]}', rows[-1][1], rows[-1][2], rows[-1][1] / rows[-1][2] - 1 if rows[-1][2] else None,
                   'soft' if worst > 0.02 else 'ok', f'The 2005–2016 tables repeat the previous year\'s national total; a difference means SE revised it. Largest difference: {worst * 100:.2f} %.')
        c['years'] = rows
        checks.append(c)
    # R/P mot produksjonen (D, nasjonalt)
    ann = FA.annual(SE.ser_dict(prod['oil'])) if prod else {}
    gann = FA.annual(SE.ser_dict(prod['gas'])) if prod else {}
    rp = {y: [v[0] / ann[y] if ann.get(y) else None, v[1] / gann[y] if gann.get(y) else None] for y, v in nat.items()}
    good = [(y, a) for y, (a, b) in rp.items() if a]
    if good:
        lo, hi = min(a for _, a in good), max(a for _, a in good)
        checks.append(FA.chk('res-rp', 'Reserves: proved reserves vs production (R/P)', 'P1 oil reserves / oil production that year', 'Plausible range 4–25 years',
                             f'{good[0][0]}–{good[-1][0]}', FA.rnd(good[-1][1], 2), None, None, 'ok' if 4 <= lo and hi <= 25 else 'soft',
                             f'Reserves-to-production ratio from SE\'s reserves and the national production series: {lo:.1f}–{hi:.1f} years.'))
    years = sorted(nat)
    last = max((y for y in years if y in conv), default=None)
    ckeys = sorted(k for k, v in conc.items() if last and int(last) in v)
    concs = []
    for k in ckeys:
        e = conc[k][int(last)]
        name, pv, bs = meta[k]
        hist = {str(y): [r3(v['tot'][0]), r3(v['tot'][1])] for y, v in sorted(conc[k].items())}
        concs.append([k, name, pv, bs, e['ops'].most_common(1)[0][0], e['fields']] + [r3(v) for v in e['tot']] + [r3(e['unc'][0]), r3(e['unc'][1]), hist])
    R = lambda d: {y: [r3(x) if x is not None else None for x in v] for y, v in d.items()}   # noqa: E731
    return {'cols': COLS, 'years': years, 'last': last, 'nat': R(nat), 'conv': R(conv), 'unc': R(unc),
            'basin': {y: R(v) for y, v in basin.items()}, 'province': {y: R(v) for y, v in prov.items()},
            'company': {y: R(v) for y, v in comp.items()}, 'companyCols': ['p1o', 'p1g', 'up1o', 'up1g'],
            'rp': {y: [FA.rnd(a, 2) if a else None, FA.rnd(b, 2) if b else None] for y, (a, b) in rp.items()},
            'concCols': ['key', 'name', 'province', 'basin', 'op', 'fields'] + COLS + ['up1o', 'up1g', 'hist'], 'conc': concs,
            'files': src}


# ── Kart ─────────────────────────────────────────────────────────────────────
def dp(pts, tol):
    """Douglas–Peucker."""
    if len(pts) < 3:
        return pts
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        a, b = stack.pop()
        (x1, y1), (x2, y2) = pts[a], pts[b]
        dx, dy = x2 - x1, y2 - y1
        L = math.hypot(dx, dy)
        best, bi = 0.0, None
        for i in range(a + 1, b):
            x, y = pts[i]
            d = abs(dy * x - dx * y + x2 * y1 - y2 * x1) / L if L else math.hypot(x - x1, y - y1)
            if d > best:
                best, bi = d, i
        if bi is not None and best > tol:
            keep[bi] = True
            stack += [(a, bi), (bi, b)]
    return [p for p, k in zip(pts, keep) if k]


def rings_of(gj, tol=SIMPLIFY):
    """GeoJSON (Multi)Polygon → forenklede ytre ringer [[[lon, lat], ...], ...]."""
    try:
        g = json.loads(gj) if isinstance(gj, str) else gj
    except ValueError:
        return []
    polys = g.get('coordinates') or []
    if g.get('type') == 'Polygon':
        polys = [polys]
    out = []
    for poly in polys:
        for ring in poly[:1]:
            pts = [(float(p[0]), float(p[1])) for p in ring if len(p) >= 2]
            if len(pts) < 4:
                continue
            s = dp(pts, tol)
            if len(s) < 4:
                xs, ys = [p[0] for p in pts], [p[1] for p in pts]
                s = [(min(xs), min(ys)), (max(xs), min(ys)), (max(xs), max(ys)), (min(xs), max(ys)), (min(xs), min(ys))]
            out.append([[round(x, 3), round(y, 3)] for x, y in s])
    return out


def area_km2(rings):
    tot = 0.0
    for r in rings:
        k = math.cos(math.radians(sum(p[1] for p in r) / len(r))) * 111.32
        a = sum(r[i][0] * r[i + 1][1] - r[i + 1][0] * r[i][1] for i in range(len(r) - 1)) / 2
        tot += abs(a) * k * 110.57
    return tot


def centroid(rings):
    big = max(rings, key=lambda r: len(r))
    return sum(p[0] for p in big) / len(big), sum(p[1] for p in big) / len(big)


def inside(x, y, ring):
    c = False
    for i in range(len(ring) - 1):
        (x1, y1), (x2, y2) = ring[i], ring[i + 1]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            c = not c
    return c


def province_at(x, y, provs):
    for n, rings in provs.items():
        if any(inside(x, y, r) for r in rings):
            return n
    return 'Offshore'


def shares(s):
    out = []
    for part in re.split(r'<br>|\n', s or ''):
        m = re.match(r'\s*(.+?)\s*:\s*([\d.,]+)\s*%', part)
        if m:
            out.append([FA.clean(m.group(1)), FA.rnd(num(m.group(2)), 2)])
    return out


def read_csv(path):
    csv.field_size_limit(1 << 30)
    raw = open(path, 'rb').read()
    if raw[:2] == b'PK':
        z = zipfile.ZipFile(io.BytesIO(raw))
        n = next((n for n in z.namelist() if n.lower().endswith('.csv')), None)
        if not n:
            raise FormatError(f'{os.path.basename(path)}: ingen CSV i zip-filen')
        raw = z.read(n)
    t = raw.decode('utf-8-sig', errors='replace')
    first = t.split('\n', 1)[0]
    rd = csv.DictReader(io.StringIO(t), delimiter=';' if first.count(';') > first.count(',') else ',')
    rd.fieldnames = [SE.fold(f).strip() for f in rd.fieldnames]
    return list(rd)


def build_geo(pkgs, checks):
    provs = json.load(open(PROV_GEO, encoding='utf-8')).get('provinces', {})
    out, src = {}, {}
    for kind, ds in GEO_SETS.items():
        p = next((p for p in pkgs if p.get('name') == ds), None)
        res = [r for r in (p or {}).get('resources', []) if (r.get('format') or '').upper() == 'CSV' and 'licitac' not in SE.fold(r.get('name'))]
        if not res:
            log(f'  {kind}: fant ikke CSV-filen i katalogen')
            continue
        r = dict(res[0])
        path = SE.download(r, f'Kart: {kind}', always_check=False)
        if not path:
            log(f'  {kind}: ingen kopi å hente')
            continue
        rows = read_csv(path)
        if not rows or 'geojson' not in rows[0]:
            raise FormatError(f'{kind}: CSV-filen mangler geojson-kolonnen ({list(rows[0])[:8] if rows else []})')
        items, empty = [], 0
        for x in rows:
            rings = rings_of(x.get('geojson'))
            if not rings:
                empty += 1
                continue
            cx, cy = centroid(rings)
            if kind == 'fields':
                name, code, op = x.get('areayacimiento'), x.get('idya'), x.get('empresa_operadora') or x.get('empresa_informante')
                part = []
            else:
                name, code, op = x.get('nombre_de_area'), x.get('codigo_de_sesco'), x.get('empresa_operadora_sesco') or x.get('empresa_informante')
                part = shares(x.get('participacion_en_consorcio'))
            pv = province_at(cx, cy, provs)
            items.append({'name': FA.title_es(FA.clean(name)), 'code': FA.clean(code), 'op': FA.clean(op), 'grp': SE.group_of(op) or '',
                          'prov': pv, 'key': f'{FA.norm(pv)}|{FA.norm(name)}', 'km2': round(area_km2(rings), 1), 'part': part, 'rings': rings})
        items.sort(key=lambda i: (i['prov'], i['name'], i['code']))
        out[kind] = items
        src[kind] = {**via(r), 'resource': r.get('name'), 'modified': r.get('last_modified') or r.get('modified')}
        log(f'  {kind}: {len(items)} former ({empty} uten geometri), {sum(len(c) for i in items for c in i["rings"]):,} punkter')
        if len(items) < 20:
            raise FormatError(f'{kind}: bare {len(items)} former')
        checks.append(FA.chk(f'geo-{kind}', f'SE map layer: {dict(conc="production concessions", fields="fields", permits="exploration permits")[kind]}',
                             'Shapes with geometry', 'Rows in the file', '', len(items), len(rows), None, 'ok' if empty <= len(rows) * 0.05 else 'soft',
                             f'Rows without a usable polygon are left out ({empty}). Outlines simplified to about 200 m.'))
    return out, src


def main():
    ap = argparse.ArgumentParser(description='Henter SEs reserver og kartlag for hele Argentina.')
    ap.add_argument('--cache', default=os.path.expanduser('~/.cache/ncs-argentina-se'))
    ap.add_argument('--offline', action='store_true')
    ap.add_argument('--refresh', action='store_true')
    a = ap.parse_args()
    if not os.path.exists(SE.ARGENTINA_JSON):
        sys.exit('Kjør skriptet fra repoets rotmappe.')
    SE.CACHE, SE.OFFLINE, SE.REFRESH = a.cache, a.offline, a.refresh
    os.makedirs(SE.CACHE, exist_ok=True)
    t0 = time.time()
    pkgs = SE.catalog()
    probe = next((r['url'] for p in pkgs if p.get('name') == RES_DATASET for r in p.get('resources', []) if r.get('url', '').endswith('.zip')), RES_DIR)
    if not SE.OFFLINE and not SE.reachable(probe):
        SE.USE_WAYBACK = True
        log('SEs nedlastingsserver svarer ikke; henter filene fra arkivkopiene i Wayback Machine.')
    try:
        prod = json.load(open(SE.ARGENTINA_JSON, encoding='utf-8')).get('national')
    except (OSError, ValueError):
        prod = None
    checks = []
    try:
        res = build_reserves(pkgs, checks, prod)
        geo, gsrc = build_geo(pkgs, checks)
    except FormatError as e:
        sys.exit(f'\n{e}\n\nFilformatet er annerledes enn skriptet venter.')
    today = time.strftime('%Y-%m-%d')
    lic = {'license': 'CC BY 4.0', 'portal': 'http://datos.energia.gob.ar', 'via': 'wayback' if SE.USE_WAYBACK else 'portal'}
    if res:
        SE.write(OUT_RES, {'fetched': today, **res, 'checks': [c for c in checks if c['id'].startswith('res-')], 'source': lic})
    else:
        log('Ingen reservefiler kunne leses; beholder den gamle filen.')
    if geo:
        SE.write(OUT_GEO, {'fetched': today, **geo, 'checks': [c for c in checks if c['id'].startswith('geo-')], 'source': {**lic, 'files': gsrc}})
    log(f'Tid: {time.time() - t0:.0f} s')
    if not res and not geo:
        sys.exit(1)


if __name__ == '__main__':
    main()
