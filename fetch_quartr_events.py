"""
Resultatkalender til Companies → News: kommende og nylige hendelser
(kvartalsrapporter, kapitalmarkedsdager, generalforsamlinger …) for de
børsnoterte eierne av NCS-selskapene, fra Quartrs REST-API (v3).

    data/quartr_companies.json   (inn, redigeres for hånd: gruppe → Quartr-id-er)
    data/company_events.json     (ut)

Hendelser fra EVENT_PAST_DAYS dager bakover til EVENT_FUTURE_DAYS fram. For
hendelser som har vært, hentes dokumentene (rapport, presentasjon,
transkripsjon …) med lenke til filen. Typenavnene slås opp i /event-types og
/document-types, så filen har lesbare navn i stedet for id-er.

Krever API-nøkkelen i miljøvariabelen QUARTR_API_KEY (repo-secret). Kjøres
daglig av .github/workflows/update-quartr-events.yml:

    pip install requests
    QUARTR_API_KEY=... python fetch_quartr_events.py

Feiler hendelseskallet, avsluttes skriptet med exit 1 uten å skrive noe.
Feiler dokument- eller typeoppslaget, skrives hendelsene uten dem.
"""

import datetime as dt
import json
import os
import re
import sys
import time

import requests

API = 'https://api.quartr.com/public/v3'
DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data')
CONFIG = os.path.join(DATA, 'quartr_companies.json')
OUT = os.path.join(DATA, 'company_events.json')
EVENT_PAST_DAYS = 400
EVENT_FUTURE_DAYS = 400
PAGE = 500
# Quartr tillater 50 kall i sekundet; vi holder oss langt under.
PAUSE = 0.2


# Rene presentasjoner (konferanser, investorpresentasjoner) og medie- og
# Q&A-sendinger som dupliserer resultatpresentasjonen, tas ikke med.
def skip_event(title, parent):
    return parent == 'slides' or bool(re.search(r'\((Media|Q&A)\)\s*$', title))


def slug(s):
    return re.sub(r'[^a-z0-9]+', '_', (s or '').lower()).strip('_')


def https(u):
    if not u:
        return None
    return u if re.match(r'^https?://', u) else 'https://' + u.lstrip('/')


class Quartr:
    def __init__(self, key):
        self.s = requests.Session()
        self.s.headers.update({'x-api-key': key, 'Accept': 'application/json',
                               'User-Agent': 'ncs-insight/1.0'})

    def get(self, path, params):
        for attempt in range(5):
            r = self.s.get(f'{API}{path}', params=params, timeout=60)
            if r.status_code == 429 or r.status_code >= 500:
                time.sleep(2 ** attempt)
                continue
            if r.status_code != 200:
                raise RuntimeError(f'{path}: HTTP {r.status_code}: {r.text[:300]}')
            time.sleep(PAUSE)
            return r.json()
        raise RuntimeError(f'{path}: gave up after retries')

    def all(self, path, params=None):
        """Alle sider fra et listeendepunkt (cursor-paginering)."""
        params = dict(params or {}, limit=PAGE)
        out, cursor = [], 0
        while True:
            d = self.get(path, dict(params, cursor=cursor))
            out += d.get('data') or []
            cursor = (d.get('pagination') or {}).get('nextCursor')
            if cursor is None:
                return out


def type_names(q, path):
    """id → (navn, foreldernavn) fra /event-types eller /document-types."""
    try:
        return {t['id']: (t.get('name') or '', t.get('parent') or '') for t in q.all(path)}
    except Exception as e:   # noqa: BLE001
        print(f'  ! {path}: {e}', file=sys.stderr)
        return {}


