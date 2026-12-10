"""Figurene i Sodirs ressursrapporter, fra tallgrunnlaget Sodir legger ut.

Sodir gir ut ressursrapporten omtrent annethvert år og legger ut en Excel-fil
med tallene bak figurene (ett ark per figur). Filene ligger i
data/resource-reports-raw/ (lastet ned for hånd fra sodir.no) og skrives til
data/resource_reports.json, som NCS → Resources leser.

Engangsskript: kjøres på nytt når en ny rapport legges til. Krever openpyxl.

Arkene følger en fast mal: metadata øverst (figurnummer, figurtekst, akser,
kilde) og så en tabell der én rad gir serienavnene på engelsk og kolonne B
gir kategoriene (som regel årstall). Malen er lest generisk; det som må
bestemmes per figur — graftype, stabling, hvilke serier som går på
høyreaksen — står i STYLE nederst, én oppføring per år. Figurer uten
oppføring vises som stablede søyler.
"""
import json
import re
import sys
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parent
RAW = ROOT / 'data' / 'resource-reports-raw'
OUT = ROOT / 'data' / 'resource_reports.json'


def clean(v):
    if isinstance(v, str):
        v = re.sub(r'\s+', ' ', v).strip()
        return v or None
    return v


def num(v):
    if v is None or v == '':
        return None
    if isinstance(v, (int, float)):
        return round(float(v), 4) if isinstance(v, float) else v
    s = str(v).strip().replace('−', '-').replace(' ', '')
    try:
        return round(float(s.replace(',', '.')), 4)
    except ValueError:
        return None


def label_key(a):
    """Etiketten i kolonne A (eller B), normalisert: 'Y-akse2 ENG:' -> 'y-akse2 eng'."""
    return re.sub(r'[:\s]+$', '', str(a)).strip().lower() if isinstance(a, str) else None


META = {
    'caption': ('figure caption', 'figurtekst eng'),
    'caption_no': ('figurtekst', 'figurtekst nor'),
    'x': ('x-axis', 'x-akse eng'),
    'y': ('y-axis', 'y-akse eng'),
    'y2': ('y-axis 2', 'y-akse2 eng', 'y-akse 2 eng'),
    'source': ('source',),
    'num': ('figur nr',),
}
META_LABELS = {n for ns in META.values() for n in ns} | {'x-akse nor', 'y-akse nor', 'y-akse2 nor', 'x-akse', 'y-akse', 'y-akse 2', 'kilde'}


HDR = re.compile(r'^(data ?type|data ?typer? eng)$')


def is_text(vals):
    vals = [v for v in vals if v not in (None, '')]
    return bool(vals) and sum(isinstance(v, str) and num(v) is None for v in vals) > len(vals) / 2


def parse_sheet(ws, swap=False):
    rows = [[clean(c) for c in r] for r in ws.iter_rows(values_only=True)]
    width = max((len(r) for r in rows), default=0)
    rows = [r + [None] * (width - len(r)) for r in rows]
    # Etikettene står i kolonne A, B eller C (malen er forskjøvet i noen ark).
    lab = {}
    for i, r in enumerate(rows):
        for j, c in enumerate(r[:3]):
            k = label_key(c)
            if k and k not in lab:
                lab[k] = (i, j)
    meta = {}
    for key, names in META.items():
        for n in names:
            if n in lab:
                i, j = lab[n]
                v = rows[i][j + 1] if j + 1 < width else None
                if v not in (None, '') and label_key(v) not in META_LABELS:
                    meta[key] = str(v)
                    break
    hi = next(((i, j) for k, (i, j) in lab.items() if HDR.match(k)), None)
    if hi is None:
        return meta, None
    hi, c0 = hi
    body = [r for r in rows[hi + 1:] if any(c not in (None, '') for c in r[c0:])]
    if not body:
        return meta, None
    hdr = rows[hi]
    col = lambda j: [r[j] for r in body]
    has = lambda j: any(v not in (None, '') for v in col(j))
    # Kolonnene: kategorikolonnen (etikettkolonnen, om den har innhold) og
    # alle kolonner til høyre med overskrift eller tall.
    # Kategorikolonnen er etikettkolonnen, eller kolonnen til venstre for den
    # når bare den har innhold (2022-arkene med årstall i kolonne A).
    left = c0 if has(c0) else (c0 - 1 if c0 > 0 and has(c0 - 1) else None)
    cand = ([left] if left is not None else []) + [j for j in range(c0 + 1, width) if has(j)]
    text = [j for j in cand if j == left or is_text(col(j))]
    # Samme kategorier på norsk og engelsk side om side: behold den engelske.
    text = [j for j in text if not any(k > j and col(k) == col(j) for k in text)
            and not (j + 1 in text and hdr[j] in (None, '') and hdr[j + 1] not in (None, ''))]
    nums = [j for j in cand if j not in text]
    nor = rows[hi - 1]
    name = lambda j: str(hdr[j]) if hdr[j] not in (None, '') else str(nor[j]) if nor[j] not in (None, '') else 'Value'
    def yearlike(vals):
        vals = [num(v) for v in vals if v not in (None, '')]
        return bool(vals) and all(v is not None and float(v).is_integer() and 1900 < v < 2200 for v in vals)
    if not text:
        cat_j = nums.pop(0) if nums and yearlike(col(nums[0])) else None
        outer = None
    elif len(text) == 1:
        cat_j, outer = text[0], None
    else:
        outer, cat_j = (text[-1], text[0]) if swap else (text[0], text[-1])
    def norm(c):
        return int(c) if isinstance(c, float) and c.is_integer() else c
    # Seriene holdes per kolonne (og ytre verdi), ikke per navn: Sodir har ark
    # med to kolonner med samme overskrift (2024, fig. 5.18).
    cats, series, names = [], {}, {}
    if outer is None:
        for j in nums:
            series[j], names[j] = {}, name(j)
    for n, r in enumerate(body):
        c = norm(r[cat_j]) if cat_j is not None else n + 1
        if c in (None, ''):
            continue
        if c not in cats:
            cats.append(c)
        ci = cats.index(c)
        for j in nums:
            v = num(r[j])
            if v is None:
                continue
            if outer is None:
                key = j
            else:
                key = f'{r[outer]} – {name(j)}' if r[outer] not in (None, '') else name(j)
                names[key] = key
            series.setdefault(key, {})[ci] = v
    out = [{'name': names[k], 'data': [d.get(i) for i in range(len(cats))]} for k, d in series.items() if d]
    # En tallkolonne som bare gjentar kategoriene (et ekstra «Year»).
    out = [s for s in out if s['data'] != cats]
    cat_label = str(hdr[cat_j]) if cat_j is not None and hdr[cat_j] not in (None, '') and not HDR.match(label_key(hdr[cat_j]) or '') else None
    return meta, {'catLabel': cat_label, 'cats': cats, 'series': out}


