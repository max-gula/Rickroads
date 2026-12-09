# Builds places/: Greater Melbourne businesses from Overture Maps (CDLA-Permissive-2.0), split into 0.1-degree squares.
import json, math, os, sys, subprocess, datetime, collections
import pyarrow.parquet as pq
BBOX = (144.30, -38.55, 145.70, -37.35)      # west, south, east, north
src = 'mel.parquet'
if not os.path.exists(src):
    subprocess.run(['overturemaps', 'download', '--bbox=' + ','.join(map(str, BBOX)), '-f', 'geoparquet', '--type=place', '-o', src], check=True)
# suburbs: many businesses are tagged just "Melbourne"; give those the nearest suburb instead
import numpy as np
if not os.path.exists('div.parquet'):
    subprocess.run(['overturemaps', 'download', '--bbox=' + ','.join(map(str, BBOX)), '-f', 'geoparquet', '--type=division', '-o', 'div.parquet'], check=True)
dv = pq.read_table('div.parquet').to_pylist()
subs = [((r.get('names') or {}).get('primary'), (r.get('bbox') or {}).get('ymin'), (r.get('bbox') or {}).get('xmin')) for r in dv if r.get('subtype') in ('locality', 'neighborhood', 'macrohood')]
subs = [x for x in subs if x[0] and x[1] is not None and x[0].lower() != 'melbourne']
print('suburbs', len(subs), subs[:5])
SLAT = np.array([x[1] for x in subs]); SLNG = np.array([x[2] for x in subs]); SNAME = [x[0] for x in subs]
def suburb(lat, lng):
    if not len(SLAT): return None
    d = (SLAT - lat) ** 2 + ((SLNG - lng) * math.cos(math.radians(lat))) ** 2
    i = int(np.argmin(d)); return SNAME[i] if d[i] < (4 / 111) ** 2 else None
CBD = (-37.8136, 144.9631)
t = pq.read_table(src); cols = t.column_names; print('columns', cols)
rows = t.to_pylist(); print('rows', len(rows))
def g(d, *ks):
    for k in ks:
        if not isinstance(d, dict): return None
        d = d.get(k)
    return d
cells = collections.defaultdict(list); cats = collections.defaultdict(dict); kept = 0; closed = 0
for r in rows:
    name = (g(r, 'names', 'primary') or '').strip()
    if not name: continue
    if (r.get('operating_status') or 'open') != 'open': closed += 1; continue
    conf = r.get('confidence') or 0
    if conf < .3: continue
    b = r.get('bbox') or {}; lon = b.get('xmin'); lat = b.get('ymin')
    if lon is None or lat is None: continue
    cat = r.get('basic_category') or g(r, 'categories', 'primary') or ''
    cat = cat.replace('_', ' ')
    ad = (r.get('addresses') or [None])[0] or {}
    loc = (ad.get('locality') or '').strip()
    if (not loc or loc.lower() in ('melbourne', 'melbourne vic', 'victoria')) and math.hypot(lat - CBD[0], (lon - CBD[1]) * .79) > .03:
        loc = suburb(lat, lon) or loc
    addr = ', '.join(x for x in [(ad.get('freeform') or '').strip(), loc] if x)
    key = f'{math.floor(lat * 10)}_{math.floor(lon * 10)}'
    ct = cats[key]; ci = ct.setdefault(cat, len(ct))
    cells[key].append([name, ci, round(lat, 5), round(lon, 5), addr, round(conf, 2)])
    kept += 1
os.makedirs('places/c', exist_ok=True)
for f in os.listdir('places/c'): os.remove('places/c/' + f)
idx = {}
for key, ps in cells.items():
    ps.sort(key=lambda p: -p[5])
    json.dump({'c': list(cats[key]), 'p': [p[:5] for p in ps]}, open(f'places/c/{key}.json', 'w'), separators=(',', ':'), ensure_ascii=False)
    idx[key] = len(ps)
rel = os.environ.get('OVERTURE_RELEASE', '')
json.dump({'v': datetime.date.today().isoformat(), 'release': rel, 'cell': .1, 'bbox': BBOX, 'n': kept, 'cells': idx,
           'license': 'Overture Maps Foundation places data, CDLA-Permissive-2.0 / Apache-2.0'}, open('places/index.json', 'w'), separators=(',', ':'))
sizes = sorted(((os.path.getsize(f'places/c/{k}.json'), k) for k in idx), reverse=True)
print('kept', kept, 'closed', closed, 'cells', len(idx), 'total MB', round(sum(s for s, _ in sizes) / 1e6, 1), 'largest', sizes[:5])
for key, ps in cells.items():
    for p in ps:
        if 'bodyw' in p[0].lower(): print('found', key, p)