def main():
    key = os.environ.get('QUARTR_API_KEY')
    if not key:
        sys.exit('QUARTR_API_KEY is not set')
    cfg = json.load(open(CONFIG, encoding='utf-8'))
    groups = cfg['groups']
    ids = sorted({o['id'] for owners in groups.values() for o in owners})
    names = {o['id']: o['name'] for owners in groups.values() for o in owners}
    q = Quartr(key)

    now = dt.datetime.now(dt.timezone.utc)
    start = (now - dt.timedelta(days=EVENT_PAST_DAYS)).strftime('%Y-%m-%dT00:00:00Z')
    end = (now + dt.timedelta(days=EVENT_FUTURE_DAYS)).strftime('%Y-%m-%dT00:00:00Z')

    # Selskapene, for kontroll av id-ene og lenke til Quartr.
    comp = {}
    try:
        for c in q.all('/companies', {'ids': ','.join(map(str, ids))}):
            comp[c['id']] = c
    except Exception as e:   # noqa: BLE001
        print(f'  ! /companies: {e}', file=sys.stderr)
    for i in ids:
        if comp and i not in comp:
            print(f'  ! company id {i} ({names[i]}) not found in Quartr', file=sys.stderr)
        elif i in comp:
            print(f'  {i}: {names[i]} = {comp[i].get("displayName") or comp[i].get("name")}')

    try:
        events = q.all('/events', {'companyIds': ','.join(map(str, ids)),
                                   'startDate': start, 'endDate': end, 'sortBy': 'date'})
    except Exception as e:   # noqa: BLE001
        sys.exit(f'/events failed: {e}')
    print(f'{len(events)} events')
    if not events:
        sys.exit('no events returned; keeping the existing file')

    etypes = type_names(q, '/event-types')
    dtypes = type_names(q, '/document-types')

    # Dokumentene til hendelsene som har vært, i bolker.
    docs = {}
    past = [e['id'] for e in events if e['date'] <= now.strftime('%Y-%m-%dT%H:%M:%SZ')]
    try:
        for k in range(0, len(past), 100):
            for d in q.all('/documents', {'eventIds': ','.join(map(str, past[k:k + 100]))}):
                n, p = dtypes.get(d.get('typeId'), ('', ''))
                label = n or p or 'Document'
                url = https(d.get('fileUrl'))
                if d.get('eventId') and url:
                    docs.setdefault(d['eventId'], []).append({'type': slug(label), 'label': label, 'url': url})
    except Exception as e:   # noqa: BLE001
        print(f'  ! /documents: {e}', file=sys.stderr)
    print(f'documents for {len(docs)} of {len(past)} past events')

    out = {}
    for e in sorted(events, key=lambda x: (x['date'], x['id'])):
        n, p = etypes.get(e.get('typeId'), ('', ''))
        if skip_event(e.get('title') or '', slug(p)):
            continue
        c = comp.get(e['companyId'], {})
        entry = out.setdefault(str(e['companyId']), {
            'name': names.get(e['companyId']) or c.get('displayName') or c.get('name'),
            'url': https(c.get('backlinkUrl')), 'events': []})
        entry['events'].append({
            'id': e['id'], 'title': e.get('title'), 'date': e['date'],
            'confirmed': bool(e.get('confirmed')),
            'type': slug(n), 'parent': slug(p), 'typeName': n,
            'fiscalYear': e.get('fiscalYear'), 'fiscalPeriod': e.get('fiscalPeriod'),
            'url': https(e.get('backlinkUrl')),
            'docs': docs.get(e['id'], []),
        })

    doc = {'updated': now.strftime('%Y-%m-%dT%H:%M:%SZ'),
           'source': 'Quartr API (events and documents)',
           'groups': groups, 'companies': out}
    # Skriv bare når innholdet (utenom tidsstempelet) er endret.
    if os.path.exists(OUT):
        old = json.load(open(OUT, encoding='utf-8'))
        if {**old, 'updated': None} == {**doc, 'updated': None}:
            print('unchanged')
            return
    with open(OUT, 'w', encoding='utf-8') as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
        f.write('\n')
    print(f'wrote {OUT}: {sum(len(c["events"]) for c in out.values())} events, {len(out)} companies')


if __name__ == '__main__':
    main()
