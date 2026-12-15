#!/usr/bin/env python3
"""Argentina: SEs egne filer fra et offentlig speil, når SEs portal ikke svarer.

SEs portal datos.energia.gob.ar stenger ute skytjenere (GitHub Actions og
andre datasentre) siden slutten av oktober 2026, men svarer vanlige
tilkoblinger. Prosjektet github.com/Buggy69/argentina-oil-gas (MIT, data
CC BY 4.0) henter fem av SEs filer fra en vanlig maskin hver uke og legger dem
uendret, gzippet, i data/portal_snapshot/ sammen med en manifestfil med
SEs URL, «last_modified» og sha256 for hver fil.

Skriptet henter filene derfra (låst til siste commit som endret mappen),
sjekker sha256 mot manifestet, og bruker bare filer som stemmer:

  serie_historica_petroleo/gas   SEs offisielle månedsserie per basseng og
                                 for skifer og tight (fra 2006)
  padron_primera_produccion      første produksjonsmåned per brønn
  capitulo_iv_pozos              SEs brønnregister for hele landet, med
                                 koordinater, ressurstype og status
  fractura_adjunto_iv            frakkingdata per brønn (oppdateres daglig)

Krysskontroller: bassengene summert mot SEs total, totalen mot landets serie
(data/argentina.json) og mot summen av SEs brønndata (data/argentina_se.json),
skifer mot brønndataene, frakking mot det vi alt har, og hvor gammelt speilet
er. Harde avvik (feil enhet, feil fil) stopper uten å skrive noe.

Skriver data/argentina_se_mirror.json. Enheter som ellers på siden: olje
tusen m³, gass millioner m³ per måned.

  python fetch_argentina_mirror.py
"""
import argparse
import collections
import csv
import gzip
import hashlib
import io
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fetch_argentina as FA       # noqa: E402
import fetch_argentina_se as SE    # noqa: E402

REPO = 'Buggy69/argentina-oil-gas'
DIR = 'data/portal_snapshot'
RAW = 'https://raw.githubusercontent.com/{repo}/{ref}/{dir}/{name}'
OUT = 'data/argentina_se_mirror.json'
FILES = ['serie_historica_petroleo.csv', 'serie_historica_gas.csv', 'padron_primera_produccion.csv',
         'capitulo_iv_pozos.csv', 'fractura_adjunto_iv.csv']
BASINS = [('austral', 'Austral'), ('gsj', 'Golfo San Jorge'), ('neuquina', 'Neuquina'), ('noroeste', 'Noroeste'), ('cuyana', 'Cuyana')]
GRID = 0.1         # grader per rute i brønnkartet (≈ 10 km)
STALE_DAYS = 60    # eldre speil gir et mykt avvik
log = SE.log


def get(url, binary=True, tries=3):
    last = None
    for k in range(tries):
        try:
            r = SE.S.get(url, timeout=60, headers={'User-Agent': SE.UA})
            if r.status_code == 200:
                return r.content if binary else r.text
            last = f'HTTP {r.status_code}'
            if r.status_code == 404:
                break
        except Exception as e:  # noqa: BLE001
            last = str(e)[:120]
        time.sleep(2 * (k + 1))
    raise OSError(f'{url}: {last}')


def latest_commit():
    """Siste commit som endret speilmappen (sha, dato); None hvis API-et ikke svarer."""
    try:
        r = SE.S.get(f'https://api.github.com/repos/{REPO}/commits', params={'path': DIR, 'per_page': 1}, timeout=30,
                     headers={'Accept': 'application/vnd.github+json', 'User-Agent': SE.UA,
                              **({'Authorization': 'Bearer ' + os.environ['GITHUB_TOKEN']} if os.environ.get('GITHUB_TOKEN') else {})})
        if r.status_code == 200 and r.json():
            c = r.json()[0]
            return c['sha'], c['commit']['committer']['date'][:10]
    except Exception:  # noqa: BLE001
        pass
    return None


