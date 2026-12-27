"""สร้างข้อมูล Dashboard เร่งรัดการจัดซื้อจัดจ้าง จากโฟลเดอร์ Project / RPS / PR
วิธีใช้: วางไฟล์ใหม่ทับในโฟลเดอร์เดิม แล้วรัน  python dashboard/build_data.py"""
import io, json, re, warnings
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np, pandas as pd
warnings.filterwarnings('ignore')
ROOT = Path(__file__).resolve().parent.parent
FY = 2570
MONTHS = ['ต.ค.', 'พ.ย.', 'ธ.ค.', 'ม.ค.', 'ก.พ.', 'มี.ค.', 'เม.ย.', 'พ.ค.', 'มิ.ย.', 'ก.ค.', 'ส.ค.', 'ก.ย.']
# หมวดในแผนที่ถือว่าต้องผ่านการจัดซื้อจัดจ้าง (ไม่รวมเงินเดือน NCR เดินทาง ค่าตอบแทน ค่าบริหารโครงการ ฯลฯ)
PROC = ('ค่าวัสดุ', 'การจัดหาครุภัณฑ์', 'ค่าวิเคราะห์และทดสอบ', 'ค่าเช่าอุปกรณ์', 'การจัดกิจกรรม เผยแพร่',
        'การจัดทำรายงาน', 'ค่าวารสาร', 'การซ่อมแซม', 'การบริหารจัดการ อาคาร', 'การก่อสร้าง')
LIVE = ['Accepted', 'Approval', 'Paid/transfer', 'Wait for Approval']   # ไม่นับที่ยกเลิก/ไม่อนุมัติ
BUY = 'ซื้อ|จ้าง|วัสดุ|วิเคราะห์|ทดสอบ|เช่า|ซ่อม|อุปกรณ์'

def read(job):
    path, sheet, header = job
    data = io.BytesIO(Path(path).read_bytes())          # .xls ของ RPS เป็นไฟล์ xlsx จริง
    return pd.read_excel(data, sheet_name=sheet, header=header, engine='openpyxl')

def code(s):                                            # P2651994, P-26-51994, p2651994] -> P2651994
    e = s.astype(str).str.upper().str.extract(r'P-?(\d{2})-?(\d{5})')
    return 'P' + e[0] + e[1]

def thai_date(s):
    a = s.astype(str).str.extract(r'(\d{1,2})/(\d{1,2})/(\d{4})').astype(float)
    y = a[2].where(a[2] < 2400, a[2] - 543)
    return pd.to_datetime(dict(year=y, month=a[1], day=a[0]), errors='coerce')

def clean(s): return s.astype(str).str.replace(r'_x000D_|\s+', ' ', regex=True).str.strip()
def iso(s): return s.dt.strftime('%Y-%m-%d').where(s.notna(), None)
def wd(a, b):                                           # วันทำการ จ.-ศ. (ยังไม่หักวันหยุดราชการ)
    return [None if pd.isna(x) or pd.isna(y) else int(np.busday_count(x.date(), y.date())) for x, y in zip(a, b)]

STEP = dict(ack='วันที่ตอบรับงาน', doc='วันที่ได้รับเอกสารครบถ้วน', rps='วันที่ RPS ดำเนินการ', po='วันที่พัสดุส่งออก PO', done='วันที่งานเสร็จสิ้น')
def rps_time(raw):
    """ระยะเวลา RPS นับวันทำการจากวันที่กรอกเข้าระบบถึงแต่ละวันที่ สรุปเป็นจำนวน/ผลรวม/ต่ำสุด/สูงสุด ต่อ ปี x บริการ x ประเภท x ผู้ดำเนินการ x วงเงิน"""
    d = pd.concat([x.assign(fy=str(y)) for y, x in raw.items()], ignore_index=True)
    d = d[d['รหัสงาน'].notna() & d['รายการ'].notna()].reset_index(drop=True)
    text = lambda c: clean(d[c].fillna('ไม่ระบุ')).replace('', 'ไม่ระบุ')
    a = d['จำนวนเงิน'].astype(str).str.replace(r',|บาท|\s', '', regex=True).where(~d['จำนวนเงิน'].astype(str).str.contains(r'\d\s+,'))
    a = pd.to_numeric(a, errors='coerce')
    b = pd.DataFrame(dict(fy=d.fy, svc=text('ประเภทการบริการ').str.split(' : ').str[0], typ=text('ประเภท'), by=text('ผู้ดำเนินการ'),
        band=np.select([a.isna() | (a <= 0), a < 1e5, a < 5e5, a < 4e6], ['ไม่ระบุวงเงิน', 'ต่ำกว่า 1 แสน', '1 แสน ถึงต่ำกว่า 5 แสน', '5 แสน ถึงต่ำกว่า 4 ล้าน'], 'ตั้งแต่ 4 ล้าน')))
    return spans(b, thai_date(d['วันที่กรอกเข้าระบบ']), {k: thai_date(d[c]) for k, c in STEP.items()})

