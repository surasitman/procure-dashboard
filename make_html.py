"""รวมหน้า Dashboard + ข้อมูลใน data/ เป็น index.html ไฟล์เดียว เปิดจากเครื่องได้โดยไม่ต้องต่ออินเทอร์เน็ต"""
import json
from pathlib import Path
HERE = Path(__file__).resolve().parent
HEAD = '''<!DOCTYPE html><html lang="th"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>เร่งรัดการจัดซื้อจัดจ้าง ปีงบประมาณ 2570</title>
<style>body{--font-anthropic-sans:'Segoe UI';margin:0 auto;max-width:1280px;padding:28px 20px 60px;background:var(--color-bg);--color-fg:#1a1a1a;--color-fg-muted:#5f5f5f;--color-bg:#fafafa;--color-panel:#fff;--color-border-line:#ddd;--color-ok:#1f7a35;--color-warn:#b87a00;--color-bad:#a32328;--cds-radius:10px;--cds-pad-lg:18px;--cds-chart-muted:#b5b5b5;--cds-chart-grid:#e2e2e2;--cds-chart-reference:#999;--cds-text-secondary:#5f5f5f;--cds-surface-popover:#fff;--cds-border:#ccc;--cds-shadow-popover:0 3px 12px #0003}
.dash-select{padding:6px 10px;border:1px solid var(--color-border-line);border-radius:var(--cds-radius);background-color:#fff;color:inherit}</style>
<script>__D3__</script>
<script>
const DATA = __DATA__, CALC = {}, DRAW = {}, ON = [];
let PARAMS = {div:'', proj:'', pri:'', st:'', q:'', stage:'', sort:'amt', ry:'', rs:'', rt:'', rb:'', py:'', pt:'', pk:'', pb:'', ps:'MTEC', cy:'', cm:'', cd:'', cs:'ศว. (MTEC)', cb:''};
const paint = () => { ON.forEach(f => f()); document.querySelectorAll('[data-draw]').forEach(e => { if (!e.closest('[hidden]')) DRAW[e.dataset.draw]?.(e); }); };
window.dash = { params: () => PARAMS, setParams(o) { PARAMS = {...PARAMS, ...o}; paint(); }, calc(id, o) { CALC[id] = o; }, draw(n, f) { DRAW[n] = f; }, onData(f) { ON.push(f); },
  data(id) { const c = CALC[id]; return {status:'ok', data: c ? c.fn(...c.inputs.map(k => dash.data(k).data)) : DATA[id]}; } };
addEventListener('load', paint); let rz; addEventListener('resize', () => { clearTimeout(rz); rz = setTimeout(paint, 150); });
</script></head><body>
'''
def no_names(rows):
    """รวมแถวข้ามผู้ดำเนินการ เพื่อไม่ให้มีชื่อหรือตัวเลขรายคนในฉบับสาธารณะ"""
    g = {}; keys = [k for k in rows[0] if k not in ('by', 'n', 'sum', 'min', 'max', 'neg')]
    for r in rows:
        o = g.setdefault(tuple(r[k] for k in keys), dict({k: r[k] for k in keys}, n=0, sum=0, min=None, max=None, neg=0))
        o['n'] += r['n']; o['sum'] += r['sum'] or 0; o['neg'] += r['neg'] or 0
        for k, fn in (('min', min), ('max', max)):
            if r[k] is not None: o[k] = r[k] if o[k] is None else fn(o[k], r[k])
    return list(g.values())

def write(path, data, page):
    head = HEAD.replace('__D3__', (HERE / 'src/d3.min.js').read_text(encoding='utf-8')).replace('__DATA__', json.dumps(data, ensure_ascii=False).replace('<', '\\u003c'))
    path.parent.mkdir(exist_ok=True); path.write_text(head + page + '</body></html>', encoding='utf-8'); print('สร้าง', path)

def make():
    data = {n: json.loads((HERE / f'data/{n}.json').read_text(encoding='utf-8'))['rows'] for n in ('projects', 'monthly', 'actions', 'leadtime', 'facts', 'rpstime', 'proctime', 'purchase')}
    page = (HERE / 'src/page.html').read_text(encoding='utf-8')
    write(HERE / 'index.html', data, page)               # ฉบับเต็ม ใช้ในเครื่อง ไม่ขึ้น GitHub
    keep = [x for x in page.split('\n') if 'id="r-rb"' not in x]   # ฉบับสาธารณะตัดเฉพาะผู้ดำเนินการ RPS ส่วนผู้บันทึกในแท็บติดตามแสดงได้
    assert len(keep) == page.count('\n'), 'หาตัวกรองผู้ดำเนินการไม่พบ'
    write(HERE / 'docs/index.html', {**data, 'rpstime': no_names(data['rpstime'])}, '\n'.join(keep).replace('class="flt f4" id="r-filters"', 'class="flt" id="r-filters"'))   # ฉบับสาธารณะ
if __name__ == '__main__': make()