def fetch_files(cache):
    """Laster ned manifestet og filene; gir (manifest, {navn: tekst}, ref, dato, sjekker)."""
    checks = []
    lc = latest_commit()
    ref, cdate = lc if lc else ('main', None)
    log(f'Speil: {REPO} @ {ref[:10]}' + (f' ({cdate})' if cdate else ''))
    man = json.loads(get(RAW.format(repo=REPO, ref=ref, dir=DIR, name='_portal_manifest.json'), binary=False))
    res = man.get('resources') or {}
    texts, bad = {}, []
    for name in FILES:
        meta = res.get(name)
        if not meta:
            bad.append(f'{name} (not in the manifest)')
            continue
        path = os.path.join(cache, 'mirror_' + name + '.gz')
        blob = None
        if os.path.exists(path):
            blob = open(path, 'rb').read()
            raw = gzip.decompress(blob)
            if hashlib.sha256(raw).hexdigest() != meta.get('sha256'):
                blob = None
        if blob is None:
            try:
                blob = get(RAW.format(repo=REPO, ref=ref, dir=DIR, name=name + '.gz'))
            except OSError as e:
                log(f'  {name}: {e}')
                bad.append(f'{name} (download failed)')
                continue
        raw = gzip.decompress(blob)
        if hashlib.sha256(raw).hexdigest() != meta.get('sha256'):
            log(f'  {name}: sha256 stemmer ikke med manifestet; filen brukes ikke')
            bad.append(f'{name} (checksum differs from the manifest)')
            continue
        with open(path, 'wb') as fh:
            fh.write(blob)
        texts[name] = raw.decode('utf-8-sig', errors='replace')
        log(f'  {name}: {len(raw) / 1e6:.1f} MB, SE oppdaterte {meta.get("last_modified", "")[:10]}, sha256 ok')
    checks.append(FA.chk('mirror-sha', 'Mirror: files identical to the ones SE published', 'Files with matching sha256',
                         'Files listed', man.get('fetched_at', '')[:10], len(texts), len(FILES), None,
                         'ok' if not bad else 'soft',
                         'Each file is checked against the sha256 recorded when it was downloaded from SE\'s portal.'
                         + (f' Not used: {", ".join(bad)}.' if bad else ' All files match.')))
    age = None
    try:
        age = (time.time() - time.mktime(time.strptime(man['fetched_at'][:10], '%Y-%m-%d'))) / 86400
    except (KeyError, ValueError):
        pass
    checks.append(FA.chk('mirror-age', 'Mirror: how recent is the copy of SE\'s files?', 'Days since the mirror fetched from SE', '',
                         man.get('fetched_at', '')[:10], FA.rnd(age, 0), None, None,
                         'ok' if age is not None and age <= STALE_DAYS else 'soft',
                         'The copy is refreshed weekly by the mirror\'s maintainer from an ordinary connection.'
                         + ('' if age is not None and age <= STALE_DAYS else f' It is more than {STALE_DAYS} days old; the mirror may have stopped.')))
    return man, texts, ref, cdate, checks


def rows_of(text):
    rd = csv.reader(io.StringIO(text))
    cols = [SE.key_of(c) for c in next(rd)]
    return cols, rd


def col(cols, rx, label):
    for i, c in enumerate(cols):
        if re.search(rx, c):
            return i
    raise SE.SchemaError(f'{label}: finner ikke kolonnen /{rx}/. Kolonnene: {", ".join(cols)}')


def historic(text, label):
    """SEs serie per basseng og ressurstype → {kolonne: {ym: verdi}}."""
    cols, rd = rows_of(text)
    ti = col(cols, r'^indice_tiempo$', label)
    idx = {b: col(cols, rf'cuenca_{k}$', label) for k, b in BASINS}
    idx['total'] = col(cols, r'(^|_)total$', label)
    idx['SH'] = col(cols, r'(^|_)shale(_gas)?$', label)
    idx['TI'] = col(cols, r'(^|_)tight(_gas)?$', label)
    out = collections.defaultdict(dict)
    for r in rd:
        if not r or not re.match(r'^\d{4}-\d{2}', r[ti]):
            continue
        ym = r[ti][:4] + r[ti][5:7]
        for k, i in idx.items():
            try:
                out[k][ym] = float(r[i]) / 1000    # m³ → tusen m³ (olje), tusen m³ → millioner m³ (gass)
            except (ValueError, IndexError):
                pass
    return out


