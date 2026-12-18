"""
Henter magasinfylling, strømpriser, utveksling og hydrologi fra nve-løsningen (sheffielddivided/nve)
og lagrer dem kompakt i data/power.json til Macro → NO power.

nve-repoet er og forblir kilden: det henter magasinstatistikken fra NVEs
åpne API (ukentlig, onsdag kl. 13) og day-ahead-priser fra ENTSO-E (daglig),
og publiserer resultatet som JSON under docs/. Dette skriptet leser bare de
publiserte filene og gjør dem om — det henter ingenting fra NVE eller ENTSO-E
selv.

    data/power.json
      reservoir.areas   NO (hele landet) og NO1–NO5 (elspotområdene):
                        [år, ISO-uke, fyllingsgrad %, fylling TWh]
                        (kapasiteten er fylling / fyllingsgrad)
      reservoir.next    neste publiseringsdato fra NVE
      prices.areas      NO1–NO5 og DE-LU: [år, ISO-uke, EUR/MWh, timer med pris]
                        (siste uke kan være ufullstendig: timer < 168)
      flows.net         netto eksport per utenlandsforbindelse, «NO2>DE-LU»:
                        [år, ISO-uke, MW (ut minus inn, ukesnitt), timer]
      hydrology         NVE seNorge per strømområde (docs/hydrologi.json):
        .weeks          [år, ISO-uke] for hver hele uke fra FIRST_YEAR
        .areas          NO (arealvektet snitt av NO1–NO5) og NO1–NO5:
                        {sno, avrenning, nedbor, temperatur}, én verdi per uke
        .normal         samme områder, uke 1–52, snitt/min/maks 1991–2020:
                        sno (snømengde), avrenning_cum og nedbor_cum (sum fra
                        uke 1), temperatur (bare snitt)
        .km2, .period   areal per område og normalperioden

Kjøres daglig av .github/workflows/update-sodir-data.yml, men kan også kjøres
lokalt, mot GitHub eller mot en lokal kopi av nve-repoet:

    pip install requests
    python fetch_nve.py
    python fetch_nve.py --local ../nve

Formatet sjekkes: manglende nøkler, for få rader eller uventede verdier gir en
tydelig feil og exit 1 uten at noe skrives. Unntaket er hydrologien: feiler
den, beholdes forrige versjon fra power.json og resten skrives. Fila skrives bare når innholdet
faktisk er endret.
"""

import argparse
import json
import os
import sys
import time

NVE_REPO = 'sheffielddivided/nve'
NVE_RAW = f'https://raw.githubusercontent.com/{NVE_REPO}/main/'
FILES = {'reservoir': 'docs/data.json', 'prices': 'docs/prices.json', 'flows': 'docs/flows.json',
         'hydrology': 'docs/hydrologi.json'}
OUT = os.path.join('data', 'power.json')

# Magasinfyllingen tas med for inneværende år og de 20 foregående. Appen
# sammenligner med de siste 20 hele årene, som nve-løsningen.
FIRST_YEAR = time.gmtime().tm_year - 20
AREAS = {('NO', 0): 'NO', ('EL', 1): 'NO1', ('EL', 2): 'NO2', ('EL', 3): 'NO3', ('EL', 4): 'NO4', ('EL', 5): 'NO5'}
PRICE_AREAS = ['NO1', 'NO2', 'NO3', 'NO4', 'NO5']
PRICE_REF = 'DE-LU'
# Hydrologi: variablene appen bruker, med antall desimaler, og normalperioden.
HYDRO_VARS = {'sno': 1, 'avrenning': 1, 'nedbor': 1, 'temperatur': 2}
HYDRO_CUM = ('avrenning', 'nedbor')
HYDRO_NORMAL = (1991, 2020)


def load(key, local):
    path = FILES[key]
    if local:
        with open(os.path.join(local, path), encoding='utf-8') as fh:
            return json.load(fh)
    import requests
    last = None
    for attempt in range(4):
        try:
            r = requests.get(NVE_RAW + path, timeout=120)
            r.raise_for_status()
            return r.json()
        except Exception as exc:  # noqa: BLE001
            last = exc
            time.sleep(2 ** (attempt + 1))
    raise RuntimeError(f'kunne ikke hente {path}: {last}')