# Kategorinavn Sodir har latt stå på norsk i det engelske tallgrunnlaget.
CAT_MAP = {
    'Nordsjøen': 'North Sea', 'Norskehavet': 'Norwegian Sea', 'Barentshavet': 'Barents Sea',
    'Små selskap': 'Small companies', 'Europeiske gass-/kraftselskap': 'European gas/power companies',
    'Store internasjonale selskap': 'Majors', 'Mellomstore selskap': 'Medium-sized companies',
    'Store norske selskap': 'Large Norwegian companies',
    'Esploration cots': 'Exploration costs',   # skrivefeil i 2024-arket (fig. 6.3)
}

# Engangsjobben per rapport: hvordan hver figur skal tegnes. Seriene velges
# med begynnelsen av det engelske navnet (uten hensyn til store/små bokstaver).
#   chart    'bar' (standard) | 'line' | 'area' | 'pie' | 'hbar' (liggende søyler)
#   stacked  False gir søyler side om side (standard: stablet)
#   line     serier som tegnes som linje på venstreaksen
#   y2       serier på høyreaksen (linje, eller søyler med y2bar)
#   pct      serier oppgitt som andel (0–1) som vises i prosent; True = alle
#   scale    {serie: faktor} for serier i en annen enhet enn aksen
#   drop     serier som utelates (summer som gjentar stabelen o.l.)
#   rename   {indeks: navn} der Sodirs overskrift er feil
#   transpose bytt kategorier og serier
#   swap     i lange tabeller (to tekstkolonner): bruk den første som kategori
#   catFrom  serien med startåret, som slås sammen med kategorien til «fra–til»
#   title, x, y, y2Title  overstyrer tekstene fra arket
#   skip     arket har ikke tallgrunnlag
#   add      [(navn, ark, [serier])]: ny serie som summen av serier i et
#            annet ark i samme rapport (der Sodir har delt figurene opp)
#   area     serier tegnet som fylt flate bak søylene
#   vline    {'at': kategori, 'label': tekst}: stiplet loddrett strek
#   barWidth søylebredde som andel av plassen (standard Chart.js 0.9)
#   sumCat   navn på en ekstra kategori med summen av de andre (etter transpose)
#   skipNull søyler uten verdi tar ikke plass i gruppen
#   colors   {serie: farge}; outline: serier tegnet som omriss uten fyll
#   band     [lav, høy]: grå flate mellom to linjeserier (scenariospenn)
#   endLabels seriene får navnet sitt ved enden av linjen, i seriens farge
#   smooth   linjene tegnes glatte
#   catRename {kategori: nytt navn}
#   seriesOrder [serier]: rekkefølgen seriene stables i (nederst først)
#   waterfall {'total': navn, 'count': serie, 'fold': [kategorier]}: hvert
#            tiltak flyter oppå summen av de forrige, og en totalsøyle til
#            slutt; fold-kategorier har ingen egen søyle, men er med i
#            totalen; count-serien vises som tall i sirkler under søylene
#   yMax     øverste verdi på y-aksen; høyere søyler kuttes og får en merkelapp
#   clipLabel tekst på kuttede søyler, med {cat} og {value}
#   hline    {'series', 'from', 'to', 'label'}: stiplet vannrett strek ved
#            snittet av serien fra og med from til og med to
#   fadeFrom søylene fra og med denne kategorien tegnes lysere (prognose)
#   sortBy   [serier]: kategoriene sorteres synkende på summen av seriene
#   total    egen søyle til venstre for grafen: {'title', 'label', 'y',
#            'sheet', 'cat', 'series': [(navn, [serier i arket])]}
#   split    kategorier som «Liquids - North Sea» deles i gruppe og kategori:
#            {'Liquids': 'Liquids', 'Gas': 'Gas'} (prefiks -> gruppenavn). Hver
#            gruppe blir sin egen stabel per kategori (væske og gass side om
#            side), i hver sin fargeskala. Kategorier uten prefiks utelates.
STYLE = {
    2026: {
        'Fig. 1.5': {'drop': ['Mn bbl/day']},
        'Fig. 1.8': {'line': ['Number of active']},
        'Fig. 1.10': {'chart': 'line', 'x': '-', 'band': ['Low', 'High'], 'endLabels': True, 'smooth': True,
                      'colors': {'Historical production': '#b3b3b3', 'Base': '#4a6fb5', 'High': '#8e0a8e', 'Low': '#ef7d00'}},
        'Fig. 3.1': {'line': ['Total production'], 'y2': ['Fields', 'Non-producing'], 'y2bar': True},
        'Fig. 3.2': {'y2': ['Share of gas'], 'y2Title': 'Share of gas, %'},
        'Fig. 3.4': {'y2': ['Operating costs per', 'Production']},
        'Fig. 3.5': {'chart': 'hbar', 'drop': ['Total remaining'], 'sortBy': ['Remaining'], 'y': 'Million scm oil', 'x': 'Field'},
        'Fig. 3.6': {'chart': 'waterfall', 'x': '-', 'title': 'Concrete measures awaiting development decision reported in 2025',
                     'catRename': {'Late-life production': 'Late-phase production',
                                   'Injection and advanced recovery methods': 'Advanced methods (EOGR)'},
                     'rename': {1: 'Gas', 2: 'Liquids'}, 'colors': {'Gas': '#e8002a', 'Liquids': '#00a33b'},
                     'waterfall': {'total': 'Total incl. other', 'count': 'Number of projects', 'unit': 'projects', 'fold': ['Other']}},
        'Fig. 3.13': {'swap': True, 'chart': 'waterfall', 'x': '-', 'sortBy': ['Liquids', 'Gas'],
                      'title': 'Possible development solutions for the development of discoveries',
                      'catRename': {'Well(s) from an existing facility': 'Well(s) from existing facility',
                                    'Subsea development tied back to an existing facility': 'Subsea development tied back to existing facility'},
                      'rename': {0: 'Number of discoveries', 1: 'Liquids', 2: 'Gas'}, 'seriesOrder': ['Number of discoveries', 'Gas', 'Liquids'],
                      'colors': {'Gas': '#e8002a', 'Liquids': '#00a33b'},
                      'waterfall': {'total': 'Total', 'count': 'Number of discoveries', 'unit': 'discoveries'}},
        'Fig. 4.2': {'y2': ['Oil price']},
        'Fig. 4.3': {'y2': ['Oil price']},
        'Fig. 4.4': {'y2': ['Number of active']},
        'Fig. 4.7': {'stacked': False, 'line': ['Produced'], 'x': '-', 'rename': {1: 'Discovery volume'},
                     'seriesOrder': ['Discovery volume', 'Produced'],
                     'colors': {'Discovery volume': '#3a82d8', 'Produced': '#2e2e9e'}, 'yMax': 300,
                     'clipLabel': 'Discovery volume in {cat}: {value} mn scm oe',
                     'hline': {'series': 'Discovery volume', 'from': 2016, 'to': 2025,
                               'label': 'Avg. annual resource growth'}},
        'Fig. 4.9': {'chart': 'bar', 'stacked': False, 'x': '-', 'title': 'Historical acquisition of seismic data (1979–2025)',
                     'line': ['Total kilometers', '2D km'], 'y2': ['Sum 3D'], 'y2bar': True, 'y': 'Total kilometers sailed / 2D km',
                     'rename': {0: 'Total kilometers sailed'},
                     'colors': {'Total kilometers sailed': '#3a82d8', '2D km': '#00a33b', 'Sum 3D/4D/4C km2': '#e8002a'}},
        'Fig. 4.14': {'chart': 'bar', 'stacked': True, 'x': '-', 'fadeFrom': 2026, 'line': ['Accumulated cash flow'],
                      'title': 'Estimated cumulative cash flow from exploration activities in the period 2000–2025',
                      'rename': {0: 'Accumulated revenues', 1: 'Accumulated investments and costs',
                                 2: 'Accumulated exploration costs', 3: 'Accumulated cash flow'},
                      'seriesOrder': ['Accumulated revenues', 'Accumulated exploration costs',
                                      'Accumulated investments and costs', 'Accumulated cash flow'],
                      'colors': {'Accumulated revenues': '#00a33b', 'Accumulated exploration costs': '#8e0a8e',
                                 'Accumulated investments and costs': '#f5c400', 'Accumulated cash flow': '#2e2e9e'}},
        'Fig. 4.15': {'stacked': False, 'transpose': True, 'x': '-',
                      'title': 'Net present value with revenues and costs related to exploration activities in the period 2000–2025',
                      'catRename': {'7% discount rate': 'Discounted', 'Oil and gas revenues': 'Revenue',
                                    'Capital and operating costs': 'Investments and costs'},
                      'colors': {'Revenue': '#3f954b', 'Exploration costs': '#8a2a8e', 'Investments and costs': '#efc137',
                                 'NPV': '#2c4a9c'}},
        'Fig. 5.2': {'y2': ['USD/bbl'], 'rename': {7: 'Oil price, USD/bbl'}},
        'Fig. 5.3': {'line': ['Sum of shares']},
    },
    2024: {
        'Fig. 4.3': {'skip': True},
        'Fig. 4.4': {'y2': ['USD/bbl']},
        'Fig. 4.7': {'chart': 'line', 'rename': {0: 'Historical production'}},
        'Fig. 5.1': {'split': {'Liquids': 'Liquids', 'Gas': 'Gas'}, 'x': '-'},
        # Ressursene står ikke i arket: de er summen av ressursklassene i
        # fig. 5.18, og totalsøylen er summene for hele sokkelen i fig. 5.1.
        'Fig 5.2': {'add': [('Resources', 'Fig. 5.18', ['Resources', 'Undiscovered'])],
                    'colors': {'Historical': '#b3b3b3', 'Reserves': '#382ca3', 'Resources': '#a9b9e3'},
                    'outline': ['Resources'], 'y': 'Million scm oe per year', 'x': '-',
                    'total': {'title': 'Total', 'label': 'NCS', 'y': 'Million scm oe', 'sheet': 'Fig. 5.1', 'cat': 'Tatal',
                              'series': [('Reserves', ['Reserves']), ('Resources', ['Resources', 'Undiscovered'])]}},
        'Fig. 5.6': {'add': [('Resources in discoveries and undiscovered resources in open areas', 'Fig. 5.18', ['Resources in discoveries', 'Undiscovered'])],
                     'colors': {'Historical': '#b3b3b3', 'Reserves': '#382ca3', 'Resources in fields': '#5066b5',
                                'Resources in discoveries and undiscovered resources in open areas': '#a9b9e3'},
                     'outline': ['Resources in discoveries and undiscovered resources in open areas'], 'y': 'Million scm oe per year', 'x': '-',
                     'total': {'title': 'Total', 'label': 'NCS', 'y': 'Million scm oe', 'sheet': 'Fig. 5.1', 'cat': 'Tatal',
                               'series': [('Reserves', ['Reserves']), ('Resources in fields', ['Resources in fields']),
                                          ('Resources in discoveries and undiscovered resources in open areas', ['Resources in discoveries', 'Undiscovered'])]}},
        'Fig. 5.13': {'title': 'Remaining reserves and resources in fields and discoveries: historical production 2019–2023 and expected production 2024–2033',
                      'add': [('Undiscovered resources - open areas', 'Fig. 5.18', ['Undiscovered'])],
                      'colors': {'Historical': '#b3b3b3', 'Reserves': '#382ca3', 'Resources in fields': '#5066b5',
                                 'Resources in discoveries': '#8197cf', 'Undiscovered resources - open areas': '#a9b9e3'},
                      'outline': ['Undiscovered resources - open areas'], 'y': 'Million scm oe per year', 'x': '-',
                      'total': {'title': 'Total', 'label': 'NCS', 'y': 'Million scm oe', 'sheet': 'Fig. 5.1', 'cat': 'Tatal',
                                'series': [('Reserves', ['Reserves']), ('Resources in fields', ['Resources in fields']),
                                           ('Resources in discoveries', ['Resources in discoveries']),
                                           ('Undiscovered resources - open areas', ['Undiscovered'])]}},
        'Fig. 5.7': {'chart': 'hbar', 'x': 'Field'},
        'Fig. 5.8': {'chart': 'pie', 'y': 'Million scm', 'x': '-'},
        'Fig. 5.9': {'chart': 'pie', 'y': 'Million scm', 'x': '-'},
        'Fig. 5.10': {'title': 'Number of production wells and investments in production drilling on the NCS, 2011–2023',
                      'y2': ['Production wells'], 'rename': {3: 'Production wells'}},
        'Fig. 5.18': {'title': 'Remaining reserves and resources: historical production 2019–2023 and expected production from reserves, resources and undiscovered resources in opened areas 2024–2033',
                      'rename': {3: 'Resources in discoveries', 4: 'Undiscovered resources - open areas'},
                      'colors': {'Historical': '#b3b3b3', 'Reserves': '#382ca3', 'Resources in fields': '#5066b5',
                                 'Resources in discoveries': '#8197cf', 'Undiscovered resources - open areas': '#b0c2e6',
                                 'Undiscovered resources - unopened areas': '#a9b9e3'},
                      'outline': ['Undiscovered resources - unopened areas'], 'y': 'Million scm oe per year', 'x': '-',
                      'total': {'title': 'Total', 'label': 'NCS', 'y': 'Million scm oe', 'sheet': 'Fig. 5.1', 'cat': 'Tatal',
                                'series': [('Reserves', ['Reserves']), ('Resources in fields', ['Resources in fields']),
                                           ('Resources in discoveries', ['Resources in discoveries']),
                                           ('Undiscovered resources - open areas', ['Undiscovered resources - open']),
                                           ('Undiscovered resources - unopened areas', ['Undiscovered resources - unopened'])]}},
        'Fig 5.21': {'area': ['Licensed'], 'x': '-', 'barWidth': 0.5,
                     'colors': {'Licensed': '#5066b5', 'Awarded': '#92cdf0', 'Relinquished': '#b3b3b3'},
                     'vline': {'at': 2003, 'label': 'APA'}},
        'Fig. 5.22': {'transpose': True, 'stacked': False, 'sumCat': 'Total', 'x': '-',
                      'colors': {'2014-2018': '#00c264', '2019-2023': '#f5c400'}},
        'Fig. 5.23': {'transpose': True, 'stacked': False, 'sumCat': 'Total', 'x': '-',
                      'colors': {'2014-2018': '#00c264', '2019-2023': '#f5c400'}},
        'Fig. 5.24': {'transpose': True, 'stacked': False, 'sumCat': 'Total', 'x': '-',
                      'colors': {'2014-2018': '#00c264', '2019-2023': '#f5c400'}},
        'Fig. 5.26': {'line': ['Accumulated'], 'y2': ['Number of'], 'y2bar': True},
        'Fig. 5.28': {'transpose': True, 'stacked': False, 'skipNull': True, 'x': '-', 'y': 'Million scm oe',
                      'colors': {'1967-1973': '#382ca3', '1974-1983': '#f5c400', '1984-1993': '#00a83b',
                                 '1994-2003': '#3a85d9', '2004-2013': '#8f0080', '2014-2023': '#e8001c'}},
        'Fig. 5.29': {'y2': ['Average annual'], 'y2Title': 'Million scm oe per field'},
        'Fig. 5.30': {'stacked': False},
        'funnrate': {'y2': ['Success rate'], 'pct': ['Success rate'], 'y2Title': 'Technical success rate, %', 'x': 'Period'},
        'Fig. 5.32': {'line': ['Oil'], 'y2': ['Number of'], 'y2bar': True, 'rename': {1: 'Oil price'}},
        'Fig. 6.1': {'y2': ['Accumulated exploration']},
        'Fig. 6.2': {'chart': 'line'},
        'Fig. 6.3': {'stacked': False, 'scale': {'': 1e-3}, 'rename': {0: 'Undiscounted', 1: '7% discount rate'}},
        'Fig. 6.5': {'chart': 'pie', 'pct': True, 'rename': {0: 'Share of present value'}},
        'Fig. 6.6': {'stacked': False, 'pct': True, 'y': 'Share of present value, %'},
        'CO2-utslipp': {'chart': 'pie', 'pct': True, 'rename': {0: 'Share of CO2 emissions'}},
        'CO2-lagring': {'chart': 'area'},
    },
    2022: {
        'Fig. 1.2': {'transpose': True},
        'Fig. 2.7': {'transpose': True},
        'Fig. 2.11': {'transpose': True, 'stacked': False, 'y2': ['Success rate'], 'pct': ['Success rate'],
                      'y2Title': 'Success rate, %', 'y': 'Size of discovery, million scm oe', 'x': 'Period'},
        'Fig. 2.18': {'stacked': True},
        'Fig. 2.19': {'chart': 'line', 'catFrom': 'From Year', 'pct': True, 'y': 'Success rate, %', 'x': 'Period'},
        'Fig. 2.2': {'x': '-'},
        'Fig. 2.21': {'y2': ['Projects'], 'y': 'Million scm oe', 'y2Title': 'Number of projects', 'x': 'Development solution'},
        'Fig. 2.24': {'chart': 'line'},
        'Fig. 2.25': {'y2': ['Number of projects'], 'y': 'Million scm oe', 'y2Title': 'Number of projects', 'x': 'Measure'},
        'Fig. 2.26': {'chart': 'hbar', 'x': 'Field'},
        'Fig. 3.3': {'y2': ['Exploration wells'], 'scale': {'Barents': 1e-6, 'North': 1e-6, 'Norwegian': 1e-6}},
        'Fig. 3.4': {'y2': ['Number of']},
        'Fig. 3.8': {'chart': 'pie', 'pct': True},
        'Fig. 3.15': {'chart': 'line', 'x': 'Projects ranked by unit cost'},
        'Fig. 3.16': {'line': ['Average', 'Factor for reserves at first'], 'x': 'Field'},
        'Fig. 4.1': {'y2': ['Oil price']},
        'Fig. 4.2': {'pct': True, 'y': 'Share of production licences awarded, %'},
        'Fig. 4.3': {'y2': ['Number of companies'], 'y': 'Exploration wells spudded (adjusted for interest)'},
        'Fig. 4.5': {'stacked': False, 'y': 'Number of companies', 'x': '-'},
        'Fig. 4.6': {'y': 'Number of approved development plans'},
        'Fig. 4.7': {'pct': True, 'y': 'Share of production, %'},
        'Fig. 4.8': {'chart': 'hbar', 'y': 'Wildcats (adjusted for interest)', 'x': 'Company type'},
        'Fig. 4.9': {'chart': 'hbar', 'y': 'Million scm oe', 'x': 'Company type'},
        'Fig. 4.11': {'chart': 'hbar', 'y': 'Million scm oe', 'x': 'Company type'},
        'Fig. 5.2': {'chart': 'area'},
    },
}

