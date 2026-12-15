#!/usr/bin/env python3
"""Argentina: equity-produksjon per selskap (andel av hver konsesjons produksjon).

Henter ingenting; bygger på filene de andre skriptene har skrevet:

  data/argentina_se.json       produksjon per konsesjon og måned (SE, Capítulo IV)
  data/argentina.json          Neuquéns konsesjonsregister med andeler (i dag)
  data/argentina_se_geo.json   SEs konsesjonskart med andeler (hele landet)

Andelene: for konsesjoner i Neuquén provinsens register (mest oppdatert,
med GyP), ellers SEs konsesjonskart. Finnes ingen andeler, får operatøren
hele produksjonen, og konsesjonen telles som «bare operatør» i dekningen.
Som for Brasil brukes dagens andeler for hele perioden: ingen av kildene
har historikk for andelene.

Kontroller: andelene summerer til 100 %, hvor stor del av produksjonen som
har kjente andeler, at equity summert over selskapene er lik summen av
konsesjonene, og at operert produksjon per selskap stemmer med SEs
selskapstabell.

Skriver data/argentina_equity.json.

  python build_argentina_equity.py
"""
import collections
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fetch_argentina as FA       # noqa: E402
import fetch_argentina_se as SE    # noqa: E402

OUT = 'data/argentina_equity.json'
BOE = 6.2898          # fat per m³ olje; 1 000 m³ gass = 1 m³ o.e. (som på NCS-sidene)
TOP = 25
log = SE.log


# Selskaper som har skiftet eier, samlet under dagens konsern (som NCS-sidene)
ALIAS = {'Sinopec Argentina Exploration And Production': 'Compañía General de Combustibles',   # kjøpt av CGC i 2021
         'Cgc Energia': 'Compañía General de Combustibles'}


def grp(name):
    g = FA.group_of(name) or FA.clean(name)
    return ALIAS.get(g, g)


def nkey(s):
    return FA.norm(s).replace(' ', '')


def base(s):
    s = re.sub(r'_.*$', '', str(s or ''))
    s = re.sub(r'\s+-\s+formaci[oó]n vaca muerta$', '', s, flags=re.I)
    return nkey(s)


