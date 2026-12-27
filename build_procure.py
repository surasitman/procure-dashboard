"""สรุประยะเวลาจัดซื้อจัดจ้างจาก Procure/*.xlsx (PB2_purchase_tracking) เป็น data/purchase.json
ไฟล์ใหญ่มาก จึงอ่าน XML ทีละก้อน และข้ามเมื่อไฟล์ต้นทางกับสคริปต์นี้ไม่เปลี่ยน"""
import hashlib, html, json, re, zipfile
from collections import Counter
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; ROOT = HERE.parent; OUT = HERE / 'data/purchase.json'; NC = 58
STEPS = dict(appr='วันที่อนุมัติ PR', ask='วันที่รายงานขอซื้อ/จ้าง/เช่า', res='วันที่รายงานผลการพิจารณาและขออนุมัติสั่งซื้อ', win='วันที่ประกาศผลผู้ชนะ', pd='วันที่อนุมัติ PD',
             po='วันที่ PO', rec='วันที่รับสินค้า', acc='วันที่ตรวจรับ', bill='วันที่วางบิล', kv='วันที่ตั้งหนี้', pay='วันที่จ่าย', trf='วันที่ประมาณโอนเงิน')

def col(i): return (chr(64 + i // 26) if i >= 26 else '') + chr(65 + i % 26)
def scan(path):                                         # ตารางเลขดัชนีข้อความ 58 คอลัมน์ + รายการข้อความ
    z = zipfile.ZipFile(path); s = z.read('xl/sharedStrings.xml').decode()
    text = [html.unescape(''.join(re.findall(r'<t[^>]*>([^<]*)</t>', x))) for x in re.findall(r'<si>(.*?)</si>|<si/>', s, re.S)]; del s
    ix = {col(i).encode(): i for i in range(NC)}; cell = re.compile(rb'<c r="([A-Z]+)(\d+)"[^>]*? t="s"[^>]*><v>(\d+)</v>')
    with z.open('xl/worksheets/sheet1.xml') as f:
        buf = f.read(1 << 25); n = int(re.search(rb'<dimension ref="A1:[A-Z]+(\d+)"', buf)[1]); a = np.full((n, NC), text.index(''), dtype=np.int32)
        while buf:
            e = buf.rfind(b'</row>'); m = [x for x in cell.findall(buf[:e]) if x[0] in ix] if e > 0 else []
            if m: a[np.fromiter((int(x[1]) for x in m), np.int32) - 1, np.fromiter((ix[x[0]] for x in m), np.int32)] = np.fromiter((int(x[2]) for x in m), np.int32)
            more = f.read(1 << 25)
            if not more: break
            buf = buf[e + 6:] + more if e > 0 else buf + more
    return a, text

D = lambda s: s == '' or bool(re.fullmatch(r'\d\d\.\d\d\.\d{1,4}', s))
def C(p): return lambda s: s == '' or bool(re.fullmatch(p, s))
FRONT = {11: C(r'PD\d{8}'), 12: D, 13: D, 14: D, 15: D, 18: C(r'PO\d{8}'), 19: D, 20: D, 21: D}
TAIL = {38: C(r'WA\d{8}.*'), 39: D, 40: D, 41: D, 42: C(r'BL\d{8}.*'), 43: D, 44: C(r'KV\d{8}.*'), 45: D, 47: C(r'PV\d{8}.*'), 48: D, 49: C('transfer|cheque'), 51: C('true|false'), 52: D}
def at(f, i): return f[i] if 0 <= i < len(f) else ''
def valid(f, o, p): return all(t(at(f, i + o)) for i, t in p.items())
def realign(f, imp):                                    # คอลัมน์เลื่อนเพราะมีจุลภาคในข้อความ: จัดส่วนหน้าตามเลข PD/PO และส่วนท้ายตามวันที่นำข้อมูลเข้า
    ks = [k for k in range(9) if valid(f, k, FRONT) and (re.fullmatch(r'PD\d{8}', at(f, 11 + k)) or re.fullmatch(r'PO\d{8}', at(f, 18 + k)))] or ([0] if valid(f, 0, FRONT) else [])
    es = [i for i, s in enumerate(f) if i >= 30 and len(s) >= 7 and imp.startswith(s) and valid(f, i - 53, TAIL)]
    if not ks or not es: return None
    k, o = ks[0], es[-1] - 53
    return f[:7] + [at(f, i + k) for i in range(7, 25)] + [''] * 5 + [at(f, i + o) for i in range(30, NC)]

def load(path):
    a, text = scan(path); head = [text[i] for i in a[0]]; a = a[1:]; T = np.array(text, dtype=object)
    isd = np.array([bool(re.fullmatch(r'\d\d\.\d\d\.\d{4}', s)) for s in text])
    centre = {s for s, n in Counter(T[a[isd[a[:, 1]], 0]]).items() if n > 1000}      # แถวที่ขึ้นต้นด้วยรหัสศูนย์ + วันที่ PR = เริ่มรายการใหม่
    st = np.array([s in centre for s in text])[a[:, 0]] & isd[a[:, 1]]
    imp = Counter(T[a[st, 53]]).most_common(1)[0][0]; good = st & (T[a[:, 53]] == imp)
    begin = np.flatnonzero(st); end = np.append(begin[1:], len(a)); bad = ~good[begin]; fixed = []; lost = 0
    def cells(i):
        r = [text[j] for j in a[i]]
        while len(r) > 1 and r[-1] == '': r.pop()
        return r
    for s, e in zip(begin[bad], end[bad]):               # ข้อความหลายบรรทัดทำให้รายการแตกเป็นหลายแถว -> ต่อกลับ
        f = cells(s)
        for i in range(s + 1, e): x = cells(i); f[-1] += '\n' + x[0]; f += x[1:]
        g = (f + [''] * NC)[:NC] if at(f, 53) == imp else realign(f, imp)
        if g: fixed.append(g)
        else: lost += 1
    x = pd.DataFrame(np.vstack([T[a[good]], np.array(fixed, dtype=object)]), columns=head)
    return x, dict(records=int(st.sum()), fixed=len(fixed), lost=lost, imported=imp)

def dates(s):
    p = s.str.extract(r'^(\d\d)\.(\d\d)\.(\d{4})$').astype(float); y = p[2] - 543; y = y.where(y < 2400, y - 543)   # บางแถวบวก 543 ซ้ำสองครั้ง
    d = pd.to_datetime(dict(year=y, month=p[1], day=p[0]), errors='coerce'); return d.where(d.dt.year.between(2017, 2035))

def summarize(x, known, refs):
    P = 'เลขที่ PR'; x = x[x['สถานะ PO'] != 'Cancelled'].copy(); x['amt'] = pd.to_numeric(x['ยอดเงิน (บาท)'].str.replace(',', ''), errors='coerce')
    for c in ['วันที่ PR', *STEPS.values()]: x[c] = dates(x[c])
    m = x['วิธีการจัดหา'].str.replace('เกินหนึ่งแสนบาท', '').str.replace('ปรึษา', 'ปรึกษา').str.strip(); full = [k for k, n in m.value_counts().items() if k and (n > 100 or k.endswith((')', 'ทั่วไป', 'คัดเลือก', 'เจาะจง'))) and k != 'การประกาศเชิญชวนทั่วไป']
    def method(s):                                       # ข้อความที่ถูกตัดท้าย -> ชื่อเต็มเมื่อมีได้ชื่อเดียว
        if s in full: return s
        c = [k for k in full if s and k.startswith(s)]; return c[0] if len(c) == 1 else ''
    x['m'] = m.map({s: method(s) for s in m.unique()})
    # ยอดต่อ PR: แถวที่ไม่มี PO = หนึ่งแถวต่อรายการ ; แถวที่มี PO ซ้ำตามงวดตรวจรับ/จ่าย จึงนับรายการละครั้ง
    np_ = x['เลขที่ PO'] == ''; a = x[np_].groupby(P).amt.sum(); b = x[~np_].drop_duplicates([P, 'เลขที่ PO', 'ลำดับที่', 'amt']).groupby(P).amt.sum()
    a = b.reindex(b.index.union(a.index)).fillna(a)       # PR ที่ออก PO แล้วใช้ยอดจากแถว PO
    g = x.groupby(P); d = g[['วันที่ PR', *STEPS.values()]].min()   # หลายงวด/หลาย PO: ใช้ครั้งแรกของแต่ละขั้น
    mm = x[x.m != ''].groupby([P, 'm']).size().reset_index(name='n').sort_values(['n', 'm']).drop_duplicates(P, keep='last').set_index(P).m
    d['amt'] = a; d['typ'] = mm; d['typ'] = d.typ.fillna('ไม่ระบุวิธี'); d['scope'] = g['ศูนย์'].first()
    # ตั้งแต่ปี 2569 ระบบบันทึกทุกศูนย์เป็น 'สก.' -> ระบุ MTEC จากโครงการในไฟล์ Project, ศูนย์เดิมของรหัสงบ หรือเลข PR ใน RPS
    code = g['รหัสงบประมาณ'].first(); late = d['วันที่ PR'] >= '2025-10-01'; seen = pd.crosstab(code[~late], d.scope[~late]).idxmax(axis=1); prior = code.map(seen)
    mtec = code.isin(known) | (prior == 'ศว.') | (prior.isna() & d.index.isin(refs))
    d['scope'] = np.where(late, np.where(mtec, 'ศว. (MTEC)', 'ทุกศูนย์อื่นรวมกัน (ปี 2569 เป็นต้นไป)'), d.scope.replace('ศว.', 'ศว. (MTEC)'))
    d['by'] = g['จนท.พัสดุผู้ดำเนินการ'].first().str.replace(r'^(นางสาว|นาง|นาย)\s*', '', regex=True).str.replace(r'\s+', ' ', regex=True).str.strip().replace('', 'ไม่ระบุ')
    d = d[d['วันที่ PR'].notna()]; t0 = d['วันที่ PR']; d['fy'] = (t0.dt.year + 543 + (t0.dt.month >= 10)).astype(str)
    d['band'] = np.select([d.amt.isna() | (d.amt <= 0), d.amt < 1e5, d.amt < 5e5, d.amt < 4e6], ['ไม่ระบุวงเงิน', 'ต่ำกว่า 1 แสน', '1 แสน ถึงต่ำกว่า 5 แสน', '5 แสน ถึงต่ำกว่า 4 ล้าน'], 'ตั้งแต่ 4 ล้าน')
    G = ['fy', 'typ', 'scope', 'by', 'band']; o = d.groupby(G).size().rename('all').to_frame()
    for k, c in STEPS.items():
        z = d[d[c].notna()].copy(); z['neg'] = z[c] < z['วันที่ PR']
        z['v'] = np.busday_count(z['วันที่ PR'].values.astype('M8[D]'), z[c].values.astype('M8[D]')); z['v'] = z.v.where(~z.neg)
        q = z.groupby(G).agg(n=('v', 'count'), s=('v', 'sum'), a=('v', 'min'), b=('v', 'max'), neg=('neg', 'sum'))
        o[k] = pd.Series([f'{r.n}|{r.s:.0f}|{r.a:.0f}|{r.b:.0f}|{r.neg}' if r.n else f'0|0|||{r.neg}' for r in q.itertuples()], index=q.index, dtype=object)
    rows = [{k: v for k, v in r.items() if isinstance(v, (str, int))} for r in o.reset_index().to_dict('records')]
    return rows, d

def run(known, refs):
    src = max((p for p in (ROOT / 'Procure').glob('*.xlsx') if not p.name.startswith('~')), key=lambda p: p.stat().st_mtime); me = Path(__file__).read_text(encoding='utf-8')
    key = f'{src.name} {src.stat().st_size} {int(src.stat().st_mtime)} {hashlib.md5(repr((sorted(known), sorted(refs))).encode()).hexdigest()[:8]}'
    if OUT.exists():
        m = {i['label']: i['value'] for i in json.loads(OUT.read_text(encoding='utf-8'))['meta']}
        if m.get('ไฟล์ต้นทาง') == f'Procure/{key}' and m.get('build_procure.py') == me: return 'purchase ไม่เปลี่ยน'
    x, info = load(src); rows, d = summarize(x, known, refs); print('purchase', info, 'PR', len(d))
    meta = [dict(label='build_procure.py', value=me, type='code', lang='python'), dict(label='ไฟล์ต้นทาง', value=f'Procure/{key}'), dict(label='การซ่อมแถว', value=json.dumps(info, ensure_ascii=False))]
    OUT.write_text(json.dumps(dict(rows=rows, meta=meta), ensure_ascii=False, allow_nan=False), encoding='utf-8')
    return f'purchase {len(rows)}'