# Lenker til rapportene på sodir.no.
REPORT_URL = 'https://www.sodir.no/aktuelt/publikasjoner/rapporter/ressursrapporter/'


def match(name, sel):
    return any(name.lower().startswith(p.lower()) for p in sel)


def build_figure(ws, st, wb=None, style=None):
    meta, t = parse_sheet(ws, swap=st.get('swap', False))
    if not t or not t['series'] or st.get('skip'):
        return None
    cats, series = t['cats'], t['series']
    for i, n in st.get('rename', {}).items():
        series[i]['name'] = n
    if st.get('catFrom'):
        frm = next(s for s in series if match(s['name'], [st['catFrom']]))
        cats = [f'{a}–{b}' if a is not None else b for a, b in zip(frm['data'], cats)]
        series = [s for s in series if s is not frm]
    if st.get('transpose'):
        cats, series = [s['name'] for s in series], [
            {'name': str(c), 'data': [s['data'][i] for s in series]} for i, c in enumerate(cats)]
    cats = [CAT_MAP.get(c, c) if isinstance(c, str) else c for c in cats]
    cats = [st.get('catRename', {}).get(c, c) for c in cats]
    # Seriene får også nye navn (etter transpose er de de gamle kategoriene).
    for x in series:
        x['name'] = st.get('catRename', {}).get(x['name'], x['name'])
    if st.get('sumCat'):
        cats = cats + [st['sumCat']]
        for s in series:
            s['data'] = s['data'] + [round(sum(v or 0 for v in s['data']), 4)]
    series = [s for s in series if not match(s['name'], st.get('drop', []))]
    for nm, src, sel in st.get('add', []):
        o = build_figure(wb[src], style.get(src, {}), wb, style)
        idx = {c: i for i, c in enumerate(o['cats'])}
        picked = [s for s in o['series'] if match(s['name'], sel)]
        series.append({'name': nm, 'data': [None if c not in idx or all(s['data'][idx[c]] is None for s in picked)
                                            else round(sum(s['data'][idx[c]] or 0 for s in picked), 4) for c in cats]})
    total = None
    if st.get('total'):
        tt = st['total']
        o = parse_sheet(wb[tt['sheet']])[1]   # rått: summeringsraden er tatt ut av den ferdige figuren
        ci = o['cats'].index(tt['cat'])
        total = {'title': tt['title'], 'label': tt['label'], 'y': tt['y'],
                 'series': [{'name': nm, 'value': round(sum(s['data'][ci] or 0 for s in o['series'] if match(s['name'], sel)), 1),
                             **({'color': st['colors'][nm]} if nm in st.get('colors', {}) else {}),
                             **({'outline': True} if nm in st.get('outline', []) else {})}
                            for nm, sel in tt['series']]}
    for s in series:
        if s['name'] in st.get('colors', {}):
            s['color'] = st['colors'][s['name']]
        if s['name'] in st.get('outline', []):
            s['outline'] = True
    groups = None
    if st.get('split'):
        groups = list(st['split'].values())
        parsed = []
        for i, c in enumerate(cats):
            pre, _, rest = str(c).partition(' - ')
            if rest and pre in st['split']:
                parsed.append((i, st['split'][pre], CAT_MAP.get(rest.strip(), rest.strip())))
        new_cats = list(dict.fromkeys(a for _, _, a in parsed))
        split = []
        for g in groups:
            for k, s in enumerate(series):
                d = [None] * len(new_cats)
                for i, gg, a in parsed:
                    if gg == g:
                        d[new_cats.index(a)] = s['data'][i]
                split.append({'name': s['name'], 'group': g, 'shade': k, 'data': d})
        cats, series = new_cats, split
    chart = st.get('chart', 'bar')
    pct = st.get('pct')
    for s in series:
        f = next((v for k, v in st.get('scale', {}).items() if match(s['name'], [k])), None)
        if pct is True or (pct and match(s['name'], pct)):
            f, s['pct'] = 100, True
        if f:
            s['data'] = [None if v is None else round(v * f, 4) for v in s['data']]
        if match(s['name'], st.get('y2', [])):
            s['axis'] = 'y2'
            if not st.get('y2bar'):
                s['type'] = 'line'
        elif match(s['name'], st.get('line', [])):
            s['type'] = 'line'
        elif match(s['name'], st.get('area', [])):
            s['type'] = 'area'
    # Figurnummeret tas fra arknavnet: Sodir har kopiert ark uten å rette
    # nummeret i arket. Faktabokser har ikke nummer.
    m = re.match(r'^Fig\.?\s*([\d.]+)$', ws.title)
    num_ = m.group(1) if m else None
    hline = None
    if st.get('hline'):
        h = st['hline']
        src = next(s for s in series if s['name'] == h['series'])
        vals = [v for c, v in zip(cats, src['data']) if h['from'] <= c <= h['to'] and v is not None]
        hline = {'from': h['from'], 'to': h['to'], 'value': round(sum(vals) / len(vals), 2), 'label': h['label']}
    if st.get('seriesOrder'):
        rank = {n: i for i, n in enumerate(st['seriesOrder'])}
        series = sorted(series, key=lambda s: rank.get(s['name'], -1))
    if st.get('sortBy'):
        keys = [s for s in series if any(s['name'].startswith(p) for p in st['sortBy'])]
        order = sorted(range(len(cats)), key=lambda i: -sum(s['data'][i] or 0 for s in keys))
        cats = [cats[i] for i in order]
        for s in series:
            s['data'] = [s['data'][i] for i in order]
    fig = {
        'id': ws.title,
        'num': num_,
        'title': st.get('title') or meta.get('caption') or meta.get('caption_no') or ws.title,
        'chart': chart,
        'stacked': st.get('stacked', chart in ('bar', 'hbar', 'area')),
        'x': None if st.get('x') == '-' else st.get('x') or t['catLabel'] or meta.get('x'),
        'y': st.get('y') or meta.get('y'),
        'y2': st.get('y2Title') or (meta.get('y2') if any(s.get('axis') == 'y2' for s in series) else None),
        'source': meta.get('source'),
        'cats': cats,
        'series': series,
        'groups': groups,
        'total': total,
        'vline': st.get('vline'),
        'barWidth': st.get('barWidth'),
        'skipNull': st.get('skipNull'),
        'band': st.get('band'),
        'endLabels': st.get('endLabels'),
        'smooth': st.get('smooth'),
        'waterfall': st.get('waterfall'),
        'yMax': st.get('yMax'),
        'clipLabel': st.get('clipLabel'),
        'hline': hline,
        'fadeFrom': st.get('fadeFrom'),
    }
    return {k: v for k, v in fig.items() if v not in (None, '')}