def main():
    if not os.path.exists(SE.ARGENTINA_JSON):
        sys.exit('Kjør skriptet fra repoets rotmappe.')
    D = json.load(open(SE.ARGENTINA_JSON, encoding='utf-8'))
    try:
        S = json.load(open('data/argentina_se.json', encoding='utf-8'))
    except (OSError, ValueError):
        sys.exit('Mangler data/argentina_se.json (produksjon per konsesjon); ingenting å bygge.')
    try:
        G = json.load(open('data/argentina_se_geo.json', encoding='utf-8'))
    except (OSError, ValueError):
        G = {'conc': []}
    AC = D['areaCols']
    nq = collections.defaultdict(list)
    for r in D['areas']:
        a = dict(zip(AC, r))
        if a.get('partners'):
            nq[nkey(a['name'])].append(a)
    sg_key, sg_base, sg_any = {}, collections.defaultdict(list), collections.defaultdict(list)
    for g in G.get('conc', []):
        if g.get('part'):
            sg_key[g['key']] = g
            sg_base[(nkey(g['prov']), base(g['name']))].append(g)
            sg_any[base(g['name'])].append(g)

    def any_prov(name):
        # Konsesjoner som krysser provinsgrenser eller ligger til havs (SE: «Estado
        # Nacional», kartet: «Offshore»): samme navn i en annen provins, når alle
        # treffene har de samme andelene
        c = sg_any.get(base(name)) or []
        return c[0] if c and all(sorted(map(tuple, x['part'])) == sorted(map(tuple, c[0]['part'])) for x in c) else None

    cols = S['areaCols']
    ci = {k: i for i, k in enumerate(cols)}
    last = S['last']
    months = None
    eq = collections.defaultdict(lambda: {'oil': collections.defaultdict(float), 'gas': collections.defaultdict(float)})
    opd = collections.defaultdict(lambda: {'oil': collections.defaultdict(float), 'gas': collections.defaultdict(float)})
    area_tot = {'oil': collections.defaultdict(float), 'gas': collections.defaultdict(float)}
    holdings = collections.defaultdict(list)
    cover = collections.Counter()
    bad_sum = []
    stale = []
    l12 = lambda d: sum(v for m, v in d.items() if m > FA.ym_add(last, -12))  # noqa: E731
    for r in S['areas']:
        a = {k: r[i] for k, i in ci.items()}
        prov, name = a['province'], a['name']
        oil, gas = SE.ser_dict(a['oil']), SE.ser_dict(a['gas'])
        op = grp(a['op']) if a['op'] else 'Not stated'
        src, parts = None, None
        if nkey(prov) == 'NEUQUEN' and nq.get(nkey(name)):
            m = nq[nkey(name)][0]
            parts, src = [(grp(p[0]), p[1]) for p in m['partners']], 'nqn'
        else:
            g = sg_key.get(a['key']) or (sg_base.get((nkey(prov), base(name))) or [None])[0] or any_prov(name)
            if g:
                parts, src = [(grp(p[0]), p[1]) for p in g['part']], 'se'
        tot = sum(p[1] for p in parts) if parts else 0
        if parts and abs(tot - 100) > 1:
            bad_sum.append(f'{name} ({tot:g} %)')
        if parts and op != 'Not stated' and op not in {g_ for g_, _ in parts}:
            # Operatøren i produksjonsdataene står ikke blant eierne: et salg ligger
            # mellom andelslisten (Neuquén i dag, SEs kart 2022) og produksjonen.
            # Operatøren på produksjonstidspunktet får alt.
            stale.append(f'{name} ({prov}): {", ".join(sorted({g_ for g_, _ in parts}))} → {op}')
            parts, src, tot = [(op, 100)], 'stale', 100
        if not parts or tot <= 0:
            parts, src, tot = [(op, 100)], 'op', 100
        sh = collections.defaultdict(float)
        for g_, p in parts:
            sh[g_] += p / tot          # normalisert til 100 %
        w = l12(oil) * BOE * 1000 / 365 + l12(gas) * BOE * 1000 / 365
        cover[src] += w
        for p, d in (('oil', oil), ('gas', gas)):
            for m, v in d.items():
                if v is None:
                    continue
                area_tot[p][m] += v
                opd[op][p][m] += v
                for g_, s in sh.items():
                    eq[g_][p][m] += v * s
        for g_, s in sh.items():
            holdings[g_].append([a['key'], name, prov, a['basin'], op, FA.rnd(s * 100, 2), FA.rnd(l12(oil) * s, 3), FA.rnd(l12(gas) * s, 3), src])

    checks = []
    tw = sum(cover.values()) or 1
    known = (cover['nqn'] + cover['se']) / tw   # «stale» og «op» telles som ukjent
    checks.append(FA.chk('eq-coverage', 'Equity: production with known shares', 'Share of production (boe, last 12 months) with partner shares',
                         '', last, FA.rnd(known * 100, 1), None, None, 'ok' if known > 0.9 else 'soft',
                         f'{known * 100:.1f} % of production has shares from the Neuquén register ({cover["nqn"] / tw * 100:.0f} %) or SE\'s concession map '
                         f'({cover["se"] / tw * 100:.0f} %). The rest is credited 100 % to the operator (no shares found {cover["op"] / tw * 100:.1f} %, shares out of date {cover["stale"] / tw * 100:.1f} %).'))
    checks.append(FA.chk('eq-stale', 'Equity: shares and production from different dates', 'Concessions whose operator is not among the listed owners', '', last,
                         len(stale), None, None, 'ok' if not stale else 'fixed',
                         ('The operator in SE\'s production data is not among the owners in the share list: a sale lies between the two '
                          '(the Neuquén register is today\'s, SE\'s map a 2022 copy). The operator at the time of production is credited 100 %: ' + '; '.join(stale[:10]) + ('…' if len(stale) > 10 else ''))
                         if stale else 'Every operator is among the listed owners.'))
    checks.append(FA.chk('eq-sum100', 'Equity: partner shares add up to 100 %', 'Concessions where the shares do not add up', '', '',
                         len(bad_sum), None, None, 'ok' if not bad_sum else 'fixed',
                         ('Shares are scaled to 100 %: ' + ', '.join(bad_sum[:8]) + ('…' if len(bad_sum) > 8 else '')) if bad_sum else 'All partner lists add up to 100 %.'))
    diff = max((abs(sum(eq[g]['oil'].get(m, 0) for g in eq) / v - 1) for m, v in area_tot['oil'].items() if v > 0), default=0)
    checks.append(FA.chk('eq-balance', 'Equity: companies add up to the concessions', 'Sum of equity production', 'Sum of concession production',
                         '', None, None, diff, 'ok' if diff < 1e-6 else 'hard', f'Largest monthly difference {diff * 100:.4f} %.'))
    # Operert produksjon per selskap mot SEs selskapstabell (operatør som rapporterer)
    tbl = {c['name']: SE.ser_dict(c['oil']) for c in D.get('companies', [])}
    rows = []
    for g_ in ('YPF', 'Pan American Energy', 'Vista', 'Pluspetrol', 'Tecpetrol', 'Pampa Energía'):
        if g_ in tbl and g_ in opd:
            ya = SE.annual({m: v for m, v in opd[g_]['oil'].items() if m <= last})
            yb = SE.annual(tbl[g_])
            ys = sorted(set(ya) & set(yb))
            if ys:
                rows.append([g_, ys[-1], FA.rnd(ya[ys[-1]], 1), FA.rnd(yb[ys[-1]], 1), ya[ys[-1]] / yb[ys[-1]] - 1 if yb[ys[-1]] else None])
    if rows:
        worst = max(abs(r[4]) for r in rows if r[4] is not None)
        c = FA.chk('eq-operated', 'Operated oil per company vs SE\'s company table', 'Capítulo IV, concessions by operator', 'SE company table (datos.gob.ar)',
                   str(rows[0][1]), None, None, worst, 'ok' if worst < 0.05 else 'soft',
                   'Largest difference ' + f'{worst * 100:.1f} %: ' + ', '.join(f'{r[0]} {r[4] * 100:+.1f} %' for r in rows if r[4] is not None)
                   + '. SE\'s table counts the reporting company; a few concessions report under a partner or a subsidiary.')
        c['rows'] = rows
        checks.append(c)
    for c in checks:
        log(f'  [{c["status"]:>7}] {c["title"]}: {c["note"]}')
    if any(c['status'] == 'hard' for c in checks):
        raise SystemExit('Harde avvik: ingenting er skrevet.')

    score = {g_: l12(v['oil']) * BOE + l12(v['gas']) * BOE for g_, v in eq.items()}
    order = sorted(eq, key=lambda g_: -score[g_])
    out = {
        'fetched': time.strftime('%Y-%m-%d'), 'first': min(min(v['oil']) for v in eq.values() if v['oil']), 'last': last,
        'coverage': {k: FA.rnd(v / tw, 4) for k, v in cover.items()},
        'companies': {g_: {'eq': {p: FA.to_series({m: v for m, v in eq[g_][p].items() if m <= last}, 3) for p in ('oil', 'gas')},
                           'op': {p: FA.to_series({m: v for m, v in opd[g_][p].items() if m <= last}, 3) for p in ('oil', 'gas')} if g_ in opd else None}
                      for g_ in order[:TOP]},
        'total': {p: FA.to_series({m: v for m, v in area_tot[p].items() if m <= last}, 3) for p in ('oil', 'gas')},
        'order': order,
        'l12': {g_: [FA.rnd(l12(eq[g_]['oil']), 2), FA.rnd(l12(eq[g_]['gas']), 2),
                     FA.rnd(l12(opd[g_]['oil']), 2) if g_ in opd else 0, FA.rnd(l12(opd[g_]['gas']), 2) if g_ in opd else 0, len(holdings[g_]),
                     sum(1 for h in holdings[g_] if h[4] == g_)] for g_ in order},
        'l12Cols': ['eqOil', 'eqGas', 'opOil', 'opGas', 'concessions', 'operated'],
        'holdingCols': ['key', 'name', 'province', 'basin', 'op', 'share', 'eqOil', 'eqGas', 'src'],
        'holdings': {g_: sorted(holdings[g_], key=lambda h: -((h[6] or 0) * BOE + (h[7] or 0) * BOE)) for g_ in order},
        'checks': checks,
    }
    SE.write(OUT, out)
    log(f'{len(order)} selskaper, {len(S["areas"])} konsesjoner, til {last}.')


if __name__ == '__main__':
    main()
