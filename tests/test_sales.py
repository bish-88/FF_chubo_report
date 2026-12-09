"""SALES（売上・荒利益）タブの計算を確かめる。python3 tests/test_sales.py で実行（node が必要）。

画面の salesCalc（前年比・月末着地予測）、fcBacktest（誤差の目安）、fcDaytype（参考予測）、catContrib（カテゴリーの寄与）を
template.html からそのまま取り出して動かし、
1. 手で計算できる小さなデータ（欠損日・一部店舗だけの日・未来日・前年ゼロ）
2. 手元に data/ があれば、本物のCSVから別の方法で計算した値
と照合する。
"""
import os, csv, glob, json, os, re, subprocess, sys, tempfile, collections, datetime

MO_ = 10   # 本物のCSVの照合では meta の月に置き換える
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = open(os.path.join(ROOT, 'scripts', 'template.html'), encoding='utf-8').read()


def grab(name):
    one = re.search(r'^function ' + name + r'\(.*\}$', SRC, re.M)            # 1行で書いた関数
    if one: return one.group(0) + '\n'
    m = re.search(r'function ' + name + r'\(.*?\n\}\n', SRC, re.S)
    assert m, name
    return m.group(0)


META = {}   # 本物のCSVの照合では meta（年・月・祝日・N）を入れる


def js(calls):
    """calls: [(関数名, 引数リスト)] → 結果リスト"""
    g = dict(Y=2026, LY=2025, MO=10, DIM=31, hol26={'12': 'スポーツの日'}, hol25={'13': 'スポーツの日'}); g.update({k: META[k] for k in g if k in META})
    code = (f"let Y={g['Y']},LY={g['LY']},MO={g['MO']},MI={g['MO'] - 1},DIM={g['DIM']},HOL26={json.dumps(g['hol26'], ensure_ascii=False)},HOL25={json.dumps(g['hol25'], ensure_ascii=False)};"
            f"const ALLD={{meta:{{N:{META.get('N', 31)}}}}};") + 'function setN(n){ALLD.meta.N=n;return n;}function setN(n){ALLD.meta.N=n;return n;}' + ''.join(grab(n) for n in ['salesCalc', 'fcBacktest', 'fcDaytype', 'catContrib', 'weekRows', 'dowRows', 'dowMatrix', 'fcCheckpoints', 'v26', 'vcat26'])
    f = os.path.join(tempfile.mkdtemp(), 'in.json'); json.dump(calls, open(f, 'w', encoding='utf-8'), ensure_ascii=False)
    prog = code + "const C=JSON.parse(require('fs').readFileSync(process.argv[1],'utf8'));const F={salesCalc,fcBacktest,fcDaytype,catContrib,weekRows,dowRows,dowMatrix,fcCheckpoints,setN};" \
           "console.log(JSON.stringify(C.map(([n,a])=>F[n](...a))));"
    return json.loads(subprocess.run(['node', '-e', prog, f], capture_output=True, text=True, check=True).stdout)


def scope(d26, d25, cov26=None, cov25=None, nst=1, cat=None):
    return {'daily26': {'販売高': d26}, 'daily25': {'販売高': d25}, 'cov26': cov26 or [nst if v is not None else 0 for v in d26],
            'cov25': cov25 or [nst if v is not None else 0 for v in d25], 'nst': nst, 'cat': cat or {}}


def test_yoy_uses_only_matched_days():
    d25 = [100.0] * 31; d26 = [110.0, None, 130.0, 0.0, 120.0]          # 10/2 欠損、10/4 は実績ゼロ
    r = js([('salesCalc', [scope(d26, d25), '販売高', 1, 5, 5])])[0]
    assert r['used'] == [1, 3, 4, 5] and r['skip'] == [2]
    assert r['s26'] == 360 and r['s25'] == 400 and abs(r['yoy'] + 10) < 1e-9   # 欠損日は分子にも分母にも入れない、ゼロは入れる
    assert r['act'] == 360 and r['missAct'] == 1


def test_partial_store_day_is_excluded():
    d25 = [500.0] * 31; d26 = [520.0, 300.0, 510.0]
    r = js([('salesCalc', [scope(d26, d25, cov26=[5, 3, 5], nst=5), '販売高', 1, 3, 3])])[0]
    assert r['used'] == [1, 3] and abs(r['r'] - 1030 / 1000) < 1e-12