# Figur 1.1 i 2026-rapporten (totale ressurser) står ikke i bakgrunnsdataene.
# Den bygges fra Sodirs ressursregnskap for året før (egen Excel-fil, toppen
# av arket «Totale ressurser per område»). Lavt (P90) og høyt (P10) estimat for de
# gjenværende ressursene står ikke i noen av filene og er lest av figuren.
OVERVIEW = {
    2026: {'file': 'ressursregnskap-2025.xlsx', 'date': '31.12.2025', 'num': '1.1',
           'range': {'Total': (4.9, 9.0), 'Gas': (2.6, 4.3), 'Liquids': (2.4, 4.5)},
           'expected': {'Total': 7.0, 'Gas': 3.5, 'Liquids': 3.5}},
}
RA_URL = 'https://www.sodir.no/aktuelt/publikasjoner/rapporter/ressursregnskap/'
RA_ROWS = [('Sold and delivered', 'produsert'), ('Reserves', 'reserver'),
           ('Contingent resources in fields', 'betingede ressurser i felt'),
           ('Contingent resources in discoveries', 'betingede ressurser i funn'),
           ('Undiscovered resources', 'uoppdagede')]


def build_overview(year):
    o = OVERVIEW.get(year)
    if not o or not (RAW / o['file']).exists():
        return None
    ws = openpyxl.load_workbook(RAW / o['file'], data_only=True)['Totale ressurser per område']
    rows = {}
    for r in ws.iter_rows(min_row=1, max_row=12, max_col=6, values_only=True):
        a = str(r[0] or '').lower()
        for name, key in RA_ROWS:
            if a.startswith(key) and name not in rows:
                oil, gas, ngl, cond, tot = (num(v) or 0 for v in r[1:6])
                # Mrd. Sm³ o.e.: 1000 Sm³ gass = 1 Sm³ o.e.; væske = olje + 1,9 × NGL (tonn) + kondensat.
                rows[name] = {'Total': tot / 1000, 'Gas': gas / 1000, 'Liquids': (oil + 1.9 * ngl + cond) / 1000}
    assert len(rows) == len(RA_ROWS), rows
    cols = ['Total', 'Gas', 'Liquids']
    classes = [n for n, _ in RA_ROWS[1:]]
    total = sum(rows[n]['Total'] for n, _ in RA_ROWS)
    rd = lambda v: round(v, 3)
    return {
        'id': 'overview', 'num': o['num'], 'chart': 'overview',
        'title': f'Total resources on the Norwegian continental shelf as of {o["date"]}',
        'y': 'Billion Sm³ o.e.', 'x': '', 'stacked': True,
        'source': f'Norwegian Offshore Directorate, resource accounts as of {o["date"]}; '
                  'low (P90) and high (P10) estimates read from the report figure',
        'sourceUrl': RA_URL,
        'cats': cols,
        'series': [{'name': n, 'data': [rd(rows[n][c]) for c in cols]} for n in classes]
                  + [{'name': 'Sold and delivered', 'data': [rd(-rows['Sold and delivered'][c]) for c in cols]}],
        'range': {c: list(o['range'][c]) for c in cols},
        'expected': o['expected'],
        'pie': {'title': f'Total resources: {total:.1f} billion Sm³ o.e.',
                'labels': ['Sold and delivered'] + classes,
                'values': [rd(rows[n]['Total']) for n, _ in RA_ROWS]},
    }