def spans(b, t0, steps):                                # สรุปวันทำการจาก t0 ถึงแต่ละขั้น ตามทุกคอลัมน์ใน b
    G = list(b.columns)
    out = [b.groupby(G).size().rename('n').reset_index().assign(k='all')]
    for k, t in steps.items():
        ok = t0.notna() & t.notna(); z = b[ok].copy()
        z['v'] = np.busday_count(t0[ok].values.astype('M8[D]'), t[ok].values.astype('M8[D]')); z['neg'] = t[ok] < t0[ok]
        z['v'] = z.v.where(~z.neg)                       # วันที่ก่อนวันกรอก = กรอกย้อนหลัง ไม่นำมาคิดเวลา
        g = z.groupby(G).agg(n=('v', 'count'), sum=('v', 'sum'), min=('v', 'min'), max=('v', 'max'), neg=('neg', 'sum')).reset_index()
        out.append(g.assign(k=k))
    o = pd.concat(out, ignore_index=True)
    return o.astype(object).where(o.notna(), None).to_dict('records')

def pr_time(q, pairs, r):
    """ระยะเวลาจากวันที่ขอ PR ถึงวันอนุมัติ และถึงวันที่ RPS รับ/ทำเบิก EX ของ PR นั้นเสร็จ (ไฟล์ PR ไม่มีวันที่ PO ตรวจรับ หรือโอนเงิน)"""
    ex = r[(r.kind == 'EX') & r.ref.notna()].groupby('ref').agg(ex0=('t0', 'min'), ex1=('t1', 'max'))
    e = pairs.dropna().drop_duplicates().join(ex, on='ex').groupby('pr').agg(ex0=('ex0', 'min'), ex1=('ex1', 'max'))
    d = q[q.st.isin(LIVE)].join(e, on='pr').reset_index(drop=True)
    b = pd.DataFrame(dict(fy=d.fy.astype(str), typ=d.type, doc=d.doc, scope=np.where(d.mtec, 'MTEC', 'หน่วยงานอื่นใน สวทช.'), by=d.rec,
        band=np.select([d.amt.isna() | (d.amt <= 0), d.amt < 1e5, d.amt < 5e5, d.amt < 4e6], ['ไม่ระบุวงเงิน', 'ต่ำกว่า 1 แสน', '1 แสน ถึงต่ำกว่า 5 แสน', '5 แสน ถึงต่ำกว่า 4 ล้าน'], 'ตั้งแต่ 4 ล้าน')))
    return spans(b, d.req, dict(appr=d.appr, ex0=d.ex0, ex1=d.ex1))