def test_future_days_not_in_yoy_and_forecast_formula():
    d25 = [float(100 + d) for d in range(1, 32)]; d26 = [float(120 + d) for d in range(1, 11)]
    r = js([('salesCalc', [scope(d26, d25), '販売高', 1, 31, 10])])[0]
    assert r['used'] == list(range(1, 11))                                 # 11日以降（未来日）は前年比に入らない
    s26 = sum(d26); s25 = sum(d25[:10]); base = sum(d25[10:])
    assert abs(r['r'] - s26 / s25) < 1e-12 and abs(r['base25'] - base) < 1e-9
    assert abs(r['fc'] - (s26 + base * s26 / s25)) < 1e-6                  # 着地＝実績＋残りの前年×前年比
    assert len(r['rest']) == 21 and r['restNg'] == 0


def test_missing_last_year_day_not_forecast():
    d25 = [100.0] * 31; d25[20] = None; d26 = [100.0] * 10
    r = js([('salesCalc', [scope(d26, d25), '販売高', 1, 10, 10])])[0]
    assert r['restNg'] == 1 and abs(r['restFc'] - 2000) < 1e-9


def test_zero_last_year_gives_no_ratio():
    r = js([('salesCalc', [scope([5.0, 5.0], [0.0] * 31), '販売高', 1, 2, 2])])[0]
    assert r['r'] is None and r['yoy'] is None and r['fc'] is None


def test_week_period_ratio():
    d25 = [100.0] * 31; d26 = [100.0] * 7 + [150.0] * 7
    r = js([('salesCalc', [scope(d26, d25), '販売高', 8, 14, 14])])[0]
    assert abs(r['r'] - 1.5) < 1e-12 and abs(r['fc'] - (sum(d26) + 17 * 100 * 1.5)) < 1e-9


def test_backtest_and_daytype_by_hand():
    d25 = [100.0] * 31; d26 = [110.0] * 10
    bt, dt = js([('fcBacktest', [scope(d26, d25), '販売高', 10, None]), ('fcDaytype', [scope(d26, d25), '販売高', 10])])
    assert bt['n'] == 1 and abs(bt['mae']) < 1e-9                          # 一定の伸びなら誤差0（k=7 の1回）
    assert abs(dt - 110 * 31) < 1e-9


def test_category_contribution_adds_up():
    cat = {'p25': {'A': {'販売高': 300.0}, 'B': {'販売高': 700.0}, 'C': {'販売高': 0.0}},
           'p26': {'A': {'販売高': 360.0}, 'B': {'販売高': 650.0}, 'C': {'販売高': 40.0}}}
    X = js([('catContrib', [{'cat': cat}, '販売高', ['A', 'B', 'C']])])[0]
    assert X['t25'] == 1000 and X['t26'] == 1050 and abs(X['yoy'] - 5) < 1e-9
    assert abs(sum(r['contrib'] for r in X['rows']) - X['yoy']) < 1e-9   # 寄与度の合計＝全体の前年比
    assert abs(sum(r['sh26'] for r in X['rows']) - 100) < 1e-9
    c = next(r for r in X['rows'] if r['c'] == 'C'); assert c['yoy'] is None and abs(c['contrib'] - 4) < 1e-9   # 前年0は前年比を出さない


def test_week_rows_by_hand():
    d25 = [100.0] * 31; d26 = [110.0] * 4 + [120.0] * 7 + [None] + [130.0] * 6     # 10/12 欠損
    weeks = [dict(d0=1, d1=4, label='a'), dict(d0=5, d1=11, label='b'), dict(d0=12, d1=18, label='c')]
    R = js([('weekRows', [scope(d26, d25), '販売高', weeks, 18])])[0]
    assert [r['kind'] for r in R] == ['act', 'act', 'act', 'fc']
    assert R[0]['act'] == 440 and R[0]['s25'] == 400 and abs(R[0]['yoy'] - 10) < 1e-9
    assert R[2]['nd'] == 6 and R[2]['skip'] == 1 and R[2]['s25'] == 600 and abs(R[2]['pd'] - 130) < 1e-9   # 欠損日は前年からも外す
    assert abs(R[1]['wow'] - (120 / 110 - 1) * 100) < 1e-9                              # 前の週比は1日平均どうし
    f = js([('salesCalc', [scope(d26, d25), '販売高', 1, 18, 18])])[0]
    assert R[3]['n'] == 13 and abs(R[3]['s26'] - f['restFc']) < 1e-9 and R[3]['s25'] == 1300   # 予測の行＝着地予測の残り部分