# Figur 1.9 i 2026-rapporten (uoppdagede ressurser per havområde med
# usikkerhetsspenn) står ikke i bakgrunnsdataene. Tallene er tabell 3-1 i
# ressursregnskapet 2025 (nettsiden om uoppdagede ressurser), lagt inn for
# hånd: (P95, forventning, P05) i millioner Sm³ o.e. (gass i mrd. Sm³ = mill. Sm³ o.e.).
UNDISCOVERED = {
    2026: {'num': '1.9', 'date': '31.12.2025',
           'url': 'https://www.sodir.no/aktuelt/publikasjoner/rapporter/ressursregnskap/ressursregnskapet-2025/uoppdagede-ressurser/',
           'rows': [('North Sea', (130, 355, 755), (80, 190, 385), (255, 545, 1011)),
                    ('Norwegian Sea', (105, 355, 785), (150, 390, 810), (280, 745, 1560)),
                    ('Barents Sea South', (130, 445, 955), (205, 620, 1310), (345, 1065, 2300)),
                    ('Barents Sea North', (80, 655, 1815), (90, 470, 1185), (210, 1125, 2940)),
                    ('Barents Sea', (370, 1100, 2390), (450, 1090, 2120), (855, 2190, 4405)),
                    ('Total NCS', (915, 1810, 3145), (935, 1670, 2745), (1935, 3480, 5730))],
           # Panelene i figuren, i samme rekkefølge som i rapporten.
           'panels': ['Barents Sea North', 'Barents Sea South', 'Norwegian Sea', 'North Sea']},
}