def build_reservoir(rows):
    if not isinstance(rows, list) or len(rows) < 1000:
        raise ValueError('magasindata: forventet en liste med minst 1000 rader')
    out = {v: [] for v in AREAS.values()}
    nxt = None
    for r in rows:
        key = AREAS.get((r.get('omrType'), r.get('omrnr')))
        if not key:
            continue
        y, w, f = r.get('iso_aar'), r.get('iso_uke'), r.get('fyllingsgrad')
        if not isinstance(y, int) or not isinstance(w, int) or not 1 <= w <= 53:
            raise ValueError(f'magasindata: ugyldig år/uke i {r}')
        if y < FIRST_YEAR or f is None:
            continue
        if not 0 <= f <= 1.05:
            raise ValueError(f'magasindata: fyllingsgrad utenfor 0–1 i {r}')
        out[key].append([y, w, round(f * 100, 2), round(r.get('fylling_TWh') or 0, 3)])
        p = r.get('neste_Publiseringsdato') or ''
        if p[:4] > '2000' and (nxt is None or p > nxt):
            nxt = p
    for k, v in out.items():
        if len(v) < 400:
            raise ValueError(f'magasindata: for få rader for {k} ({len(v)})')
        v.sort()
    return {'areas': out, 'next': nxt[:10] if nxt else None}


def build_prices(d):
    if not isinstance(d, dict) or d.get('enhet') != 'EUR/MWh':
        raise ValueError('prisdata: ukjent format eller enhet')
    src = dict(d.get('omrader') or {})
    src.update({k: v for k, v in (d.get('referanse') or {}).items() if k == PRICE_REF})
    out = {}
    for k in PRICE_AREAS + [PRICE_REF]:
        rows = src.get(k)
        if not rows or len(rows) < 200:
            raise ValueError(f'prisdata: mangler eller for få uker for {k}')
        out[k] = sorted([r['iso_aar'], r['iso_uke'], round(r['pris'], 2), round(r.get('timer') or 0)]
                        for r in rows if r.get('pris') is not None)
    return {'areas': out, 'unit': 'EUR/MWh', 'source': d.get('kilde')}


# Fysisk flyt (ENTSO-E A11) per retning blir netto eksport per forbindelse:
# ut av Norge minus inn, i MW som ukesnitt. Mangler den ene retningen en uke,
# regnes den som 0 (de nye kablene har bare data fra de startet).
def build_flows(d):
    if not isinstance(d, dict) or 'MW' not in (d.get('enhet') or ''):
        raise ValueError('flytdata: ukjent format eller enhet')
    conns = d.get('forbindelser') or []
    ser = d.get('serier') or {}
    if len(conns) < 5:
        raise ValueError('flytdata: for få forbindelser')
    out = {}
    for c in conns:
        no, ab = c['norsk'], c['utland']
        ut = {(r['iso_aar'], r['iso_uke']): r for r in ser.get(f'{no}>{ab}', [])}
        inn = {(r['iso_aar'], r['iso_uke']): r for r in ser.get(f'{ab}>{no}', [])}
        rows = []
        for k in sorted(set(ut) | set(inn)):
            a, b = ut.get(k), inn.get(k)
            h = min(x['timer'] for x in (a, b) if x)
            rows.append([k[0], k[1], round((a['mw'] if a else 0) - (b['mw'] if b else 0)), round(h, 1)])
        if rows:
            out[f'{no}>{ab}'] = rows
    if len(out) < 5:
        raise ValueError('flytdata: for få forbindelser med data')
    return {'net': out, 'unit': 'MW', 'source': d.get('kilde')}


