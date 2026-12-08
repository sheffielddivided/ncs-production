#!/usr/bin/env python3
"""Midlertidig prøve: henter SEs konsesjons-, felt- og reservefiler (portalen
eller Wayback Machine) og skriver innholdet i loggen, så leseren kan skrives
etter de faktiske filene. Skriver ingenting til repoet."""
import csv, io, json, os, sys, zipfile
sys.path.insert(0, os.getcwd())
import fetch_argentina_se as SE

SE.CACHE = '.argentina-se-cache'
os.makedirs(SE.CACHE, exist_ok=True)
CAT = json.load(open('data/argentina_se_catalog.json', encoding='utf-8'))['datasets']
WANT = ['energia-produccion-hidrocarburos---concesiones-explotacion', 'energia-produccion-hidrocarburos---yacimientos',
        'energia-exploracion-hidrocarburos---permisos-exploracion', 'energia-reservas-petroleo-gas']


def show_csv(data, name):
    text = data.decode('utf-8-sig', errors='replace')
    first = text.split('\n', 1)[0]
    rd = csv.reader(io.StringIO(text), delimiter=';' if first.count(';') > first.count(',') else ',')
    rows = [r for _, r in zip(range(4), rd)]
    n = text.count('\n')
    print(f'      CSV {name}: ~{n} rader, kolonner: {rows[0] if rows else []}')
    for r in rows[1:]:
        print('        ', [c if len(c) < 80 else c[:60] + f'…(+{len(c) - 60})' for c in r])


def show_xls(data, name):
    try:
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        for ws in wb.worksheets[:6]:
            rows = list(ws.iter_rows(values_only=True))
            print(f'      ark «{ws.title}» {len(rows)}×{ws.max_column}')
            for r in rows[:9]:
                print('        ', [str(c)[:30] if c is not None else '' for c in r])
            print('         …')
            for r in rows[-6:]:
                print('        ', [str(c)[:30] if c is not None else '' for c in r])
    except Exception as e:  # noqa: BLE001
        try:
            import xlrd
            wb = xlrd.open_workbook(file_contents=data)
            for sh in wb.sheets()[:6]:
                print(f'      ark «{sh.name}» {sh.nrows}×{sh.ncols} (xls)')
                for k in list(range(min(9, sh.nrows))) + list(range(max(9, sh.nrows - 6), sh.nrows)):
                    print('        ', [str(c)[:30] for c in sh.row_values(k)])
        except Exception as e2:  # noqa: BLE001
            print(f'      kunne ikke lese regneark {name}: {e} / {e2}')


def show_zip(path):
    z = zipfile.ZipFile(path)
    for i in z.infolist()[:40]:
        print(f'    - {i.filename} ({i.file_size:,} B)')
    for i in z.infolist():
        n = i.filename.lower()
        if n.endswith('.csv') or n.endswith('.txt'):
            show_csv(z.read(i)[:3_000_000], i.filename)
        elif n.endswith('.xlsx') or n.endswith('.xls'):
            show_xls(z.read(i), i.filename)
        elif n.endswith('.dbf'):
            try:
                import shapefile
                base = i.filename[:-4]
                names = {x.lower(): x for x in z.namelist()}
                shp = shapefile.Reader(shp=io.BytesIO(z.read(names[(base + '.shp').lower()])), dbf=io.BytesIO(z.read(i)),
                                       shx=io.BytesIO(z.read(names[(base + '.shx').lower()])) if (base + '.shx').lower() in names else None)
                print(f'      SHP {base}: {len(shp)} former, type {shp.shapeTypeName}, bbox {[round(v, 3) for v in shp.bbox]}')
                print('        felter:', [f[0] for f in shp.fields[1:]])
                for rec in shp.records()[:3]:
                    print('        ', [str(v)[:40] for v in rec])
                prj = names.get((base + '.prj').lower())
                if prj:
                    print('        prj:', z.read(prj)[:200].decode('latin-1'))
            except Exception as e:  # noqa: BLE001
                print(f'      kunne ikke lese shapefil {i.filename}: {e}')


def extra_reserves():
    caps = SE.wayback_prefix('http://www.energia.gob.ar/contenidos/archivos/Reorganizacion/informacion_del_mercado/mercado_hidrocarburos/informacion_estadistica/reservas/')
    last = {}
    for t, n, o in caps:
        if n > 20000:
            nm = o.rsplit('/', 1)[-1]
            last[nm] = max(t[:8], last.get(nm, ''))
    print('Reservefiler i arkivet (navn, nyeste kopi):')
    for nm, t in sorted(last.items()):
        print('   ', nm, t)
    for t, n, o in sorted(caps, reverse=True):
        if o.endswith('reservas_al_31-12-2025.zip') and n > 20000:
            r = {'url': 'http://' + o.split('://', 1)[1], 'name': '2025', '_wayback': (t, f'{SE.WAYBACK}/web/{t}id_/{o}')}
            print('   2025:', SE.download(r, 'Reservas 2025', always_check=False))
            break


def main():
    portal = SE.reachable('http://datos.energia.gob.ar/dataset')
    SE.USE_WAYBACK = not portal
    print('Portalen svarer' if portal else 'Portalen svarer ikke; bruker Wayback Machine')
    extra_reserves()
    for p in CAT:
        if p['name'] not in WANT:
            continue
        print(f'\n## {p["name"]}')
        res = p['resources']
        if p['name'].endswith('reservas-petroleo-gas'):
            res = [r for r in res if r['format'] == 'ZIP']
        for r in res:
            if r['format'] not in ('CSV', 'SHP', 'ZIP'):
                continue
            r2 = {'url': r['url'], 'name': r['name'], 'last_modified': r.get('modified')}
            path = SE.download(r2, f'{r["format"]} {r["name"][:60]}', always_check=False)
            if not path:
                print('    ingen kopi')
                continue
            print(f'    fil {path} ({os.path.getsize(path):,} B), arkivert {SE.wb_date(r2)}')
            with open(path, 'rb') as fh:
                head = fh.read(4)
            if head[:2] == b'PK':
                show_zip(path)
            else:
                show_csv(open(path, 'rb').read(3_000_000), r['name'])


if __name__ == '__main__':
    main()