def build_undiscovered(year):
    u = UNDISCOVERED.get(year)
    if not u:
        return None
    rows = {r[0]: r for r in u['rows']}
    cols = ['Liquids P95', 'Liquids expected', 'Liquids P05', 'Gas P95', 'Gas expected', 'Gas P05',
            'Total P95', 'Total expected', 'Total P05']
    return {
        'id': 'undiscovered', 'num': u['num'], 'chart': 'uncert',
        'title': 'Distribution of undiscovered liquids and gas in the sea areas, with uncertainty range',
        'y': 'Million Sm³ o.e.', 'x': 'Sea area', 'stacked': False,
        'source': f'Norwegian Offshore Directorate, resource accounts as of {u["date"]}, table 3-1 (undiscovered resources)',
        'sourceUrl': u['url'],
        'cats': [r[0] for r in u['rows']],
        'series': [{'name': c, 'data': [r[1 + k // 3][k % 3] for r in u['rows']]} for k, c in enumerate(cols)],
        'panels': [{'name': n, 'items': [{'name': 'Liquids', 'lo': rows[n][1][0], 'mean': rows[n][1][1], 'hi': rows[n][1][2]},
                                         {'name': 'Gas', 'lo': rows[n][2][0], 'mean': rows[n][2][1], 'hi': rows[n][2][2]}]}
                   for n in u['panels']],
        'lo': 'P95', 'hi': 'P05', 'shape': 'lognormal',
        'note': 'the curve between is a lognormal fit to P95 and P05, so only the end points and the expected value are Sodir\'s numbers; gas in billion Sm³ = million Sm³ o.e.',
    }


# Figur 3.17 i 2026-rapporten (kartlagt ressurspotensial i tette reservoarer)
# har ingen tall, verken i bakgrunnsdataene eller i teksten. Lavt (P90) og
# høyt (P10) estimat er lest av figuren, i millioner Sm³ o.e. (tilstedeværende).
TIGHT = {
    2026: {'num': '3.17', 'items': [('Liquids', 1110, 1580), ('Gas', 615, 1355)]},
}


def build_tight(year):
    t = TIGHT.get(year)
    if not t:
        return None
    return {
        'id': 'tight', 'num': t['num'], 'chart': 'uncert',
        'title': 'Mapped resource potential (resources in place) in tight reservoirs divided into liquids and gas',
        'y': 'Million Sm³ o.e.', 'x': '', 'stacked': False,
        'source': 'Norwegian Offshore Directorate; values read from the report figure',
        'cats': [n for n, _, _ in t['items']],
        'series': [{'name': 'Low estimate (P90)', 'data': [lo for _, lo, _ in t['items']]},
                   {'name': 'High estimate (P10)', 'data': [hi for _, _, hi in t['items']]}],
        'panels': [{'name': '', 'items': [{'name': n, 'lo': lo, 'hi': hi} for n, lo, hi in t['items']]}],
        'lo': 'P90', 'hi': 'P10', 'shape': 'normal', 'itemLabels': True,
        'note': 'the figure has no numbers, so the end points are read from the report figure (about ±10) and the curve between is a normal distribution',
    }


def fig_key(f):
    return tuple(int(x) for x in f['num'].split('.')) if f.get('num') else (999,)


def build():
    reports = []
    for path in sorted(RAW.glob('ressursrapport-*-bakgrunnsdata.xlsx'), reverse=True):
        year = int(re.search(r'(\d{4})', path.name).group(1))
        wb = openpyxl.load_workbook(path, data_only=True)
        style = STYLE.get(year, {})
        figs = []
        for ws in wb.worksheets:
            f = build_figure(ws, style.get(ws.title, {}), wb, style)
            if f:
                figs.append(f)
            else:
                print(f'  {year} {ws.title}: hoppet over (ingen tabell)')
        # Figurer som ikke står i bakgrunnsdataene, satt inn etter figurnummer.
        for extra in (build_overview(year), build_undiscovered(year), build_tight(year)):
            if extra:
                k = next((i for i, f in enumerate(figs) if f.get('num') and fig_key(f) > fig_key(extra)), len(figs))
                figs.insert(k, extra)
        reports.append({'year': year, 'title': f'Resource Report {year}', 'url': REPORT_URL, 'figures': figs})
        print(f'{year}: {len(figs)} figurer')
    OUT.write_text(json.dumps({'reports': reports}, ensure_ascii=False, separators=(',', ':')))
    print(f'Skrev {OUT.relative_to(ROOT)} ({OUT.stat().st_size // 1024} KB)')


def survey(year):
    wb = openpyxl.load_workbook(RAW / f'ressursrapport-{year}-bakgrunnsdata.xlsx', data_only=True)
    for ws in wb.worksheets:
        meta, t = parse_sheet(ws)
        print(f'[{ws.title}] {meta.get("caption", "")[:80]!r}  y={meta.get("y")!r} y2={meta.get("y2")!r}')
        if t:
            print(f'    cats({len(t["cats"])}) {t["catLabel"]!r}: {t["cats"][:5]}…  series: {[(s["name"][:28], next((v for v in s["data"] if v is not None), None)) for s in t["series"]]}')
        else:
            print('    NO TABLE')


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == 'survey':
        for y in sys.argv[2:]:
            print('=====', y)
            survey(int(y))
    else:
        build()