def build(cache):
    man, T, ref, cdate, checks = fetch_files(cache)
    if not T:
        raise SystemExit('Ingen brukbare filer i speilet; ingenting er skrevet.')
    try:
        D = json.load(open(SE.ARGENTINA_JSON, encoding='utf-8'))
    except (OSError, ValueError):
        D = {}
    try:
        SEJ = json.load(open('data/argentina_se.json', encoding='utf-8'))
    except (OSError, ValueError):
        SEJ = {}
    out = {'fetched': time.strftime('%Y-%m-%d'),
           'source': {'repo': REPO, 'ref': ref, 'commit': cdate, 'mirrorFetched': man.get('fetched_at', '')[:10],
                      'license': 'CC BY 4.0 (SE data); mirror MIT',
                      'files': {n: {'modified': (man['resources'][n].get('last_modified') or '')[:10], 'url': man['resources'][n].get('url'),
                                    'used': n in T} for n in FILES if n in man.get('resources', {})}}}

    # ── Månedsserier per basseng og ressurstype ──
    H = {}
    for p, name in (('oil', 'serie_historica_petroleo.csv'), ('gas', 'serie_historica_gas.csv')):
        if name in T:
            H[p] = historic(T[name], name)
    if len(H) == 2:
        basin, resource = {}, {}
        for _, b in BASINS:
            basin[b] = {p: FA.to_series(H[p][b], 3) for p in H}
        for k in ('SH', 'TI'):
            resource[k] = {p: FA.to_series(H[p][k], 3) for p in H}
        resource['CO'] = {p: FA.to_series({m: max(0.0, v - H[p]['SH'].get(m, 0) - H[p]['TI'].get(m, 0)) for m, v in H[p]['total'].items()}, 3)
                          for p in H}
        out['basin'], out['resource'] = basin, resource
        out['total'] = {p: FA.to_series(H[p]['total'], 3) for p in H}
        out['first'] = min(min(H[p]['total']) for p in H)
        out['last'] = min(max(H[p]['total']) for p in H)
        # Bassengene summert mot totalen
        worst = 0.0
        for p in H:
            for m, t in H[p]['total'].items():
                s = sum(H[p][b].get(m, 0) for _, b in BASINS)
                if t:
                    worst = max(worst, abs(s / t - 1))
        checks.append(FA.chk('mirror-basins', 'SE series by basin: basins add up to the total', 'Sum of five basins', 'Total in the same file',
                             f'{out["first"]}–{out["last"]}', None, None, worst, 'ok' if worst < 0.002 else 'soft' if worst < 0.02 else 'hard',
                             f'Largest monthly difference {worst * 100:.2f} %.'))
        nat = (D.get('national') or {})
        if nat.get('oil'):
            SE.compare('mirror-nat-oil', 'Oil: SE series by basin vs the national series', 'SE series by basin and resource (mirror)',
                       'National series (datos.gob.ar, SE indicators, JODI)', H['oil']['total'], SE.ser_dict(nat['oil']), 0.05, 0.015, checks,
                       'Both are SE\'s figures; a wrong unit or a wrong file would show up here as a large difference.')
            SE.compare('mirror-nat-gas', 'Gas: SE series by basin vs the national series', 'SE series by basin and resource (mirror)',
                       'National series (datos.gob.ar)', H['gas']['total'], SE.ser_dict(nat['gas']), 0.05, 0.015, checks, '')
        if SEJ.get('nat'):
            last = SEJ.get('last', '0')
            for p in ('oil', 'gas'):
                wells = {m: v for m, v in SE.ser_dict(SEJ['nat'][p]).items() if m <= last}
                SE.compare(f'mirror-cap4-{p}', f'{"Oil" if p == "oil" else "Gas"}: SE series vs the sum of SE\'s well data',
                           'SE series by basin and resource (mirror)', 'Capítulo IV, sum of wells', H[p]['total'], wells, 0.05, 0.015, checks,
                           'The series is SE\'s own summary of the same well declarations.')
            sh = (SEJ.get('resource') or {}).get('SH')
            if sh:
                SE.compare('mirror-cap4-shale', 'Shale oil: SE series vs the shale wells in SE\'s well data', 'SE series, shale (mirror)',
                           'Capítulo IV, wells classified as shale', H['oil']['SH'], {m: v for m, v in SE.ser_dict(sh['oil']).items() if m <= last},
                           0.15, 0.05, checks, 'SE classifies some wells differently in the summary series and the well files; a few per cent is expected.')
        log(f'  serie per basseng og ressurstype: {out["first"]}–{out["last"]}')

    # ── Brønnregisteret og første produksjon ──
    reg = {}
    if 'capitulo_iv_pozos.csv' in T:
        cols, rd = rows_of(T['capitulo_iv_pozos.csv'])
        c = {k: col(cols, rx, 'capitulo_iv_pozos') for k, rx in
             (('id', r'^idpozo$'), ('basin', r'^cuenca$'), ('prov', r'^provincia$'), ('res', r'^tipo_recurso$'), ('sub', r'^sub_tipo_recurso$'),
              ('type', r'^tipopozo$'), ('state', r'^tipoestado$'), ('geo', r'^geojson$'), ('company', r'^empresa$'), ('spud', r'^adjiv_fecha_inicio_perf$'))}
        bad_geo = 0
        for r in rd:
            if len(r) <= max(c.values()):
                continue
            try:
                lon, lat = json.loads(r[c['geo']])['coordinates'][:2]
            except (ValueError, KeyError, TypeError):
                lon = lat = None
            if lon is not None and not (-76 <= lon <= -52 and -56 <= lat <= -21):
                bad_geo += 1
                lon = lat = None
            res = SE.res_class(r[c['res']], r[c['sub']])
            if res == 'CO' and 'conv' not in SE.fold(r[c['res']]):
                res = ''    # «No informado», «Sin reservorio»
            st = SE.fold(r[c['state']])
            reg[r[c['id']].strip()] = {'basin': FA.title_es(r[c['basin']]), 'res': res, 'lon': lon, 'lat': lat,
                                       'active': st.startswith(('extraccion efectiva', 'en inyeccion efectiva', 'otras situacion activo')),
                                       'aband': 'abandon' in st, 'type': SE.fold(r[c['type']]), 'spud': r[c['spud']][:4]}
        log(f'  brønnregister: {len(reg):,} brønner')
        with_geo = sum(1 for w in reg.values() if w['lon'] is not None)
        checks.append(FA.chk('mirror-register', 'SE well register: wells with valid coordinates', 'Wells with a point inside Argentina',
                             'Wells in the register', '', with_geo, len(reg), with_geo / len(reg) - 1 if reg else None,
                             'ok' if reg and with_geo / len(reg) > 0.98 else 'soft',
                             f'{bad_geo} wells have coordinates outside Argentina and are left off the map.'))
    first = {}
    if 'padron_primera_produccion.csv' in T:
        cols, rd = rows_of(T['padron_primera_produccion.csv'])
        ii, iy, im = col(cols, r'^idpozo$', 'padron'), col(cols, r'^anio$', 'padron'), col(cols, r'^mes$', 'padron')
        for r in rd:
            try:
                first[r[ii].strip()] = f'{int(r[iy]):04d}{int(r[im]):02d}'
            except (ValueError, IndexError):
                pass
        log(f'  første produksjon: {len(first):,} brønner, siste {max(first.values())}')
    if first:
        # SE fører bare året for de fleste brønnene (måned 01); 2006 er første år i
        # listen og samler alle eldre brønner. Derfor årlig fra 2007.
        last = out.get('last') or max(first.values())
        by = collections.defaultdict(collections.Counter)
        for wid, m in first.items():
            if '2007' <= m[:4] and m <= last:
                w = reg.get(wid)
                by[m[:4]][(w['res'] or 'NS') if w else 'NS'] += 1
        out['newWells'] = {y: dict(sorted(c.items())) for y, c in sorted(by.items())}
        out['newWellsLast'] = last
        if reg:
            hit = sum(1 for w in first if w in reg)
            checks.append(FA.chk('mirror-padron', 'Wells with first production found in SE\'s well register', 'Wells in the first-production list',
                                 'Same well id in the register', '', len(first), hit, hit / len(first) - 1,
                                 'ok' if hit / len(first) > 0.95 else 'soft',
                                 f'{hit / len(first) * 100:.1f} % of the wells are found; the rest are counted as «not stated».'))
    if reg:
        y3 = str(time.localtime().tm_year - 3)
        cells = {}
        for wid, w in reg.items():
            if w['lon'] is None or w['type'].startswith(('sumidero', 'acuifero', 'monitoreo', 'bidireccional')):
                continue
            k = (int((w['lon'] + 180) // GRID), int((w['lat'] + 90) // GRID))
            cl = cells.setdefault(k, [0, 0, 0, 0, collections.Counter()])
            cl[0] += 1
            cl[1] += w['active']
            cl[2] += w['res'] in ('SH', 'TI')
            cl[3] += (first.get(wid, '') or w['spud'] + '01')[:4] >= y3
            cl[4][w['basin']] += 1
        out['grid'] = {'step': GRID, 'cols': ['x', 'y', 'wells', 'active', 'unconv', 'recent', 'basin'], 'recentFrom': y3,
                       'cells': sorted([[x, y, a, b, c, d, bc.most_common(1)[0][0]] for (x, y), (a, b, c, d, bc) in cells.items()])}
        log(f'  brønnkart: {len(cells):,} ruter à {GRID}°')

    # ── Frakking (Adjunto IV) ──
    if 'fractura_adjunto_iv.csv' in T:
        p = os.path.join(cache, 'mirror_fractura_adjunto_iv.csv')
        with open(p, 'w', encoding='utf-8') as fh:
            fh.write(T['fractura_adjunto_iv.csv'])
        rows = SE.read_frac(p)
        mod = (man['resources']['fractura_adjunto_iv.csv'].get('last_modified') or '')[:10].replace('-', '')
        future = [r for r in rows if mod and r[9] > mod]
        rows = [r for r in rows if not (mod and r[9] > mod)]
        fs = SE.frac_summary(rows)
        out['frac'] = fs
        out['fracLast'] = max((r[9] for r in rows if r[9]), default=None)
        if future:
            checks.append(FA.chk('mirror-frac-future', 'Fracturing: jobs dated after the file was published', 'Jobs left out', '', mod,
                                 len(future), None, None, 'fixed', f'{len(future)} job{"s" if len(future) > 1 else ""} with a start date after SE published the file '
                                 '(typing errors or planned jobs) left out.'))
        old = (SEJ.get('frac') or {}).get('all')
        if old:
            yc = fs['yearCols']
            ji = yc.index('jobs')
            new = {r[0]: r[ji] for r in fs['all']}
            arch = ((SEJ.get('source') or {}).get('fracIV') or {}).get('archived') or ''
            settled = str(int(arch[:4]) - 2) if arch else '0'
            ov = [(r[0], r[ji], new.get(r[0])) for r in old if r[0] in new and r[ji]]
            lost = [(y, o, n) for y, o, n in ov if n < o * 0.95]
            grew = max((n / o - 1 for y, o, n in ov if y <= settled), default=0)
            y = ov[-1] if ov else ('', None, None)
            st = 'hard' if lost else 'soft' if grew > 0.1 else 'ok'
            checks.append(FA.chk('mirror-frac', 'Fracturing: mirror vs the copy we already had', 'Fracturing jobs per year (mirror)',
                                 f'Same file from the Wayback Machine ({arch or "?"})', f'{ov[0][0]}–{y[0]}' if ov else '', y[2], y[1],
                                 (y[2] / y[1] - 1) if y[1] else None, st,
                                 (f'Fewer jobs in the mirror for {", ".join(x[0] for x in lost)}: the files do not match. ' if lost else '')
                                 + 'Same SE file at two dates; operators report jobs late, so the newer copy has more in recent years '
                                 f'(last year in both: {y[1]} → {y[2]}). Up to {settled}: largest difference {grew * 100:.1f} %.'))
        log(f'  frakking: {len(rows):,} jobber til {out["fracLast"]}')

    out['checks'] = checks
    hard = [c for c in checks if c['status'] == 'hard']
    for c in checks:
        log(f'  [{c["status"]:>7}] {c["title"]}: {c["note"]}')
    if hard:
        raise SystemExit('Harde avvik i kontrollene: ingenting er skrevet.')
    SE.write(OUT, out)


def main():
    ap = argparse.ArgumentParser(description='Henter SEs filer fra speilet i Buggy69/argentina-oil-gas.')
    ap.add_argument('--cache', default=os.path.expanduser('~/.cache/ncs-argentina-se'), help='mellomlager')
    a = ap.parse_args()
    if not os.path.exists(SE.ARGENTINA_JSON):
        sys.exit('Kjør skriptet fra repoets rotmappe (der data/argentina.json ligger).')
    os.makedirs(a.cache, exist_ok=True)
    t0 = time.time()
    build(a.cache)
    log(f'Tid: {time.time() - t0:.0f} s')


if __name__ == '__main__':
    main()
