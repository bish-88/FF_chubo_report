"""ブラウザで全タブ・全切り替えを開き、エラー・表示崩れ・未展開の文字がないか確かめる。

python3 tests/ui_smoke.py index.html [chart.umd.js]
暗号化なしで作ったページを渡す。Chart.js をネットから読めない環境では、2つめの引数に chart.umd.js を渡すと埋め込んで確認する。
要 playwright（pip install playwright && playwright install chromium）。
"""
import asyncio, json, os, re, sys, tempfile
from playwright.async_api import async_playwright
src = open(sys.argv[1], encoding='utf-8').read()
if len(sys.argv) > 2:
    js = open(sys.argv[2], encoding='utf-8').read()
    src = re.sub(r'<script src="https://cdnjs[^>]*></script>', lambda m: '<script>' + js + '</script>', src)
page = os.path.join(tempfile.mkdtemp(), 'p.html'); open(page, 'w', encoding='utf-8').write(src)
TABS = ['overview', 'sales', 'waste', 'sku', 'store', 'demand', 'next', 'action']
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); problems = []; checked = 0
        for w in [1300, 768, 390]:
            pg = await b.new_page(viewport={'width': w, 'height': 900}); errs = []
            pg.on('pageerror', lambda e: errs.append(str(e)))
            await pg.goto('file://' + page); await pg.wait_for_timeout(1000)
            if await pg.evaluate('ALLD===null'): print('暗号化されたページです。暗号化なしで作ったページを渡してください。'); sys.exit(2)
            pers = await pg.evaluate("ALLD.meta.periods.map(p=>p.k)")
            for dept in ['FF', '厨房']:
                await pg.click(f'#dept button[data-d="{dept}"]')
                for per in pers:
                    await pg.click(f'.pb[data-k="{per}"]')
                    for s in ['ALL'] + await pg.evaluate("ALLD.meta.stores||['上新田','朝日町','元町一','豊津中','青山台']"):
                        await pg.click(f'.sw[data-s="{s}"]')
                        for t in TABS:
                            if not await pg.locator(f'.tab[data-t="{t}"]').count(): continue   # 来月の準備は前年の来月のデータがあるときだけ
                            await pg.click(f'.tab[data-t="{t}"]'); checked += 1
                            if t == 'next' and await pg.evaluate("!!ALLD.NX"):
                                if not await pg.evaluate("!!Chart.getChart('cNx')&&Chart.getChart('cNx').data.labels.length===ALLD.NX.DIM&&document.querySelectorAll('#tNxCal tbody tr').length===ALLD.NX.DIM&&document.querySelectorAll('#tNxProd tbody tr').length>0"): problems.append((w, dept, per, s, t, 'next month'))
                                for wk in await pg.evaluate("[...document.querySelectorAll('#nxWk .pb')].map(b=>b.dataset.w)"):
                                    await pg.click(f'#nxWk .pb[data-w="{wk}"]')
                                    if not await pg.evaluate("(()=>{const W=nxWeeks(ALLD.NX),k=NXW,w=W.find(x=>x.k===k),n=w?w.d1-w.d0+1:ALLD.NX.DIM;return Chart.getChart('cNx').data.labels.length===n&&document.querySelectorAll('#tNxCal tbody tr').length===n&&document.querySelectorAll('#tNxProd tbody tr').length>0&&document.getElementById('per').hidden;})()"): problems.append((w, dept, per, s, t, 'next week '+wk))
                                await pg.click('#nxWk .pb[data-w="all"]')
                                await pg.click('#segNxG button[data-k="week"]')
                                if not await pg.evaluate("Chart.getChart('cNx').data.labels.length===nxWeeks(ALLD.NX).length&&document.querySelectorAll('#tNxWk tbody tr[data-w]').length===nxWeeks(ALLD.NX).length"): problems.append((w, dept, per, s, t, 'next weekly grain'))
                                await pg.click('#segNxG button[data-k="day"]')
                            if t == 'sales':
                                await pg.click('#segMet button[data-k="荒利益高"]'); await pg.click('#segMet button[data-k="販売高"]')
                                if not await pg.evaluate("(()=>{const R=((ALLD.WTR||{})[DEPT]||{})[scope]||[];if(!R.length)return document.getElementById('ytSec').hidden;const c=Chart.getChart('cYt');return !!c&&c.data.datasets.length===(YTM==='amt'?2:3)&&c.data.labels.length===R.length&&document.querySelectorAll('#tYt tbody tr').length===R.length;})()"): problems.append((w, dept, per, s, t, 'weekly yoy trend'))
                                await pg.click('#segGrain button[data-k="week"]')
                                if not await pg.evaluate("Chart.getChart('cDaily').config.type==='bar'&&document.querySelectorAll('#tWkTrend tbody tr').length>=3"): problems.append((w, dept, per, s, t, 'weekly view'))
                                await pg.click('#segGrain button[data-k="dow"]')
                                if not await pg.evaluate("Chart.getChart('cDaily').data.labels.length===7&&document.querySelectorAll('#tDowTrend tbody tr').length===7"): problems.append((w, dept, per, s, t, 'dow view'))
                                await pg.click('#segGrain button[data-k="day"]')
                                for k in ['荒利益高', '廃棄高', '販売高']:
                                    if await pg.is_visible(f'#segDow button[data-k="{k}"]'): await pg.click(f'#segDow button[data-k="{k}"]')   # 週が1つだけの月は曜日別の先週比を出さない
                                ok = await pg.evaluate("Chart.getChart('cDaily').data.datasets.length===3&&document.getElementById('salesKpi').children.length===4")
                                if not ok: problems.append((w, dept, per, s, t, 'sales charts/KPI'))
                            if t == 'overview':
                                if not await pg.evaluate("document.querySelectorAll('#kpis .card').length===6&&document.querySelectorAll('#insList .ins').length>0"): problems.append((w, dept, per, s, t, 'KPI 6枚・インサイト'))
                            if t == 'store':
                                for k in ['gp', 'ds', 'dg', 'gm', 'amt']: await pg.click(f'#segSc button[data-k="{k}"]')
                                await pg.click('#tStorePerf th[data-sk="ds"]'); await pg.click('#tStorePerf th[data-sk="ds"]'); await pg.click('#tStorePerf th[data-sk="amt"]')
                                if not await pg.evaluate("!!Chart.getChart('cStoreRank')&&document.querySelectorAll('#tStorePerf tbody tr').length===ALLD.meta.stores.length+1"): problems.append((w, dept, per, s, t, '店舗比較'))
                            if t == 'action':
                                for k in ['high', 'mid', 'good', 'all']: await pg.click(f'#ctrFlt [data-ctr="{k}"]')

                                for cf in ['廃棄削減', '増産', '急変先週', '急変前年', 'all']:
                                    await pg.click(f'[data-cf="{cf}"]')
                                await pg.click('#cfLow'); await pg.click('#cfLow')
                            r = await pg.evaluate(r"""()=>{const t=document.body.innerText,bad=[];
                              for(const pat of ['{{','${','NaN','undefined','Infinity','[object','=>','None']){const i=t.indexOf(pat);if(i>=0)bad.push(pat+': '+t.slice(Math.max(0,i-40),i+30).replace(/\n/g,' '))}
                              if(/\bnull\b/.test(t))bad.push('null');
                              return {bad,ov:document.documentElement.scrollWidth>innerWidth+1,vis:[...document.querySelectorAll('section[data-tab]')].filter(e=>!e.hidden).length}}""")
                            if r['bad'] or r['ov'] or not r['vis']: problems.append((w, dept, per, s, t, r))
            problems += [(w, 'JS error', e) for e in errs]
        await b.close()
        print(f'{checked} 画面を確認、問題 {len(problems)} 件')
        import collections; print(collections.Counter(str(x[-1])[:40] for x in problems))
        for x in problems[:20]: print(x)
        sys.exit(1 if problems else 0)
asyncio.run(main())