def main():
    P, R, Q = ROOT / 'Project', ROOT / 'RPS', ROOT / 'PR'
    jobs = [(P / 'ProjectExpensePlan.xlsx', 0, 0), (P / 'Project.xlsx', 'Project_master', 0), (P / 'Project.xlsx', 'project_strategic_plan', 0)]
    jobs += [(R / f'{y}.xls', 0, 1) for y in (FY - 2, FY - 1, FY)] + [(Q / f'{y}.xlsx', 0, None) for y in (FY - 1, FY)]
    old = [y for y in sorted(int(f.stem) for f in R.glob('[0-9][0-9][0-9][0-9].xls')) if y < FY - 2]   # ปีเก่า ใช้เฉพาะแท็บวิเคราะห์ RPS
    jobs += [(R / f'{y}.xls', 0, 1) for y in old]
    with ProcessPoolExecutor(4) as ex: plan, master, strat, *rest = ex.map(read, jobs)
    rps_raw, pr_raw = rest[:3], rest[3:5]
    rpst = rps_time(dict(zip(old + [FY - 2, FY - 1, FY], rest[5:] + rps_raw)))
    asof = pd.to_datetime(pr_raw[-1].iloc[1, 37]).normalize()
    fm = (asof.month - 10) % 12 + 1                      # เดือนที่เท่าไรของปีงบ (ต.ค. = 1)

    # ---------- ต้นน้ำ
    master = master.drop_duplicates('project_sap_code').set_index('project_sap_code')
    known = set(plan.project_sap_code) | set(master.index)
    det = plan.expense_detail_v2.astype(str)
    plan['sys'] = det.str.contains('ข้อมูลจริงจาก PABI|ข้อมูลตั้งต้นตามระบบ|ปรับปรุงข้อมูลตามระบบ')
    plan['actual'] = det.str.contains('ข้อมูลจริงจาก PABI')
    f = plan[(plan.expense_fiscal_year_v2 == FY - 543) & (plan.expense_type == 'in cash')].copy()
    g = f.activity_group.astype(str).str.strip()
    f['proc'] = g.str.startswith(PROC) | (g == 'ค่าจ้าง')     # 'ค่าจ้าง NCR' ไม่นับ
    f['m'] = f.expense_period_v2.astype(int); f['amt'] = f.expense_money_v2
    cash = f[~f.sys]; pp = cash[cash.proc]
    # ---------- กลางน้ำ
    r = []
    for y, d in zip((FY - 2, FY - 1, FY), rps_raw):
        d = d.copy(); d['fy'] = y; r.append(d)
    r = pd.concat(r, ignore_index=True); r = r[r['รหัสงาน'].notna() & r['รายการ'].notna()].reset_index(drop=True)
    svc = r['ประเภทการบริการ'].astype(str)
    r = pd.DataFrame(dict(id=r['รหัสงาน'].astype(str), obj=clean(r['รายการ']), who=clean(r['ผู้ขอรับบริการ']), div=clean(r['หน่วยวิจัย']),
        kind=np.where(svc.str.startswith('PR'), 'PR', np.where(svc.str.startswith('EX'), 'EX', '-')),
        ref=r['Ref No.'].astype(str).str.upper().str.extract(r'([A-Z]{2}\d{8})')[0], p=code(r['Cost Center/Pabi']),
        amt=pd.to_numeric(r['จำนวนเงิน'], errors='coerce').fillna(0), t0=thai_date(r['วันที่กรอกเข้าระบบ']),
        tdoc=thai_date(r['วันที่ได้รับเอกสารครบถ้วน']), t1=thai_date(r['วันที่งานเสร็จสิ้น']), st=r['สถานะ'], by=r['ผู้ดำเนินการ'], fy=r.fy))
    # ---------- ปลายน้ำ
    q = []
    for y, d in zip((FY - 1, FY), pr_raw):
        d = d[d[0].astype(str).str.match(r'PR\d+')].copy(); d['fy'] = y; q.append(d)
    q = pd.concat(q); raw_n = q.groupby('fy').size(); linked = set(q[30].dropna()); pairs = q[[0, 30]].set_axis(['pr', 'ex'], axis=1)
    q = q.drop_duplicates(0).reset_index(drop=True)      # PR เดียวกันพิมพ์ซ้ำตามจำนวนใบ EX ที่อ้างอิง
    q = pd.DataFrame(dict(pr=q[0], req=pd.to_datetime(q[1], errors='coerce'), appr=pd.to_datetime(q[3], errors='coerce'), type=q[6], doc=q[5], rec=clean(q[25]).str.replace(r'^\d+ ', '', regex=True),
        obj=clean(q[9]), p=code(q[14].astype(str).str.extract(r'\[(P\d{7})\]')[0]), amt=pd.to_numeric(q[20]),
        who=clean(q[23]).str.replace(r'^\d+ ', '', regex=True), st=q[28], fy=q.fy))
    q = q[~q.obj.str.startswith('ทดสอบ')]
    rp = r[(r.kind == 'PR')]
    link = rp[rp.ref.notna()].drop_duplicates('ref', keep='last').set_index('ref')
    q['p'] = q.p.fillna(q.pr.map(link.p)); q['rps'] = q.pr.isin(link.index)
    q['mtec'] = q.p.isin(known) | q.rps
    cur = q[(q.fy == FY) & q.mtec & q.st.isin(LIVE)].copy()
    ok = cur[cur.st != 'Wait for Approval']
    allpr = set(q.pr)
    # คำขอใน RPS ที่ยังไม่กลายเป็น PR
    pend = rp[(rp.st != 'เสร็จสิ้น') & ~rp.ref.isin(allpr)].copy()
    pc = pend[pend.fy >= FY - 1].copy()                  # รวมคำขอที่ค้างข้ามมาจากปีก่อน
    # คำขอที่ออก PR แล้วแต่ RPS ไม่ได้กรอกเลข PR: โครงการเดียวกัน ยอดต่างไม่เกิน 10% และ PR ออกหลังคำขอ -> ไม่นับซ้ำ
    def twin(o):
        c = cur[(cur.p == o.p) & ~cur.rps & (cur.req >= o.t0) & ((cur.amt - o.amt).abs() <= .1 * o.amt)]
        return c.pr.iloc[0] if o.amt >= 1e5 and len(c) else None
    pc['twin'] = [twin(o) for o in pc.itertuples()]
    print('คำขอที่น่าจะออก PR แล้ว:', pc[pc.twin.notna()][['id', 'twin', 'amt', 'obj']].to_string())
    pc = pc[pc.twin.isna()]
    # เบิกตรง EX/AV ที่ข้อความระบุว่าเป็นซื้อ/จ้าง และไม่ได้ผูกกับ PR
    ex = r[(r.fy == FY) & (r.kind == 'EX') & ~r.ref.isin(linked) & r.obj.str.contains(BUY)]

    # ---------- รายโครงการ
    info = plan.drop_duplicates('project_sap_code').set_index('project_sap_code')
    strat = strat.drop_duplicates('project_sap_code').set_index('project_sap_code')
    def attrs(d):                                        # ฟิลด์สำหรับตัวกรอง (ไม่มีข้อมูล = 'ไม่ระบุ')
        def pick(*cols):
            v = pd.Series([None] * len(d), index=d.index, dtype=object)
            for t_, c in cols: v = v.where(v.notna(), d.p.map(t_[c]))
            return clean(v.fillna('ไม่ระบุ')).replace('', 'ไม่ระบุ')
        d['lead'] = pick((master, 'leader_name_thai'), (info, 'leader_name_thai'))
        d['ptype'] = pick((master, 'project_type')); d['fund'] = pick((master, 'source_fund_type')); d['battle'] = pick((master, 'battle_name_short'))
        d['pst'] = pick((master, 'project_status_name_thai'), (info, 'project_status_name_thai'))
        d['rd'] = pick((master, 'rddet_typ'), (info, 'rddet_typ'))
        d['agency'] = pick((master, 'strategic_agency_plan_name_thai'), (strat, 'strategic_agency_plan_name_thai'))
        b = pd.to_numeric(d.p.map(master.budget_plan_external), errors='coerce')
        d['bud'] = np.select([b.isna(), b < 1e5, b < 1e6, b <= 5e6, b <= 1e7], ['ไม่ระบุ', 'ต่ำกว่า 1 แสน', '1 แสน ถึงต่ำกว่า 1 ล้าน', '1 ล้าน ถึง 5 ล้าน', 'มากกว่า 5 ล้าน ถึง 10 ล้าน'], 'มากกว่า 10 ล้าน')
        return d
    dep = master.groupby('leader_current_department_id').leader_current_division_name_thai.first()
    def short(s): return re.sub(r'^\(เก่า\)', '', str(s)).strip()
    pids = sorted(pp.p.unique() if 'p' in pp else pp.project_sap_code.unique())
    S = lambda d, k='p': d.groupby(k).amt.sum()
    a = dict(planYear=S(pp, 'project_sap_code'), planDue=S(pp[pp.m <= fm], 'project_sap_code'),
             planNext=S(pp[(pp.m > fm) & (pp.m <= fm + 3)], 'project_sap_code'), pr=S(cur), prOk=S(ok), pend=S(pc), direct=S(ex))
    t = pd.DataFrame({k: v.reindex(pids).fillna(0) for k, v in a.items()})
    t['asked'] = t.pr + t.pend; t['gap'] = (t.planDue - t.asked).clip(lower=0)
    t['prN'] = cur.groupby('p').size().reindex(pids).fillna(0).astype(int)
    t['pendN'] = pc.groupby('p').size().reindex(pids).fillna(0).astype(int)
    stop = pd.to_datetime(info.stop_date.reindex(pids), dayfirst=True, errors='coerce')
    t['stop'] = iso(stop); t['left'] = (stop - asof).dt.days
    t['name'] = clean(info.project_name_thai.reindex(pids))
    d1 = master.leader_current_division_name_thai.reindex(pids); d2 = info.leader_current_department_id.reindex(pids).map(dep)
    t['div'] = d1.fillna(d2).fillna('ไม่ระบุกลุ่ม').map(short)
    t['status'] = np.select([t.planDue == 0, t.asked >= .8 * t.planDue, t.asked > 0], ['ยังไม่ถึงกำหนด', 'ตามแผน', 'ช้ากว่าแผน'], 'ยังไม่ยื่นคำขอ')
    t['pri'] = np.select([(t.gap >= 1e6) | ((t.gap >= 2e5) & (t.left <= 180)), t.gap >= 2e5], ['สูง', 'กลาง'], 'ต่ำ')
    t = attrs(t.rename_axis('p').reset_index()).sort_values('gap', ascending=False)

    # ---------- รายเดือน รายโครงการ (เฉพาะเดือนที่มียอด)
    dv = t.set_index('p')['div']; pid = set(pids); rows = []
    pp2 = pp.assign(p=pp.project_sap_code); c2 = cur[cur.p.isin(pid)].copy(); c2['m'] = (c2.req.dt.month - 10) % 12 + 1
    e2 = pc[pc.p.isin(pid)].copy(); e2['m'] = ((e2.t0.dt.month - 10) % 12 + 1).where(e2.fy == FY, 1)   # ค้างข้ามปีนับเข้าเดือนแรก
    mp, mc, me = (x.groupby(['p', 'm']).amt.sum() for x in (pp2, c2, e2))
    for d, m in sorted(set(mp.index) | set(mc.index) | set(me.index)):
        rows.append(dict(p=d, m=int(m), plan=mp.get((d, m), 0), asked=mc.get((d, m), 0) + me.get((d, m), 0)))

    # ---------- รายการค้าง
    x1 = pc.copy(); wait = x1.tdoc.isna()
    x1 = pd.DataFrame(dict(key='RPS ' + x1.id, stage=np.where(wait, 'รอ TOR/เอกสารครบ', 'RPS กำลังทำ ยังไม่มี PR'), obj=x1.obj, p=x1.p, amt=x1.amt, who=x1.who, by=x1.by, since=x1.t0, fy=x1.fy))
    w = q[(q.fy == FY) & q.mtec & (q.st == 'Wait for Approval')]
    x2 = pd.DataFrame(dict(key=w.pr, stage='รออนุมัติ PR', obj=w.obj, p=w.p, amt=w.amt, who=w.who, by=None, since=w.req, fy=w.fy))
    w = q[(q.fy == FY) & q.mtec & (q.st == 'Approval') & (q.type == 'ทั่วไป')]
    x3 = pd.DataFrame(dict(key=w.pr, stage='อนุมัติแล้ว รอพัสดุรับงาน', obj=w.obj, p=w.p, amt=w.amt, who=w.who, by=None, since=w.appr, fy=w.fy))
    x = pd.concat([x1, x2, x3], ignore_index=True)
    x['days'] = wd(x.since, [asof] * len(x)); x['since'] = iso(x.since)
    x['obj'] = x.obj.str.slice(0, 160); x['name'] = x.p.map(info.project_name_thai).pipe(lambda s: s.where(s.isna(), clean(s)))
    x['div'] = x.p.map(dv); x['div'] = x['div'].fillna(x.key.str[4:].map(r.drop_duplicates('id', keep='last').set_index('id')['div'])).fillna(x.key.map(link['div'])).fillna('ไม่ระบุกลุ่ม').map(short)
    x = attrs(x).sort_values('amt', ascending=False)

    # ---------- เวลาทำงาน RPS ประเภท PR (เสร็จแล้ว)
    lt = []
    for y in (FY - 2, FY - 1, FY):
        z = rp[(rp.fy == y) & (rp.st == 'เสร็จสิ้น')]; n = pd.Series(wd(z.t0, z.t1), dtype=float); n = n[n >= 0]
        lt.append(dict(fy=str(y), n=len(n), median=float(n.median()), p90=float(n.quantile(.9)), over7=round(float((n > 7).mean()), 4)))
    # ---------- ตัวเลขประกอบ
    prev = asof - pd.DateOffset(years=1); link_y = q[(q.fy == FY - 1) & q.mtec & q.st.isin(LIVE) & (q.req <= prev)]
    out = cur[~cur.p.isin(pid)]; paid = q[q.st == 'Paid/transfer']; petty = q[(q.type == 'วงเงินเล็กน้อย') & (q.fy == FY)]
    act = f[f.actual]
    late = q[(q.fy == FY - 1) & q.p.isin(pid) & (q.type == 'ทั่วไป') & (q.st == 'Accepted') & (q.req >= asof - pd.DateOffset(months=6))]
    carry = pc[(pc.fy == FY - 1)]
    facts = [dict(asof=asof.strftime('%Y-%m-%d'), dueMonth=MONTHS[fm - 1], dueM=fm, cashPlan=cash.amt.sum(), procPlan=pp.amt.sum(), actual=act.amt.sum(), actualN=act.project_sap_code.nunique(),
        prCount=len(cur), prCountPrev=len(link_y), outN=len(out), outAmt=out.amt.sum(), directAmt=ex.amt.sum(), directN=len(ex),
        lastPaidReq=paid.req.max().strftime('%Y-%m-%d'), pettyN=int((petty.st == 'Approval').sum()), pettyPaid=int((petty.st == 'Paid/transfer').sum()),
        dupRows=int(raw_n[FY] - (q.fy == FY).sum()), oldOpen=int((pend.fy < FY - 1).sum()), projects=len(t), lateN=len(late), lateAmt=late.amt.sum(), carryN=len(carry), carryAmt=carry.amt.sum())]
    code_text = Path(__file__).read_text(encoding='utf-8')
    def save(name, rows, src):
        def fix(v):
            if v is None or (isinstance(v, float) and np.isnan(v)) or v is pd.NaT or v is pd.NA: return None
            if isinstance(v, np.generic): v = v.item()
            return round(v, 2) if isinstance(v, float) and name != 'leadtime' else v
        rows = [{k: fix(v) for k, v in o.items()} for o in rows]
        meta = [dict(label='build_data.py', value=code_text, type='code', lang='python'), dict(label='ไฟล์ต้นทาง', value=src), dict(label='ข้อมูล ณ', value=asof.strftime('%Y-%m-%d'))]
        (ROOT / 'dashboard/data' / f'{name}.json').write_text(json.dumps(dict(rows=rows, meta=meta), ensure_ascii=False, allow_nan=False), encoding='utf-8')
        print(name, len(rows))
    save('projects', t.to_dict('records'), 'Project/ProjectExpensePlan.xlsx, Project/Project.xlsx, RPS, PR')
    save('monthly', rows, 'Project/ProjectExpensePlan.xlsx, RPS, PR')
    save('actions', x.to_dict('records'), 'RPS/2569-2570.xls, PR/2570.xlsx')
    save('leadtime', lt, 'RPS/2568-2570.xls'); save('facts', facts, 'Project, RPS, PR')
    save('proctime', pr_time(q, pairs, r), 'PR/2569-2570.xlsx, RPS/2568-2570.xls')
    save('rpstime', rpst, f'RPS/{min(old, default=FY - 2)}-{FY}.xls')
    import build_procure; print(build_procure.run({str(k) for k in known if isinstance(k, str)}, set(link.index)))      # อ่านไฟล์ใหญ่เฉพาะเมื่อมีการเปลี่ยน
    import make_html; make_html.make()                  # สร้าง index.html ใหม่ทุกครั้ง
if __name__ == '__main__': main()