def test_dow_rows_by_hand():
    # 先週 10/12(月)〜18(日)、今週 10/19〜25。10/23(金) は欠損 → 金曜は差を出さない
    d26 = [None] * 11 + [100.0, 110, 120, 130, 140, 150, 160] + [105.0, 100, 125, 130, None, 140, 170]
    dc = {'A': {'販売高': [None] * 11 + [60.0] * 7 + [70.0, 50, 75, 80, None, 80, 100]}, 'B': {'販売高': [None] * 11 + [40, 50, 60, 70, 80, 90, 100.0] + [35.0, 50, 50, 50, None, 60, 70]}}
    S = scope(d26, [0.0] * 31); S['dcat26'] = dc
    X = js([('dowRows', [S, '販売高', dict(start=12, end=18), dict(start=19, end=25), ['A', 'B']])])[0]
    R = {r['w']: r for r in X['rows']}
    assert R['月']['dp'] == 12 and R['月']['dc'] == 19 and R['月']['diff'] == 5
    assert R['金']['diff'] is None and R['金']['cat']['A'] is None                 # 欠損日は差を出さない（0扱いにしない）
    assert R['土']['diff'] == -10 and R['土']['cat'] == {'A': 20, 'B': -30}
    assert X['n'] == 6 and X['tot'] == sum(r['diff'] for r in X['rows'] if r['diff'] is not None)
    for r in X['rows']:
        if r['diff'] is not None: assert abs(sum(r['cat'].values()) - r['diff']) < 1e-9   # カテゴリーの差の合計＝その曜日の差

def test_dow_matrix_by_hand():
    # 2026/10/1 は木曜。木曜＝1,8,15 日。2025/10 の木曜＝2,9,16,23,30 日
    d26 = [float(d) for d in range(1, 19)]; d26[7] = None                      # 10/8 欠損
    d25 = [float(d * 10) for d in range(1, 32)]
    weeks = [dict(d0=1, d1=4), dict(d0=5, d1=11), dict(d0=12, d1=18)]
    M = js([('dowMatrix', [scope(d26, d25), '販売高', weeks, 18])])[0]
    th = M[3]; assert th['w'] == '木'
    assert [c['d'] for c in th['wk']] == [1, 8, 15] and th['wk'][1]['v'] is None
    assert th['a26'] == (1 + 15) / 2 and th['n26'] == 2                         # 欠損日は平均に入れない
    assert th['a25'] == (20 + 90 + 160 + 230 + 300) / 5 and abs(th['yoy'] - (8 / 160 - 1) * 100) < 1e-9
    mo = M[0]; assert [c['d'] for c in mo['wk']] == [None, 5, 12]               # 最初の週に月曜はない

def test_month_closed_checkpoints():
    # 31日分そろったら残りの予測は0、途中の日曜時点の予測＝その日までの実績＋残りの前年×その時点の前年比
    d25 = [100.0] * 31; d26 = [110.0] * 10 + [120.0] * 21
    r, cps = js([('salesCalc', [scope(d26, d25), '販売高', 1, 31, 31]), ('fcCheckpoints', [scope(d26, d25), '販売高', 31])])
    assert r['rest'] == [] and r['restFc'] == 0 and r['fc'] == r['act'] == sum(d26)
    assert [c['k'] for c in cps] == [4, 11, 18, 25]                                    # 2026年10月の日曜
    c = cps[1]; s26 = 110 * 10 + 120; assert abs(c['r'] - s26 / 1100) < 1e-12 and abs(c['fc'] - (s26 + 2000 * s26 / 1100)) < 1e-9