# Hydrologien fra nve-løsningen: ukeverdier per strømområde fra 1957. Hit tas
# bare hele uker (dager = 7) fra FIRST_YEAR med, pluss normalene som appen
# sammenligner med, ferdig regnet. Norge = arealvektet snitt av NO1–NO5.
def build_hydrology(d):
    if not isinstance(d, dict) or not d.get('uker') or not d.get('serier'):
        raise ValueError('hydrologi: ukjent format')
    weeks = [tuple(int(x) for x in u.split('-')) for u in d['uker']]
    n = len(weeks)
    if n < 3000 or weeks[0][0] > HYDRO_NORMAL[0]:
        raise ValueError(f'hydrologi: for kort serie ({n} uker fra {weeks[0]})')
    km2 = {k: (d.get('omrader') or {}).get(k, {}).get('km2') for k in PRICE_AREAS}
    if not all(isinstance(v, (int, float)) and v > 1000 for v in km2.values()):
        raise ValueError('hydrologi: mangler areal per område')
    src = {}
    for k in PRICE_AREAS:
        ser = d['serier'].get(k) or {}
        days = (d.get('dager') or {}).get(k) or [7] * n
        src[k] = {}
        for v in HYDRO_VARS:
            a = ser.get(v)
            if not isinstance(a, list) or len(a) != n or len(days) != n:
                raise ValueError(f'hydrologi: feil lengde for {k}/{v}')
            src[k][v] = [x if days[i] >= 7 else None for i, x in enumerate(a)]
    tot = sum(km2.values())
    src['NO'] = {v: [None if any(src[k][v][i] is None for k in PRICE_AREAS)
                     else sum(src[k][v][i] * km2[k] for k in PRICE_AREAS) / tot for i in range(n)]
                 for v in HYDRO_VARS}
    # Kontroll: verdiene skal ligge innenfor det fysisk rimelige.
    lim = {'sno': (0, 3000), 'avrenning': (0, 400), 'nedbor': (0, 500), 'temperatur': (-40, 30)}
    for k, vs in src.items():
        for v, a in vs.items():
            lo, hi = lim[v]
            bad = [x for x in a if x is not None and not lo <= x <= hi]
            if bad:
                raise ValueError(f'hydrologi: {k}/{v} utenfor {lo}–{hi}: {bad[:3]}')
    # Normaler for uke 1–52: per år først (summene fra uke 1), så snitt/min/maks.
    def normal(a, cum):
        per = {}
        acc = {}
        for (y, w), x in zip(weeks, a):
            if not HYDRO_NORMAL[0] <= y <= HYDRO_NORMAL[1] or w > 52:
                continue
            if cum:
                if x is None or (w > 1 and acc.get(y) is None):
                    acc[y] = None
                    continue
                acc[y] = (acc.get(y) or 0) + x if w > 1 else x
                x = acc[y]
            if x is not None:
                per.setdefault(w, []).append(x)
        out = {'mean': [], 'min': [], 'max': []}
        for w in range(1, 53):
            xs = per.get(w) or []
            if len(xs) < 25:
                raise ValueError(f'hydrologi: for få normalår for uke {w} ({len(xs)})')
            out['mean'].append(sum(xs) / len(xs))
            out['min'].append(min(xs))
            out['max'].append(max(xs))
        return out
    first = next(i for i, (y, _) in enumerate(weeks) if y >= FIRST_YEAR)
    keep = [i for i in range(first, n) if any(src['NO'][v][i] is not None for v in HYDRO_VARS)]
    if not keep or weeks[keep[-1]][0] < time.gmtime().tm_year - 1:
        raise ValueError('hydrologi: ingen ferske uker')
    r = lambda x, dg: None if x is None else round(x, dg)
    areas, norm = {}, {}
    for k, vs in src.items():
        areas[k] = {v: [r(vs[v][i], dg) for i in keep] for v, dg in HYDRO_VARS.items()}
        nk = norm[k] = {}
        for v, dg in HYDRO_VARS.items():
            cum = v in HYDRO_CUM
            m = normal(vs[v], cum)
            name = v + '_cum' if cum else v
            nk[name] = {s: [round(x, dg) for x in m[s]] for s in (('mean',) if v == 'temperatur' else ('mean', 'min', 'max'))}
            if cum:
                nk[v] = {'mean': [round(x, dg) for x in normal(vs[v], False)['mean']]}
    return {'weeks': [list(weeks[i]) for i in keep], 'areas': areas, 'normal': norm,
            'km2': dict(km2, NO=tot), 'period': list(HYDRO_NORMAL),
            'updated': d.get('oppdatert'), 'source': d.get('kilde')}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--local', help='les fra en lokal kopi av nve-repoet')
    args = ap.parse_args()
    try:
        payload = {
            'reservoir': build_reservoir(load('reservoir', args.local)),
            'prices': build_prices(load('prices', args.local)),
            'flows': build_flows(load('flows', args.local)),
            'source': f'https://github.com/{NVE_REPO}',
        }
    except Exception as exc:  # noqa: BLE001
        print(f'FEIL: {exc}', file=sys.stderr)
        return 1
    # Hydrologien er ikke nødvendig for resten: feiler den, beholdes den
    # forrige fra power.json, og resten skrives som vanlig.
    try:
        payload['hydrology'] = build_hydrology(load('hydrology', args.local))
    except Exception as exc:  # noqa: BLE001
        print(f'ADVARSEL: hydrologi: {exc}', file=sys.stderr)
        try:
            with open(OUT, encoding='utf-8') as fh:
                old = json.load(fh).get('hydrology')
            if old:
                payload['hydrology'] = old
                print('  beholder forrige hydrologi', file=sys.stderr)
        except Exception:  # noqa: BLE001
            pass
    text = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(',', ':')) + '\n'
    if os.path.exists(OUT):
        with open(OUT, encoding='utf-8') as fh:
            if fh.read() == text:
                print('= power.json uendret')
                return 0
    with open(OUT, 'w', encoding='utf-8') as fh:
        fh.write(text)
    print(f'+ power.json skrevet ({len(text.encode()) / 1024:.0f} KB)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