def test_real_data():
    data = os.path.join(ROOT, 'data')
    if not glob.glob(os.path.join(data, 'FF', '*.csv')):
        print('SKIP  本物のCSVがありません'); return
    out = os.path.join(tempfile.mkdtemp(), 'p.html'); env = dict(os.environ, OUT_FILE=out); env.pop('REPORT_PASSWORD', None)
    subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'build.py')], env=env, check=True, capture_output=True)
    D = json.loads(re.search(r'let ALLD=(\{.*?\});\n', open(out, encoding='utf-8').read()).group(1)); N = D['meta']['N']
    global MO_; MO_ = D['meta'].get('MO', 10); META.update(D['meta'])
    SN = {'新御堂筋上新田': '上新田', '吹田朝日町': '朝日町', '豊中服部元町一丁目': '元町一', '吹田豊津中学校前': '豊津中', '吹田青山台三丁目': '青山台', '箕面白島二丁目': '白島二', '豊中原田南一丁目': '原田南'}
    SN = {k: v for k, v in SN.items() if v not in {l.strip() for l in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts', 'exclude_stores.txt'), encoding='utf-8') if l.strip() and not l.startswith('#')}}   # レポートから外す店舗は除く
    CM = {'販売）からあげクン他　ホット': 'からあげクン', 'ホットＦＦ': 'ホットFF', '常温ＦＦ': '常温FF', '販売）サーマル　常温': 'サーマル常温', '中華まん　什器販売': '中華まん', '販売）マチカフェ': 'マチカフェ'}
    M = ['販売数', '販売高', '廃棄数', '廃棄高', '荒利益高']; num = lambda v: 0.0 if v in ('*', '') else float(v.replace(',', ''))
    n = 0
    for dept in ['FF', '厨房']:
        day = collections.defaultdict(float); cat = collections.defaultdict(float); seen = set()
        for f in glob.glob(os.path.join(data, dept, '*.csv')):
            for r in csv.DictReader(open(f, encoding='cp932')):
                c = CM.get(r['CLASS名']) if dept == 'FF' else (r['SUBCLASS名'] if r['SUBCLASS名'] in ('弁当', '調理パン', '惣菜') else None)
                k = tuple(r[x] for x in ['年月日', '店舗名', 'SUBCLASS名', '商品名'] + M)
                if not c or k in seen or all(num(r[x]) == 0 for x in M): continue
                if r['店舗名'] not in SN: continue
                seen.add(k); y, d = (lambda s: (lambda y, mo, dd: (y, (datetime.date(y, mo, dd) - datetime.date(y, MO_, 1)).days + 1))(*map(int, s.split('/'))))(r['年月日'])
                if d < 1: continue   # 前の月の行は月の集計に入らない
                for met in ['販売高', '荒利益高']:
                    v = num(r[met])
                    for sc in ['ALL', SN[r['店舗名']]]:
                        day[(sc, met, y, d)] += v
                        if d <= N: cat[(sc, met, y, c)] += v
        WK = sorted(D['meta']['weeks'], key=lambda p: p['d0']); NX = D['meta']['NX']
        wres = js([('weekRows', [D[dept]['ALL'], '販売高', WK, N])])[0]
        assert abs(sum(r['act'] for r in wres if r['kind'] == 'act') - sum(day[('ALL', '販売高', 2026, d)] for d in range(1, NX + 1))) < 0.5   # 週の合計＝11月の日も含めた合計
        for r in wres:
            if r['kind'] == 'act':
                assert abs(r['act'] - sum(day[('ALL', '販売高', 2026, d)] for d in range(r['d0'], r['d1'] + 1))) < 0.5
                assert abs(r['s25'] - sum(day[('ALL', '販売高', 2025, d)] for d in range(r['d0'], min(r['d1'], N) + 1))) < 0.5   # 前年は10月の日だけ
        if len(WK) >= 2:   # 月の最初の週だけのときは、先週との比較はない
            P, C = WK[-2], WK[-1]
            X = js([('dowRows', [D[dept]['ALL'], '荒利益高', dict(start=P['d0'], end=P['d1']), dict(start=C['d0'], end=C['d1']), D[dept]['cats']])])[0]
            pw = {(datetime.date(2026, MO_, 1) + datetime.timedelta(days=d - 1)).weekday() for d in range(P['d0'], P['d1'] + 1)}          # 先週にもある曜日
            assert abs(X['cTot'] - sum(day[('ALL', '荒利益高', 2026, d)] for d in range(C['d0'], C['d1'] + 1) if (datetime.date(2026, MO_, 1) + datetime.timedelta(days=d - 1)).weekday() in pw)) < 0.5      # 曜日の合計＝両方の週にある曜日の、今週の合計
            cw = {(datetime.date(2026, MO_, 1) + datetime.timedelta(days=d - 1)).weekday() for d in range(C['d0'], C['d1'] + 1)}          # 今週にある曜日だけ（同じ曜日どうしで比べる）
            assert abs(X['pTot'] - sum(day[('ALL', '荒利益高', 2026, d)] for d in range(P['d0'], P['d1'] + 1) if (datetime.date(2026, MO_, 1) + datetime.timedelta(days=d - 1)).weekday() in cw)) < 0.5
            for r in X['rows']:
                if r['diff'] is None: assert all(v is None for v in r['cat'].values()); continue   # 片方の週にない曜日は差を出さない
                assert abs(sum(v for v in r['cat'].values()) - r['diff']) < 0.5
        DM = js([('dowMatrix', [D[dept]['ALL'], '販売高', [dict(d0=p['d0'], d1=p['d1']) for p in WK], N])])[0]
        for i, r in enumerate(DM):
            ds = [d for d in range(1, N + 1) if (datetime.date(2026, MO_, 1) + datetime.timedelta(days=d - 1)).weekday() == i]
            if ds: assert abs(r['a26'] - sum(day[('ALL', '販売高', 2026, d)] for d in ds) / len(ds)) < 1e-6   # 月の初めの週はまだない曜日がある
            ds = [d for d in range(1, D['meta'].get('DIM', 31) + 1) if datetime.date(2025, MO_, d).weekday() == i]
            assert abs(r['a25'] - sum(day[('ALL', '販売高', 2025, d)] for d in ds) / len(ds)) < 1e-6
        calls = []; keys = []
        for sc in ['ALL'] + [s for s in SN.values() if s in D['meta']['stores']]:
            for met in ['販売高', '荒利益高']:
                calls += [('salesCalc', [D[dept][sc], met, 1, N, N]), ('catContrib', [D[dept][sc], met, D[dept]['cats']]), ('fcBacktest', [D[dept][sc], met, N, None])]
                keys.append((sc, met))
        res = js(calls)
        for i, (sc, met) in enumerate(keys):
            r, X, bt = res[3 * i], res[3 * i + 1], res[3 * i + 2]
            s26 = sum(day[(sc, met, 2026, d)] for d in range(1, N + 1)); s25 = sum(day[(sc, met, 2025, d)] for d in range(1, N + 1))
            rest = sum(day[(sc, met, 2025, d)] for d in range(N + 1, D['meta'].get('DIM', 31) + 1))
            assert abs(r['s26'] - s26) < 0.5 and abs(r['s25'] - s25) < 0.5, (dept, sc, met)
            assert abs(r['fc'] - (s26 + rest * s26 / s25)) < 0.5, (dept, sc, met)
            assert abs(r['s26'] - D[dept][sc]['kpi']['p26'][met]) < 0.5          # 日別の合計＝KPIの合計
            assert abs(X['t26'] - s26) < 0.5 and abs(X['t25'] - s25) < 0.5      # カテゴリーの合計＝全体
            for row in X['rows']:
                assert abs(row['b'] - cat[(sc, met, 2026, row['c'])]) < 0.5 and abs(row['a'] - cat[(sc, met, 2025, row['c'])]) < 0.5
            # 誤差の目安を Python でも計算し直す
            errs = []
            for k in range(7, N - 2):
                rr = sum(day[(sc, met, 2026, d)] for d in range(1, k + 1)) / sum(day[(sc, met, 2025, d)] for d in range(1, k + 1))
                p = sum(day[(sc, met, 2025, d)] * rr for d in range(k + 1, N + 1)); q = sum(day[(sc, met, 2026, d)] for d in range(k + 1, N + 1))
                errs.append(abs(p - q) / q * 100)
            if not errs: assert bt is None; n += 1; continue   # データが10日未満のときは誤差の目安を出さない
            assert abs(bt['mae'] - sum(errs) / len(errs)) < 1e-6 and bt['n'] == len(errs)
            n += 1
    print(f'      本物のCSVで {n} 通り（部門×店舗×指標）を照合')


if __name__ == '__main__':
    k = 0
    for name, fn in list(globals().items()):
        if name.startswith('test_') and callable(fn):
            fn(); k += 1; print('OK  ', name)
    print(f'{k} tests passed')
