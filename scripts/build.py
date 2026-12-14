import sys, pandas as pd, numpy as np, glob, json, datetime, os, sys
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# テスト用：DATA_DIR（CSVの場所）と OUT_FILE（出力先）を環境変数で差し替えられる
DATA_DIR=os.environ.get('DATA_DIR',os.path.join(ROOT,'data'))
OUT_FILE=os.environ.get('OUT_FILE',os.path.join(ROOT,'index.html'))
m=['販売数','販売高','廃棄数','廃棄高','荒利益高']
SN={'新御堂筋上新田':'上新田','吹田朝日町':'朝日町','豊中服部元町一丁目':'元町一','吹田豊津中学校前':'豊津中','吹田青山台三丁目':'青山台','箕面白島二丁目':'白島二','豊中原田南一丁目':'原田南'}
STORES=list(SN.values())
COV={}  # 部門ごとの「データがある日」（年・店舗・日）。欠損日と実績ゼロを区別するために使う
WXC=['天気','降水量','最高気温','最低気温','湿度']
import calendar
Y=int(os.environ.get('REPORT_YEAR','2026')); LY=Y-1
def _raw(files):
    dfs=[pd.read_csv(f,encoding='cp932',dtype=str) for f in files]
    df=pd.concat(dfs)
    for c in WXC:
        if c not in df.columns: df[c]=None
    return df[['年月日','店舗名','CLASS名','SUBCLASS名','商品名']+m+WXC]
RAW={'FF':_raw(sorted(glob.glob(os.path.join(DATA_DIR,'FF','*.csv')))),'厨房':_raw(sorted(glob.glob(os.path.join(DATA_DIR,'厨房','*.csv'))))}
# レポートから外す店舗（scripts/exclude_stores.txt）。全店の合計にも入れない
_exf=os.environ.get('EXCLUDE_STORES_FILE',os.path.join(ROOT,'scripts','exclude_stores.txt'))
EXCL_STORES={l.strip() for l in open(_exf,encoding='utf-8') if l.strip() and not l.startswith('#')} if os.path.exists(_exf) else set()
RAW={k:v[v.店舗名.map(SN).notna()&~v.店舗名.map(SN).isin(EXCL_STORES)] for k,v in RAW.items()}   # 担当の店舗だけ（CSVにほかの店が入っていても使わない）
# 対象の月：今年のCSVのうち、3日以上データがある一番新しい月（10月と11月のCSVが両方あれば11月）。
# 前の月のCSVは data/ に残しておいてよい（週別の前年比トレンドに使う。月の集計には入らない）。
# 新しい月がまだ1〜2日分しかないときは、前の月のまま（例：10/1〜31＋11/1 なら10月）。REPORT_MONTH で指定もできる
_d26=pd.to_datetime(pd.concat([RAW[k].年月日 for k in RAW]))
_dy=_d26[_d26.dt.year==Y].dt.normalize().drop_duplicates(); _bym=_dy.groupby(_dy.dt.month).size()
MO=int(os.environ.get('REPORT_MONTH') or max([mo for mo,n in _bym.items() if n>=3] or [_bym.index.max()]))
DIM=calendar.monthrange(Y,MO)[1]   # その月の日数（11月なら30）
PREVD=14; PREVF={}
def read(raw,catfn,key):
    df=raw.copy()
    for c in m: df[c]=pd.to_numeric(df[c].str.replace(',',''),errors='coerce').fillna(0)
    df['date']=pd.to_datetime(df['年月日']); df['year']=df.date.dt.year
    df=df[df.year.isin([Y,LY])]
    # 日付は「月の1日からの通し日数」で持つ（例：11/30＝30、12/1＝31）。翌月の日は週別の比較だけに使う
    df['d']=(df.date-pd.to_datetime(df.year.astype(str)+f'-{MO:02d}-01')).dt.days+1
    df=df[(df.d>=1-PREVD)&((df.year==Y)|(df.d<=DIM))]
    df['cat']=catfn(df); df['store']=df.店舗名.map(SN)
    COV[key]=set(zip(df.year,df.store,df.d))
    df=df[(df[m]!=0).any(axis=1)&df.cat.notna()]
    df=df.drop_duplicates(['年月日','店舗名','SUBCLASS名','商品名']+m)
    # 前の月の最後の2週間（d は 0 以下。11/30＝0）。月の最初の週が途中から始まるとき、レポートの「先週・今週」を月曜〜日曜で作るために使う
    PREVF[key]=df[df.d<1]
    return df[df.d>=1]
catmap={'販売）からあげクン他　ホット':'からあげクン','ホットＦＦ':'ホットFF','常温ＦＦ':'常温FF','販売）サーマル　常温':'サーマル常温','販売）マチカフェ':'マチカフェ','中華まん　什器販売':'中華まん'}
FF=read(RAW['FF'],lambda d:d.CLASS名.map(catmap),'FF')
KI=read(RAW['厨房'],lambda d:d.SUBCLASS名.where(d.SUBCLASS名.isin(['弁当','惣菜','調理パン'])),'厨房')
# 店舗はCSVに出てくる店だけ（SNの順）
STORES=[s for s in SN.values() if s in set(FF[(FF.year==Y)&(FF.d<=DIM)].store)|set(KI[(KI.year==Y)&(KI.d<=DIM)].store)]   # その月に今年のデータがある店
F=float
# 今年のデータが何日まであるか（FF・厨房で共通の日数）
N=int(min(FF[(FF.year==Y)&(FF.d<=DIM)].d.max(),KI[(KI.year==Y)&(KI.d<=DIM)].d.max()))
# 週別の比較で使う最後の日（11月の日を含む。10月の集計・前年比は N まで）
NX=int(min(FF[FF.year==Y].d.max(),KI[KI.year==Y].d.max()))
def DT(y,d): return datetime.date(y,MO,1)+datetime.timedelta(days=int(d)-1)
def DLAB(d): x=DT(Y,d); return f'{x.month}/{x.day}'
def RNG(d0,d1): a,b=DT(Y,d0),DT(Y,d1); return f'{a.month}/{a.day}〜{b.day}' if a.month==b.month else f'{a.month}/{a.day}〜{b.month}/{b.day}'
def is_we(y,d): return DT(y,d).weekday()>=5
def tot(x): s=x[m].sum(); return {k:F(s[k]) for k in m}
def clean(n): return ' '.join(n.replace('●','').replace('　',' ').split())
AL={'常温　カリパン　ＫＹ':'常温　カリパン　Ｙ','常温　ジャイアントポークフランク　１本':'ＨＯＴ　ジャイアントポークフランク','常温　なんこつ入りつくね棒　１本':'ＨＯＴ　なんこつ入りつくね棒　１本'}
# 祝日（日曜・祝日として扱う）。月をまたいでも使えるように年ごとに持つ
HOLIDAYS={2025:{(10,13):'スポーツの日',(11,3):'文化の日',(11,23):'勤労感謝の日',(11,24):'振替休日'},
          2026:{(10,12):'スポーツの日',(11,3):'文化の日',(11,23):'勤労感謝の日'},
          2027:{(1,1):'元日',(1,11):'成人の日'}}
def holmap(y):
    # 月の1日からの通し日数 → 祝日名（翌月の祝日も通し日数で持つ）
    return {(datetime.date(y,mo,dd)-datetime.date(y,MO,1)).days+1:n for (mo,dd),n in HOLIDAYS.get(y,{}).items() if datetime.date(y,mo,dd)>=datetime.date(y,MO,1)}
HOL_LY=holmap(LY); HOL={d:n for d,n in holmap(Y).items()}
EV={24:'クリスマスイブ',25:'クリスマス',31:'大晦日'} if MO==12 else {}   # 祝日ではないが売れ方が変わる日（仕込みカレンダーに表示）
# 天気：CSVの「天気・降水量・最高気温・最低気温・湿度」（日ごとに全店同じ値）。値がない日は None（0にしない）
def wxday(y):
    z=pd.concat([RAW[k] for k in RAW]); z=z[pd.to_datetime(z.年月日).dt.year==y].copy()
    z['d']=(pd.to_datetime(z.年月日)-pd.Timestamp(y,MO,1)).dt.days+1
    z=z[z.d>=1]   # 前の月の日は使わない
    out={}
    for c in WXC[1:]: z[c]=pd.to_numeric(z[c],errors='coerce')
    z['天気']=z['天気'].astype(str).str.strip("'* ").replace({'':None,'nan':None,'None':None})
    for d,g in z.groupby('d'):
        r={}
        for c,k in [('降水量','rain'),('最高気温','tmax'),('最低気温','tmin'),('湿度','hum')]:
            v=g[c].dropna(); r[k]=F(v.mode().iloc[0]) if len(v) else None
        v=g['天気'].dropna(); r['code']=v.mode().iloc[0] if len(v) else None
        out[int(d)]=r
    return out
WX_LY=wxday(LY); WX_Y=wxday(Y)
_gv=lambda W,d,k:(W.get(d) or {}).get(k)
rain=[_gv(WX_LY,d,'rain') for d in range(1,DIM+1)]; tmax=[_gv(WX_LY,d,'tmax') for d in range(1,DIM+1)]
# 欠けている日は前後の平均で埋める（回帰分析用。画面の表には値のある日だけ出す）
_fill=lambda a:list(pd.Series(a,dtype=float).interpolate(limit_direction='both').fillna(0))
rain=_fill(rain); tmax=_fill(tmax)
W=pd.DataFrame({'d':range(1,DIM+1),'rain':rain,'tmax':tmax})
W['wd']=[DT(LY,d).weekday() for d in W.d]
W['type']=np.where((W.wd==6)|W.d.isin(list(HOL_LY)),'日祝',np.where(W.wd==5,'土','平日')); W['wet']=W.rain>=2
RAIN26={d:v['rain'] for d,v in WX_Y.items() if v.get('rain') is not None}
TMAX26={d:v['tmax'] for d,v in WX_Y.items() if v.get('tmax') is not None}
# 天気予報（吹田市、tenki.jp）。新しい予報に更新するときは forecast.json を書き換える：{"issued":"11/9 11時発表","days":[[9,"晴",20,10],...]}
_fcp=os.path.join(DATA_DIR,'forecast.json')
if os.path.exists(_fcp):
    _fj=json.load(open(_fcp,encoding='utf-8')); FC_ISSUED=_fj['issued']
    # 日付は 23（今月の日）でも "12/1"（月/日）でもよい。翌月の日は今月1日からの通し日数（12/1 → 31）にする
    def _fcd(v):
        if isinstance(v,str) and '/' in v:
            mo,dd=map(int,v.split('/')); yy=Y+1 if mo<MO else Y
            return (datetime.date(yy,mo,dd)-datetime.date(Y,MO,1)).days+1
        return int(v)
    FC=[(_fcd(r[0]),)+tuple(r[1:]) for r in _fj['days']]
else: FC_ISSUED=''; FC=[]
fc={r[0]:r for r in FC}
def fx(series):
    X=pd.DataFrame({'c':1,'sat':(W.type=='土')*1,'sun':(W.type=='日祝')*1,'wet':W.wet*1,'t':W.tmax-25})
    b,*_=np.linalg.lstsq(X.values.astype(float),np.log(np.clip(series.values,0,None)+1),rcond=None)
    return dict(sat=F(np.exp(b[1])-1),sun=F(np.exp(b[2])-1),wet=F(np.exp(b[3])-1),t=F(np.exp(b[4])-1))

HOL26=set(HOL)
def is_off26(d): return DT(Y,d).weekday()>=5 or d in HOL26
def weekly(x,ns,cats):
    # 今年のデータを月曜始まりの週に分け、1店1日あたり（PSA/D）で比べる
    y=x[x.year==Y]
    days=sorted(int(v) for v in y.d.unique())
    wkof=lambda d:DT(Y,d).isocalendar()[1]
    weeks=[]
    for w in sorted({wkof(d) for d in days}):
        ds=[d for d in days if wkof(d)==w]
        mon=datetime.date.fromisocalendar(DT(Y,ds[0]).isocalendar()[0],w,1)
        def block(sel):
            sd=[d for d in ds if sel(d)]
            z=y[y.d.isin(sd)]
            def psa(zz,n):
                t=zz[m].sum(); dd=max(1,n)*ns
                o={k:F(t[k]/dd) for k in m}; o['wr']=F(t['廃棄数']/max(1,t['販売数']+t['廃棄数'])); return o
            out={'n':len(sd),'tot':psa(z,len(sd))}
            out['cat']={c:psa(z[z.cat==c],len(sd)) for c in cats}
            return out
        weeks.append(dict(label=f"{mon.month}/{mon.day}週",start=ds[0],end=ds[-1],
            first='月火水木金土日'[DT(Y,ds[0]).weekday()],last='月火水木金土日'[DT(Y,ds[-1]).weekday()],
            all=block(lambda d:True),wk=block(lambda d:not is_off26(d)),we=block(is_off26)))
    # 曜日別 PSA/D（販売高・荒利益高・廃棄高）
    byd={}
    for d in days:
        t=y[y.d==d][m].sum(); byd[d]={k:F(t[k]/ns) for k in m}
    return dict(weeks=weeks,byday=byd)

def dept(df,cats,excl,colors,ff,d0=1,d1=None,light=False,key=None):
    key=key or ('FF' if ff else '厨房')
    def has(y,stores,d): return any((y,s,d) in COV[key] for s in stores)
    d1=d1 or N; nd=d1-d0+1
    wdf=df[~df.cat.isin(excl)]
    def bycat(x):
        g=x.groupby('cat')[m].sum().reindex(cats).fillna(0); return {c:{k:F(g.loc[c,k]) for k in m} for c in cats}
    def scope(x,single,stores):
        y25=x[(x.year==LY)&(x.d>=1)]; y26all=x[x.year==Y]; y26=y26all[y26all.d.between(d0,d1)]; sp25=x[(x.year==LY)&x.d.between(d0,d1)]
        o={'kpi':{'p25':tot(sp25),'p26':tot(y26),'m25':tot(y25)}}
        # データがない日は None（グラフでは空白）。データがあって売れなかった日は 0
        o['daily25']={k:[F(v) if has(LY,stores,d) else None for d,v in y25.groupby('d')[k].sum().reindex(range(1,DIM+1),fill_value=0).items()] for k in ['荒利益高','廃棄高','販売数','販売高','廃棄数']}
        o['daily26']={k:[F(v) if has(Y,stores,d) else None for d,v in y26all.groupby('d')[k].sum().reindex(range(1,N+1),fill_value=0).items()] for k in ['荒利益高','廃棄高','販売数','販売高','廃棄数']}
        o['days']={'p26':sum(has(Y,stores,d) for d in range(d0,d1+1)),'p25':sum(has(LY,stores,d) for d in range(d0,d1+1))}
        # 日ごとの「データのある店舗数」。全店の日別は、一部の店舗しかない日を前年比・予測の計算から外すために使う
        o['cov26']=[sum((Y,s,d) in COV[key] for s in stores) for d in range(1,N+1)]
        # 曜日別の増減を見るための、今年のカテゴリー別の日別値（データがない日は None）
        g=y26all.groupby(['cat','d'])[['販売高','荒利益高','廃棄高']].sum()
        o['dcat26']={c:{k:[(F(g.loc[(c,d),k]) if (c,d) in g.index else (0.0 if has(Y,stores,d) else None)) for d in range(1,N+1)] for k in ['販売高','荒利益高','廃棄高']} for c in cats}
        o['cov25']=[sum((LY,s,d) in COV[key] for s in stores) for d in range(1,DIM+1)]
        o['nst']=len(stores)
        # 10月の後の日（週別の比較用）。ext26[指標][i] は N+1+i 日目
        if NX>N:
            o['ext26']={k:[F(y26all[y26all.d==d][k].sum()) if has(Y,stores,d) else None for d in range(N+1,NX+1)] for k in ['荒利益高','廃棄高','販売数','販売高','廃棄数']}
            o['extcov26']=[sum((Y,s,d) in COV[key] for s in stores) for d in range(N+1,NX+1)]
            o['extcat26']={c:{k:[(F(y26all[(y26all.d==d)&(y26all.cat==c)][k].sum()) if has(Y,stores,d) else None) for d in range(N+1,NX+1)] for k in ['販売高','荒利益高','廃棄高']} for c in cats}
        o['cat']={'p25':bycat(sp25),'p26':bycat(y26),'m25':bycat(y25)}
        nc=x[~x.cat.isin(excl)]
        a=nc[(nc.year==Y)&nc.d.between(d0,d1)]; b=nc[(nc.year==LY)&nc.d.between(d0,d1)]; mm=nc[(nc.year==LY)&(nc.d>=1)]
        p=a.groupby(['cat','商品名'])[m].sum()
        sd=a.groupby(['cat','商品名','store','d'])[['販売数','廃棄数']].sum(); sd=sd[sd.販売数+sd.廃棄数>0]
        p['sd']=sd.groupby(['cat','商品名']).size(); p['wsd']=sd.assign(z=sd.廃棄数>0).groupby(['cat','商品名']).z.sum()
        sdr=sd.reset_index(); sdr=sdr if {'cat','商品名','d'}<=set(sdr.columns) else pd.DataFrame(columns=['cat','商品名','store','d','販売数','廃棄数']); sdr['we']=pd.Series([is_we(Y,int(v)) for v in sdr.d],index=sdr.index,dtype=bool)
        p['wwk']=sdr[~sdr.we].groupby(['cat','商品名']).廃棄数.mean(); p['wwe']=sdr[sdr.we].groupby(['cat','商品名']).廃棄数.mean()
        pb=b.groupby('商品名')[m].sum(); pm=mm.groupby('商品名')[m].sum()
        rows=[]; minsold=3 if single else 10
        for (c,n),r in p.iterrows():
            if r.販売数+r.廃棄数<minsold or not r.sd>0: continue   # 販売・廃棄のある日がない（返品などで合計だけ残った）商品は出さない
            nl=AL.get(n,n) if ff else n
            wr=r.廃棄数/(r.販売数+r.廃棄数); so=1-r.wsd/r.sd; per=r.販売数/r.sd; wpd=r.廃棄数/r.sd
            if r.sd<3: v='hold'  # 販売日が少なく判断できない
            elif (wr>=0.15 and r.廃棄高>=(500 if single else 1000)) or (r.廃棄高>r.荒利益高*0.6 and r.廃棄高>=500): v='reduce'
            elif wr<=0.05 and so>=0.8 and per>=(4 if single else 2.5) and r.販売数>=(12 if single else 20): v='increase'
            elif wr>=0.10: v='watch'
            else: v='keep'
            lw=None
            if nl in pm.index and pm.loc[nl,'販売数']+pm.loc[nl,'廃棄数']>0: lw=F(pm.loc[nl,'廃棄数']/(pm.loc[nl,'販売数']+pm.loc[nl,'廃棄数']))
            rows.append(dict(cat=c,name=clean(n),amt=F(r.販売高),amt_ly=(F(pb.loc[nl,'販売高']) if nl in pb.index else None),sold=F(r.販売数),w=F(r.廃棄数),wy=F(r.廃棄高),gp=F(r.荒利益高),wr=F(wr),so=F(so),per=F(per),wpd=F(wpd),
                sd=int(r.sd),wsd=int(r.wsd),wwk=F(r.wwk) if r.wwk==r.wwk else 0.0,wwe=F(r.wwe) if r.wwe==r.wwe else 0.0,sold_ly=(F(pb.loc[nl,'販売数']) if nl in pb.index else None),w_ly=(F(pb.loc[nl,'廃棄数']) if nl in pb.index else None),alias=(nl!=n),ly_wr=lw,v=v))
        o['prod']=sorted(rows,key=lambda r:-r['gp'])
        l=mm.groupby(['cat','商品名'])[m].sum(); l=l[l.販売数+l.廃棄数>0]; l['wr']=l.廃棄数/(l.販売数+l.廃棄数)
        o['lesson']=[dict(cat=c,name=clean(n),wy=F(r.廃棄高),gp=F(r.荒利益高),wr=F(r.wr)) for (c,n),r in l.sort_values('廃棄高',ascending=False).head(10 if single else 12).iterrows()]
        sp=a.groupby(['store','cat','商品名'])[['販売数','廃棄数','廃棄高','荒利益高']].sum()
        dd=a.groupby(['store','cat','商品名','d'])[['販売数','廃棄数']].sum(); dd=dd[dd.販売数+dd.廃棄数>0]
        sp['days']=dd.groupby(['store','cat','商品名']).size()
        ddr=dd.reset_index(); ddr=ddr if {'store','cat','商品名','d'}<=set(ddr.columns) else pd.DataFrame(columns=['store','cat','商品名','d','販売数','廃棄数']); ddr['we']=pd.Series([is_we(Y,int(v)) for v in ddr.d],index=ddr.index,dtype=bool)
        sp['wwk']=ddr[~ddr.we].groupby(['store','cat','商品名']).廃棄数.mean(); sp['wwe']=ddr[ddr.we].groupby(['store','cat','商品名']).廃棄数.mean()
        sp['wmin']=ddr.groupby(['store','cat','商品名']).廃棄数.min(); sp['zd']=ddr.assign(z=ddr.廃棄数==0).groupby(['store','cat','商品名']).z.sum()
        inc=sp[(sp.廃棄数==0)&(sp.days>=max(min(4,nd),round(nd*0.8)))&(sp.販売数/sp.days>=(4 if ff else 2))]
        dec=sp[(sp.廃棄数/(sp.販売数+sp.廃棄数)>=0.2)&(sp.廃棄高>=(500 if single else 1000))]
        o['inc']=[dict(store=i[0],cat=i[1],name=clean(i[2]),per=F(r.販売数/r.days),gp=F(r.荒利益高)) for i,r in inc.sort_values('荒利益高',ascending=False).head(10).iterrows()]
        o['dec']=[dict(store=i[0],cat=i[1],name=clean(i[2]),per=F(r.販売数/r.days),wpd=F(r.廃棄数/r.days),wy=F(r.廃棄高),wr=F(r.廃棄数/(r.販売数+r.廃棄数)),wwk=F(r.wwk) if r.wwk==r.wwk else 0.0,wwe=F(r.wwe) if r.wwe==r.wwe else 0.0,zd=int(r.zd)) for i,r in dec.sort_values('廃棄高',ascending=False).head(10).iterrows()]
        o['wcat']={k:{c:F(v) for c,v in z.groupby('cat').廃棄高.sum().items()} for k,z in [('p26',a),('p25',b),('m25',mm)]}
        o['nc']={'p26':tot(a),'p25':tot(b),'m25':tot(mm)}
        if light: return o
        # weather / daytype
        yy=x[x.year==LY]; dd2=yy.groupby('d')[m].sum().reindex(range(1,DIM+1),fill_value=0)
        ncd=nc[nc.year==LY].groupby('d')[['販売数','廃棄数']].sum().reindex(range(1,DIM+1),fill_value=0)
        dd2['type']=W.type.values; dd2['wet']=W.wet.values
        g=dd2.groupby('type')[['荒利益高','廃棄高','販売高']].mean(); gw=dd2.groupby('wet')[['荒利益高','廃棄高','販売高']].mean()
        ng=ncd.assign(type=W.type.values).groupby('type').sum()
        ST={t:dict(amt=F(g.loc[t,'販売高']),gp=F(g.loc[t,'荒利益高']),idx=F(g.loc[t,'荒利益高']/g.loc['平日','荒利益高']),wy=F(g.loc[t,'廃棄高']),wr=F(ng.loc[t,'廃棄数']/max(1,ng.loc[t,'販売数']+ng.loc[t,'廃棄数']))) for t in ['平日','土','日祝']}
        # 雨の日・雨でない日の両方があるときだけ、雨の影響を出す（天気データがない・雨の日がない月は 0）
        if True in gw.index and False in gw.index:
            ST['wet']=dict(amt=F(gw.loc[True,'販売高']/gw.loc[False,'販売高']-1),gp=F(gw.loc[True,'荒利益高']/gw.loc[False,'荒利益高']-1),wy=F(gw.loc[True,'廃棄高']/max(1,gw.loc[False,'廃棄高'])-1))
        else: ST['wet']=dict(amt=0.0,gp=0.0,wy=0.0)
        o['st']=ST
        yoy=o['kpi']['p26']['荒利益高']/o['kpi']['p25']['荒利益高']; yoys=o['kpi']['p26']['販売高']/o['kpi']['p25']['販売高']
        cal=[]
        for d in range(N+1,DIM+1):
            dt=DT(Y,d); wd='月火水木金土日'[dt.weekday()]
            typ='日祝' if dt.weekday()==6 or d in HOL else '土' if dt.weekday()==5 else '平日'
            f=fc.get(d); wet=bool(f and f[3]>=50)
            idx=ST[typ]['idx']*(1+ST['wet']['gp'] if wet else 1)
            sig='risk' if wet or idx<=0.88 else 'chance' if idx>=1.08 else 'normal'
            cal.append(dict(d=d,wd=wd,typ=typ,hol=HOL.get(d) or EV.get(d),wx=f[1] if f else None,tmax=f[2] if f else None,pop=f[3] if f else None,wet=wet,idx=F(idx),exp=F(ST[typ]['gp']*(1+ST['wet']['gp'] if wet else 1)*yoy),exps=F(ST[typ]['amt']*(1+ST['wet']['amt'] if wet else 1)*yoys),sig=sig))
        o['cal']=cal
        o['wk']=weekly(x,1 if single else len(STORES),cats)
        return o
    out={'cats':cats,'excl':excl,'colors':colors,'ff':ff,'ALL':scope(df,False,STORES)}
    for s in STORES: out[s]=scope(df[df.store==s],True,[s])
    rg=lambda z:z.d.between(d0,d1)
    out['stores']={s:{'p26':tot(df[(df.store==s)&(df.year==Y)&rg(df)]),'p25':tot(df[(df.store==s)&(df.year==LY)&rg(df)]),
        'nc26':tot(wdf[(wdf.store==s)&(wdf.year==Y)&rg(wdf)]),'nc25':tot(wdf[(wdf.store==s)&(wdf.year==LY)&rg(wdf)]),
        'days26':sum(has(Y,[s],d) for d in range(d0,d1+1)),'days25':sum(has(LY,[s],d) for d in range(d0,d1+1))} for s in STORES}
    if light: return out
    y=df[df.year==LY]
    res={}
    for c in ['ALL']+cats:
        x=y if c=='ALL' else y[y.cat==c]
        dd=x.groupby('d')[['販売数','荒利益高']].sum().reindex(range(1,DIM+1),fill_value=0)
        res[c]={'qty':fx(dd.販売数),'gp':fx(dd.荒利益高)}
    tq=y.groupby('d').販売数.sum().reindex(range(1,DIM+1),fill_value=0)
    wx=dict(W=dict(d=list(W.d),tmax=tmax,rain=rain,wet=[bool(v) for v in W.wet],type=list(W.type),tq=[F(v) for v in tq]),res=res)
    if ff and 'マチカフェ' in cats:
        yy=y[y.cat=='マチカフェ'].copy(); yy['ice']=yy.商品名.str.contains('アイス')
        mc=yy.groupby(['d','ice']).販売数.sum().unstack().fillna(0).reindex(range(1,DIM+1),fill_value=0)
        wx['W']['ice']=[F(v) for v in mc[True]/(mc[True]+mc[False])]
        wx['corr']=F(np.corrcoef(tmax,wx['W']['ice'])[0,1])
    if ff and '中華まん' in cats:
        ch=y[y.cat=='中華まん'].groupby('d').販売数.sum().reindex(range(1,DIM+1),fill_value=0)
        wx['W']['chuka']=[F(v) for v in ch]
        wx['chukaCorr']=F(np.corrcoef(tmax,ch)[0,1])
        # 気温の区分：10月は 22℃・26℃ で区切る。ほかの月は前年の最高気温を3等分（各区分3日以上）して決める
        if MO==10: bands=[(0,22),(22,26),(26,40)]
        else:
            q1,q2=[int(round(v)) for v in np.quantile(W.tmax,[1/3,2/3])]
            if q2<=q1: q2=q1+1
            bands=[(-10,q1),(q1,q2),(q2,45)]
        wx['chukaBand']=[dict(lo=lo,hi=hi,n=int(((W.tmax>=lo)&(W.tmax<hi)).sum()),avg=F(ch[((W.tmax>=lo)&(W.tmax<hi)).values].mean())) for lo,hi in bands]
    if not ff:
        wx['corr']=F(np.corrcoef(tmax,tq)[0,1])
        # by category corr with tmax
        wx['catcorr']={c:F(np.corrcoef(tmax,y[y.cat==c].groupby('d').販売数.sum().reindex(range(1,DIM+1),fill_value=0))[0,1]) for c in cats}
    out['wx']=wx
    return out
def present(df,order):
    have=lambda y:set(df[df.year==y].cat.unique())
    return [c for c in order if c in have(LY) and c in have(Y)]
FFC=present(FF,['からあげクン','マチカフェ','ホットFF','常温FF','サーマル常温','中華まん'])
D={'FF':dept(FF,FFC,[c for c in ['マチカフェ'] if c in FFC],[],True),
   '厨房':dept(KI,['弁当','調理パン','惣菜'],[],['--c2','--c1','--c4'],False)}
WD='月火水木金土日'
def wcount(y): 
    ds=[DT(y,d) for d in range(1,N+1)]
    hol=set(HOL if y==Y else HOL_LY)  # 祝日も土日祝に含める
    return dict(we=sum(d.weekday()>=5 or (d-datetime.date(y,MO,1)).days+1 in hol for d in ds),first=WD[ds[0].weekday()],last=WD[ds[-1].weekday()])
D['meta']=dict(N=N,w26=wcount(Y),w25=wcount(LY),fc=FC_ISSUED,Y=Y,LY=LY,MO=MO,DIM=DIM,stores=STORES,sfull={v:k for k,v in SN.items() if v in STORES},
  hol26={str(d):n for d,n in HOL.items()},hol25={str(d):n for d,n in HOL_LY.items()},wxsrc='CSV（天気・降水量・最高／最低気温・湿度）',
  wx26=[dict(d=d,**{k:(WX_Y.get(d) or {}).get(k) for k in ['rain','tmax','tmin','hum','code']}) for d in range(1,max(N,NX)+1)],
  wx25=[dict(d=d,**{k:(WX_LY.get(d) or {}).get(k) for k in ['rain','tmax','tmin','hum','code']}) for d in range(1,DIM+1)],
  dropped=[c for c in ['マチカフェ','中華まん'] if c not in FFC])
# 期間（累計・週ごと）。週は月曜始まり。新しい週から順に並べる
def wd_of(d): return '月火水木金土日'[DT(Y,d).weekday()]
PERIODS=[dict(k='all',label='累計',d0=1,d1=N)]
for w in reversed(D['FF']['ALL']['wk']['weeks']):
    if w['start']>N: continue   # 翌月だけの週は入れない
    PERIODS.append(dict(k=f"w{w['start']}",label=w['label'],d0=w['start'],d1=min(w['end'],N)))   # 期間ボタンは10月の日だけ（前年比のため）
_W=PERIODS[1:]; _o=1 if len(_W)>1 and _W[0]['d1']-_W[0]['d0']+1<3 else 0   # 月末の3日未満の週（例：11/30だけ）は「今週」にしない
for i,pp in enumerate(_W): j=i-_o; pp['tag']='今週' if j==0 else '先週' if j==1 and pp['d1']-pp['d0']+1>=3 else ''   # 3日未満の端の週は「先週」と呼ばない
for pp in PERIODS:
    pp['n']=pp['d1']-pp['d0']+1; pp['range']=RNG(pp['d0'],pp['d1'])
    pp['first']=wd_of(pp['d0']); pp['last']=wd_of(pp['d1'])
    pp['we26']=sum(is_off26(d) for d in range(pp['d0'],pp['d1']+1)); pp['we25']=sum(DT(LY,d).weekday()>=5 or d in HOL_LY for d in range(pp['d0'],pp['d1']+1))
D['meta']['periods']=PERIODS
# 週別の比較（先週比・曜日別・週別グラフ）で使う週。11月の日まで含めた丸ごとの週
D['meta']['NX']=NX
D['meta']['weeks']=[dict(k=f"w{w['start']}",label=w['label'],d0=w['start'],d1=w['end'],range=RNG(w['start'],w['end']),n=w['end']-w['start']+1,first=w['first'],last=w['last']) for w in D['FF']['ALL']['wk']['weeks']]
# 10月をはみ出す週は、先週比の計算用に丸ごとの週でも集計しておく（前年比には使わない）
D['PW']={w['k']:{'FF':dept(FF,FFC,[c for c in ['マチカフェ'] if c in FFC],[],True,w['d0'],w['d1'],True),
                 '厨房':dept(KI,['弁当','調理パン','惣菜'],[],['--c2','--c1','--c4'],False,w['d0'],w['d1'],True)} for w in D['meta']['weeks'] if w['d1']>N}
# ===== 週別の前年比トレンド（月をまたいで、data/ にあるすべての週） =====
# 前年は「同じ日付」（2025/11/3 ↔ 2026/11/3）。今年・前年の両方にデータがある 店舗×日 だけで比べる。
# カテゴリーは、その週に今年・前年の両方で売上があるものだけ（片方のCSVがない週に前年比が大きくぶれないように）。
# 3日未満の週（月初の端など）は出さない。週は月曜始まり。ns／ns0＝1日あたりの店舗数（最多／最少）、sd＝比べた 店舗×日 の数。
# 廃棄高（w26/w25）は、廃棄が出ないカテゴリー（マチカフェ）を除く
def wtrend(raw,catfn,cats,excl=()):
    df=raw[['年月日','店舗名','CLASS名','SUBCLASS名','商品名']+m].copy()
    for c in m: df[c]=pd.to_numeric(df[c].astype(str).str.replace(',',''),errors='coerce').fillna(0)
    df['date']=pd.to_datetime(df['年月日']); df['year']=df.date.dt.year
    df['store']=df.店舗名.map(SN); df=df[df.year.isin([Y,LY])&df.store.isin(STORES)].copy()
    df['dd']=df.date.where(df.year==Y,df.date+pd.DateOffset(years=1))   # 前年の行は今年の同じ日付に合わせる
    cov={y:set(zip(g.store,g.dd)) for y,g in df.groupby('year')}
    both=cov.get(Y,set())&cov.get(LY,set())
    df['cat']=catfn(df)
    df=df[df.cat.isin(cats)&(df[m]!=0).any(axis=1)].drop_duplicates(['年月日','店舗名','SUBCLASS名','商品名']+m)
    df=df[[k in both for k in zip(df.store,df.dd)]].copy()
    df['wk']=df.dd-pd.to_timedelta(df.dd.dt.weekday,unit='D')
    out={}
    for sc in ['ALL']+STORES:
        bc=sorted((d,s) for s,d in both if sc=='ALL' or s==sc)
        x=df if sc=='ALL' else df[df.store==sc]
        rows=[]
        for wk in sorted({d-pd.Timedelta(days=d.weekday()) for d,_ in bc}):
            days=sorted({d for d,_ in bc if wk<=d<wk+pd.Timedelta(days=7)})
            if len(days)<3: continue
            g=x[x.wk==wk]
            cs=[c for c in cats if ((g.cat==c)&(g.year==Y)).any() and ((g.cat==c)&(g.year==LY)).any()]
            g=g[g.cat.isin(cs)]; a,b=days[0],days[-1]
            t=lambda y,k:F(g[g.year==y][k].sum()); gw=g[~g.cat.isin(excl)]; tw=lambda y:F(gw[gw.year==y]['廃棄高'].sum())
            rows.append(dict(k=wk.strftime('%Y-%m-%d'),label=f'{a.month}/{a.day}〜{b.month}/{b.day}',n=len(days),
                             ns=max(sum(1 for d,_ in bc if d==x) for x in days),ns0=min(sum(1 for d,_ in bc if d==x) for x in days),s26=t(Y,'販売高'),s25=t(LY,'販売高'),g26=t(Y,'荒利益高'),g25=t(LY,'荒利益高'),w26=tw(Y),w25=tw(LY),sd=sum(1 for d,_ in bc if a<=d<=b),
                             miss=[c for c in cats if c not in cs]))
        out[sc]=rows
    return out
# 単品×店舗×日（今年）：画面の「単品別 作成数・販売率・廃棄率」で、月・週・曜日ごとに足し合わせる。行＝[単品の番号, 店舗の番号, 日, 販売数, 廃棄数, 販売高, 廃棄高]
def pdays(df,cats):
    x=df[(df.year==Y)&(df.d<=N)&df.cat.isin(cats)].assign(nm=lambda z:z.商品名.map(lambda n:clean(str(n))))
    g=x.groupby(['cat','nm','store','d'])[['販売数','廃棄数','販売高','廃棄高']].sum().reset_index()
    g=g[(g.販売数!=0)|(g.廃棄数!=0)|(g.販売高!=0)]
    keys=list(dict.fromkeys(zip(g.cat,g.nm))); ki={k:i for i,k in enumerate(keys)}; si={s:i for i,s in enumerate(STORES)}
    R=lambda v:int(round(v)) if abs(v-round(v))<1e-9 else F(v)
    return dict(names=[n for c,n in keys],cats=[c for c,n in keys],
                rows=[[ki[(c,n)],si[st],int(d),R(a),R(b),R(e),R(f)] for c,n,st,d,a,b,e,f in zip(g.cat,g.nm,g.store,g.d,g.販売数,g.廃棄数,g.販売高,g.廃棄高)])
D['FF']['pdays']=pdays(FF,FFC); D['厨房']['pdays']=pdays(KI,['弁当','調理パン','惣菜'])
D['WTR']={'FF':wtrend(RAW['FF'],lambda d:d.CLASS名.map(catmap),FFC,['マチカフェ']),
          '厨房':wtrend(RAW['厨房'],lambda d:d.SUBCLASS名.where(d.SUBCLASS名.isin(['弁当','惣菜','調理パン'])),['弁当','調理パン','惣菜'])}
# ===== 来月の準備（前年の来月の実績） =====
# data/ に前年の来月（例：11月版なら前年12月）のCSVがあれば、来月の準備用に集計する。今年の来月の実績はまだないので、
# 「前年の来月の実績」と「前年の今月（全日）」だけを使う。見込みは画面側で 前年の来月 × 今月の前年比 として出す（参考値）。
NMO=MO%12+1; NLY=LY if MO<12 else LY+1; NY=NLY+1; NDIM=calendar.monthrange(NY,NMO)[1]
def nextm(raw,catfn,cats,excl):
    df=raw[['年月日','店舗名','CLASS名','SUBCLASS名','商品名']+m+[c for c in ['天気','最高気温','降水量'] if c in raw.columns]].copy()
    for c in m: df[c]=pd.to_numeric(df[c].astype(str).str.replace(',',''),errors='coerce').fillna(0)
    df['date']=pd.to_datetime(df['年月日']); df['store']=df.店舗名.map(SN); df=df[df.store.isin(STORES)]
    df['cat']=catfn(df)
    cur=df[(df.date.dt.year==LY)&(df.date.dt.month==MO)&df.cat.isin(cats)].drop_duplicates(['年月日','店舗名','SUBCLASS名','商品名']+m)
    nx=df[(df.date.dt.year==NLY)&(df.date.dt.month==NMO)].copy()
    if nx.empty: return None
    nx['d']=nx.date.dt.day; cov={d:g.store.nunique() for d,g in nx.groupby('d')}; covs={(s,d) for s,d in zip(nx.store,nx.d)}
    nx=nx[nx.cat.isin(cats)&(nx[m]!=0).any(axis=1)].drop_duplicates(['年月日','店舗名','SUBCLASS名','商品名']+m)
    out={}
    for sc in ['ALL']+STORES:
        x=nx if sc=='ALL' else nx[nx.store==sc]; c0=cur if sc=='ALL' else cur[cur.store==sc]; xn=x[~x.cat.isin(excl)]
        g=x.groupby('d')[m].sum(); gn=xn.groupby('d')[['販売数','廃棄数','廃棄高']].sum()
        cv=[(cov.get(d,0) if sc=='ALL' else int((sc,d) in covs)) for d in range(1,NDIM+1)]
        o=dict(cov=cv,daily={k:[F(g[k].get(d,0)) if cv[d-1] else None for d in range(1,NDIM+1)] for k in ['販売高','荒利益高','販売数']},
               ncd={k:[F(gn[k].get(d,0)) if cv[d-1] else None for d in range(1,NDIM+1)] for k in ['販売数','廃棄数','廃棄高']})
        o['cat']={c:{k:F(x[x.cat==c][k].sum()) for k in m} for c in cats}
        # 週ごとに見られるように、カテゴリー・単品の日別も持つ（単品は月の販売高の上位60）
        gc=x.groupby(['cat','d'])[['販売高','販売数','廃棄数','荒利益高']].sum()
        o['catd']={c:{k:[F(gc[k].get((c,d),0)) if cv[d-1] else None for d in range(1,NDIM+1)] for k in ['販売高','販売数','廃棄数','荒利益高']} for c in cats}
        x2=x.assign(nm=x.商品名.map(lambda n:' '.join(str(n).replace('●','').replace('　',' ').split())))
        tp=x2.groupby(['cat','nm']).販売高.sum().sort_values(ascending=False).head(60).index
        gp_=x2.groupby(['cat','nm','d'])[['販売数','販売高','廃棄数']].sum()
        o['prodd']=[dict(cat=c,name=n,**{kk:[int(round(gp_[k].get((c,n,d),0))) for d in range(1,NDIM+1)] for k,kk in [('販売数','sold'),('販売高','amt'),('廃棄数','w')]}) for c,n in tp]
        o['catCur']={c:F(c0[c0.cat==c]['販売高'].sum()) for c in cats}; o['curDays']=int(c0.date.dt.day.nunique())
        o['curTot']={k:F(c0[k].sum()) for k in ['販売高','荒利益高']}
        pr=x.groupby(['cat','商品名'])[['販売数','販売高','荒利益高','廃棄数','廃棄高']].sum().reset_index()
        pr['wr']=pr.廃棄数/(pr.販売数+pr.廃棄数).where(lambda v:v>0)
        pr=pr.sort_values('販売高',ascending=False).head(40)
        o['prod']=[dict(cat=r.cat,name=' '.join(str(r.商品名).replace('●','').replace('　',' ').split()),sold=F(r.販売数),amt=F(r.販売高),gp=F(r.荒利益高),w=F(r.廃棄数),wy=F(r.廃棄高),
                        wr=None if r.wr!=r.wr else F(r.wr)) for r in pr.itertuples() if r.cat not in excl or r.販売数>0]
        out[sc]=o
    # 天気（前年の来月）：その日に一番多いコード・最高気温・降水量
    wxs=[]
    if '天気' in nx.columns:
        w=df[(df.date.dt.year==NLY)&(df.date.dt.month==NMO)].copy(); w['d']=w.date.dt.day
        for d,gw in w.groupby('d'):
            cd=gw['天気'].astype(str).str.strip("'* ").str.zfill(3); cd=cd[cd.str.match(r'^\d{3}$')]
            tm=pd.to_numeric(gw['最高気温'],errors='coerce') if '最高気温' in gw else pd.Series(dtype=float)
            rn=pd.to_numeric(gw['降水量'],errors='coerce') if '降水量' in gw else pd.Series(dtype=float)
            wxs.append(dict(d=int(d),code=cd.mode().iloc[0] if len(cd) else None,tmax=None if tm.dropna().empty else F(tm.dropna().median()),rain=None if rn.dropna().empty else F(rn.dropna().median())))
    return dict(S=out,wx=wxs)
_nf=nextm(RAW['FF'],lambda d:d.CLASS名.map(catmap),FFC,['マチカフェ']); _nk=nextm(RAW['厨房'],lambda d:d.SUBCLASS名.where(d.SUBCLASS名.isin(['弁当','惣菜','調理パン'])),['弁当','調理パン','惣菜'],[])
D['NX']=None if not (_nf and _nk) else {'MO':NMO,'Y':NY,'LY':NLY,'DIM':NDIM,'curMO':MO,'wx':_nf['wx'],'FF':_nf['S'],'厨房':_nk['S']}
# 前年はその曜日タイプにほぼ売上がない（例：原田南の厨房は前年 日曜の販売なし）のに、今年は売れている → 仕込みカレンダーのその曜日は今年の今月の実績平均を使う（前年比はかけない）
T26={}
for dp in ['FF','厨房']:
    for sc in ['ALL']+STORES:
        o=D[dp].get(sc)
        if not o or 'cal' not in o: continue
        ST=o['st']; d26=o['daily26']['販売高']; g26=o['daily26']['荒利益高']; t26={}
        for t in ['平日','土','日祝']:
            ix=[i for i in range(N) if d26[i] is not None and o['cov26'][i] and ('日祝' if DT(Y,i+1).weekday()==6 or (i+1) in HOL else '土' if DT(Y,i+1).weekday()==5 else '平日')==t]
            t26[t]=(sum(d26[i] for i in ix)/len(ix),sum(g26[i] for i in ix)/len(ix),len(ix)) if ix else None
        T26[(dp,sc)]=t26
        fixN={t:t26[t] for t in ['土','日祝'] if t26[t] and t26['平日'] and ST[t]['amt']<0.2*ST['平日']['amt'] and t26[t][0]>=0.2*t26['平日'][0]}
        for r in o['cal']:
            if r['typ'] in fixN:
                wg=1+ST['wet']['gp'] if r['wet'] else 1; wa=1+ST['wet']['amt'] if r['wet'] else 1; v=fixN[r['typ']]
                r.update(exps=F(v[0]*wa),exp=F(v[1]*wg),idx=F(v[1]*wg/t26['平日'][1]),base=f'今年{MO}月の{r["typ"]}実績')
                r['sig']='risk' if r['wet'] or r['idx']<=0.88 else 'chance' if r['idx']>=1.08 else 'normal'
# 来週の仕込みカレンダーが月末をまたぐとき、翌月の日も入れる（前年の翌月の実績から。d は今月1日からの通し日数、m・dd は翌月の月日）
# 見込み＝前年の翌月の同じ曜日タイプの1日平均（12月は 12/24・25・29〜31 を除き、その日は前年の同じ日付）× 今月の前年比。指数は前年の翌月の平日を100%とする
if D['NX']:
    _SP=[24,25,29,30,31] if NMO==12 else []; _EVN={24:'クリスマスイブ',25:'クリスマス',31:'大晦日'} if NMO==12 else {}
    _HOLN={dd:n for (mo,dd),n in HOLIDAYS.get(NY,{}).items() if mo==NMO}; _HOLNL={dd for (mo,dd),n in HOLIDAYS.get(NLY,{}).items() if mo==NMO}
    def _ty(y,dd,hol): w=datetime.date(y,NMO,dd).weekday(); return '日祝' if w==6 or dd in hol else '土' if w==5 else '平日'
    for dp in ['FF','厨房']:
        for sc in ['ALL']+STORES:
            o=D[dp].get(sc); X=D['NX'][dp].get(sc)
            if not o or 'cal' not in o or not X: continue
            ST=o['st']; ds=X['daily']['販売高']; dg=X['daily']['荒利益高']
            t26=T26[(dp,sc)]; act=lambda t,ly,lyw: t26[t] and t26['平日'] and ly<0.2*lyw and t26[t][0]>=0.2*t26['平日'][0]
            yoy=o['kpi']['p26']['荒利益高']/o['kpi']['p25']['荒利益高']; yoys=o['kpi']['p26']['販売高']/o['kpi']['p25']['販売高']
            av={}
            for t in ['平日','土','日祝']:
                ix=[i for i in range(NDIM) if ds[i] is not None and (i+1) not in _SP and _ty(NLY,i+1,_HOLNL)==t]
                av[t]=(sum(ds[i] for i in ix)/len(ix),sum(dg[i] for i in ix)/len(ix)) if ix else None
            if not av['平日']: continue
            fix={t:t26[t] for t in ['土','日祝'] if (av[t] is None or act(t,av[t][0],av['平日'][0])) and act(t,0,1)}   # 翌月の日（前年の翌月で判断）
            X['tyfix']={('日' if t=='日祝' else t):dict(s=F(v[0]),g=F(v[1]),n=v[2]) for t,v in fix.items()}
            for dd in range(1,8):
                d=DIM+dd; typ=_ty(NY,dd,_HOLN); fx_=typ in fix and dd not in _SP
                b=(fix[typ][0],fix[typ][1]) if fx_ else (ds[dd-1],dg[dd-1]) if dd in _SP and ds[dd-1] is not None else av[typ]
                if not b: continue
                f=fc.get(d); wet=bool(f and f[3]>=50); wg=1+ST['wet']['gp'] if wet else 1; wa=1+ST['wet']['amt'] if wet else 1
                idx=b[1]*wg/(t26['平日'][1] if fx_ else av['平日'][1]); sig='risk' if wet or idx<=0.88 else 'chance' if idx>=1.08 else 'normal'
                o['cal'].append(dict(d=d,m=NMO,dd=dd,wd='月火水木金土日'[datetime.date(NY,NMO,dd).weekday()],typ=typ,hol=_HOLN.get(dd) or _EVN.get(dd),wx=f[1] if f else None,tmax=f[2] if f else None,pop=f[3] if f else None,
                                     wet=wet,idx=F(idx),exp=F(b[1]*wg*(1 if fx_ else yoy)),exps=F(b[0]*wa*(1 if fx_ else yoys)),sig=sig,base=f'今年{MO}月の{typ}実績' if fx_ else f'前年{NMO}月'))
D['meta']['built']=datetime.date.today().isoformat()   # ページを作った日（予測の更新日として表示）
# 改善候補（実績からの自動抽出。式は scripts/candidates.py）
# 2026年はジャイアントポークフランク・なんこつつくね棒がホットFF→常温FFへ移ったため、この2カテゴリーの前年比は確度を下げる
RECLASS={'ホットFF':'2026年に一部商品が常温FFへ分類変更された','常温FF':'2026年に一部商品がホットFFから分類変更された'} if (Y,MO)==(2026,10) else {}
D['meta']['reclass']=bool(RECLASS)   # 11月は前年（2025年11月）の時点で既に常温FFへ移っていたため、確度は下げない
from candidates import build as cand_build
WKS=[(w['start'],w['end']) for w in D['FF']['ALL']['wk']['weeks']]
D['cand']={pp['k']:{'FF':cand_build(FF[FF.cat.isin(FFC)],'FF',True,pp['d0'],pp['d1'],WKS,is_off26,clean,year=Y,reclass=RECLASS,month=MO),
                    '厨房':cand_build(KI,'厨房',False,pp['d0'],pp['d1'],WKS,is_off26,clean,year=Y,month=MO)} for pp in PERIODS}
# ===== 実施管理 =====
# 共有版：管理者が手元の data/actions.json に置いた実施記録を、ページに（暗号化して）同梱する。
# data/ は GitHub に上げないので、このファイルも公開されない。ページ側では読み取り専用。
ACT_FIELDS=['id','key','dept','store','cat','name','type','rec','basis','owner','plan_date','status','done_date','note','result_note','created_at','updated_at','updated_by']
ACT_STATUS=['未着手','実施中','完了','見送り']
def load_actions(path):
    if not os.path.exists(path): return None
    raw=json.load(open(path,encoding='utf-8'))
    items=raw.get('items',[]) if isinstance(raw,dict) else raw
    out=[]
    for r in items if isinstance(items,list) else []:
        if not isinstance(r,dict) or not r.get('id') or r.get('dept') not in ('FF','厨房'): continue
        r={k:r.get(k) for k in ACT_FIELDS}
        if r['status'] not in ACT_STATUS: r['status']='未着手'
        out.append(r)
    return dict(built=datetime.date.today().isoformat(),items=out)
D['actions_shared']=load_actions(os.path.join(DATA_DIR,'actions.json'))
# 実施前後の比較に使う日別データ（今年分）。候補と共有版に出てくる 店舗×単品／店舗×カテゴリー だけを入れる
def dkey(store,name,cat): return store+'|'+('cat:'+cat if str(name).endswith('（カテゴリー計）') else str(name))
def daily_table(df,dept):
    ks={dkey(c['store'],c['name'],c['cat']) for per in D['cand'].values() for c in per[dept]}
    ks|={dkey(r['store'],r['name'],r['cat']) for r in (D['actions_shared'] or {}).get('items',[]) if r['dept']==dept}
    y=df[df.year==Y].copy(); y['nm']=y.商品名.map(clean); out={}
    cols=['販売数','廃棄数','廃棄高','荒利益高','販売高']
    for keys,mk in [(['store','nm','d'],lambda st,x:st+'|'+x),(['store','cat','d'],lambda st,x:st+'|cat:'+x)]:
        for (st,x,d),r in y.groupby(keys)[cols].sum().iterrows():
            k=mk(st,x)
            if k in ks: out.setdefault(k,[]).append([int(d)]+[F(r[c]) for c in cols])
    return out
D['daily']={'FF':daily_table(FF[FF.cat.isin(FFC)],'FF'),'厨房':daily_table(KI,'厨房')}
D['P']={pp['k']:{'FF':dept(FF,FFC,[c for c in ['マチカフェ'] if c in FFC],[],True,pp['d0'],pp['d1'],True),
                 '厨房':dept(KI,['弁当','調理パン','惣菜'],[],['--c2','--c1','--c4'],False,pp['d0'],pp['d1'],True)} for pp in PERIODS[1:]}
# ===== レポート（PDF）用：月の最初の週が途中から始まり「先週」がないとき、前の月の日も入れて月曜〜日曜の先週・今週を作る =====
# 例：12/1〜6 のデータ → 今週＝11/30〜12/6、先週＝11/23〜29（前年は同じ日付）。ダッシュボードの期間ボタンは変えない
D['DP']=None
if not any(pp.get('tag')=='先週' for pp in PERIODS):
    c0=1-DT(Y,1).weekday(); c1=min(c0+6,N); p0,p1=c0-7,c0-1
    okd=lambda key,y,d0,d1: all(any((y,st,d) in COV[key] for st in STORES) for d in range(d0,d1+1))
    if p0>=1-PREVD and all(okd(k,y,p0,c1) for k in ['FF','厨房'] for y in [Y]) and all(okd(k,LY,p0,c1) for k in ['FF','厨房']):
        FFa=pd.concat([PREVF['FF'],FF]); KIa=pd.concat([PREVF['厨房'],KI])
        def _pp(k,tag,d0,d1):
            return dict(k=k,tag=tag,label=f"{DT(Y,d0).month}/{DT(Y,d0).day}週",d0=d0,d1=d1,n=d1-d0+1,range=RNG(d0,d1),first=wd_of(d0),last=wd_of(d1),
                        we26=sum(DT(Y,d).weekday()>=5 or DT(Y,d) in _HOLD[Y] for d in range(d0,d1+1)),we25=sum(DT(LY,d).weekday()>=5 or DT(LY,d) in _HOLD[LY] for d in range(d0,d1+1)))
        _HOLD={y:{datetime.date(y,mo,dd) for (mo,dd) in HOLIDAYS.get(y,{})} for y in [Y,LY]}
        DPER=[_pp('dcw','今週',c0,c1),_pp('dpw','先週',p0,p1)]
        D['DP']={'periods':DPER,'hol26':{str(d):HOLIDAYS[Y][(DT(Y,d).month,DT(Y,d).day)] for d in range(p0,1) if (DT(Y,d).month,DT(Y,d).day) in HOLIDAYS.get(Y,{})},
                 'P':{pp['k']:{'FF':dept(FFa,FFC,[c for c in ['マチカフェ'] if c in FFC],[],True,pp['d0'],pp['d1'],True),
                               '厨房':dept(KIa,['弁当','調理パン','惣菜'],[],['--c2','--c1','--c4'],False,pp['d0'],pp['d1'],True)} for pp in DPER}}
        # 前の月の日の日別の値（d：0以下）。レポートで今月の日別の配列の前につなげる
        prev={}
        for dp,df_,cats_,ex_ in [('FF',PREVF['FF'],FFC,['マチカフェ']),('厨房',PREVF['厨房'],['弁当','調理パン','惣菜'],[])]:
            prev[dp]={}
            for sc in ['ALL']+STORES:
                x=df_[(df_.year==Y)&df_.d.between(p0,0)]; x=x if sc=='ALL' else x[x.store==sc]; sts=STORES if sc=='ALL' else [sc]
                cv={d:sum((Y,st,d) in COV[dp] for st in sts) for d in range(p0,1)}
                g=x.groupby('d')[m].sum(); gc=x.groupby(['cat','d'])[['販売高','荒利益高','廃棄高','販売数']].sum(); xn=x[~x.cat.isin(ex_)].groupby('d')[['販売数','廃棄数']].sum()
                prev[dp][sc]=dict(cov26={str(d):cv[d] for d in cv},
                    daily26={k:{str(d):(F(g[k].get(d,0)) if cv[d] else None) for d in cv} for k in ['荒利益高','廃棄高','販売数','販売高','廃棄数']},
                    dcat26={c:{k:{str(d):(F(gc[k].get((c,d),0)) if cv[d] else None) for d in cv} for k in ['販売高','荒利益高','廃棄高','販売数']} for c in cats_},
                    ncd={k:{str(d):F(xn[k].get(d,0)) for d in cv} for k in ['販売数','廃棄数']})
        D['DP']['prev']=prev
tpl=open(os.path.join(ROOT,'scripts','template.html'),encoding='utf-8').read()
PW=os.environ.get('REPORT_PASSWORD','')
# 天気分析のサンプル数（注意書き用）
D['meta']['wxN']=dict(days=int(len(W)),wet=int(W.wet.sum()),sat=int((W.type=='土').sum()),sun=int((W.type=='日祝').sum()))
def clean_nan(o):
    # NaN・無限大は JSON にできないので None（欠損）にする
    if isinstance(o,float): return o if np.isfinite(o) else None
    if isinstance(o,dict): return {k:clean_nan(v) for k,v in o.items()}
    if isinstance(o,list): return [clean_nan(v) for v in o]
    return o
D=clean_nan(D)
if os.environ.get('DATA_ONLY'):   # 前の月のデータだけ作るとき（下の「前の月も見られるように」から呼ぶ）
    json.dump(D,open(os.environ['DATA_ONLY'],'w',encoding='utf-8'),ensure_ascii=False,allow_nan=False); sys.exit(0)
# 前の月も見られるように：今年のデータが3日以上ある月をそれぞれ作って D['months'] に入れる（画面上の「月」で切り替え）
import subprocess, tempfile
_mons=sorted(int(mo) for mo,n in _bym.items() if n>=3 and int(mo)<=MO)   # データのある月すべて（10月・11月・12月…）
D['months']={}
for mo in _mons:
    if mo==MO: continue
    with tempfile.TemporaryDirectory() as td:
        fp=os.path.join(td,'d.json'); env=dict(os.environ,REPORT_MONTH=str(mo),DATA_ONLY=fp); env.pop('REPORT_PASSWORD',None)
        subprocess.run([sys.executable,'-W','ignore',os.path.abspath(__file__)],env=env,check=True,stdout=subprocess.DEVNULL)
        Dm=json.load(open(fp,encoding='utf-8')); Dm['meta']['past']=True; D['months'][str(mo)]=Dm
D['meta']['monthList']=_mons
payload=json.dumps(D,ensure_ascii=False,allow_nan=False)
if PW:
    import base64, secrets, hashlib
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    it=1000000; salt=secrets.token_bytes(16); iv=secrets.token_bytes(12)
    key=hashlib.pbkdf2_hmac('sha256',PW.encode(),salt,it,32)
    import gzip
    ct=AESGCM(key).encrypt(iv,gzip.compress(payload.encode('utf-8'),9),None)   # 2か月分で大きいので圧縮してから暗号化（ブラウザで展開）
    e=lambda b:base64.b64encode(b).decode()
    tpl=tpl.replace('__ENC__',json.dumps({'s':e(salt),'i':e(iv),'c':e(ct),'it':it,'z':1})); payload='null'
    print('データをパスワードで暗号化しました')
else:
    tpl=tpl.replace('__ENC__','null')
    print('注意：REPORT_PASSWORD が未設定のため、暗号化していません（GitHubに上げないでください）')
head='<!doctype html>\n<html lang="ja">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n'
open(OUT_FILE,'w',encoding='utf-8').write(head+tpl.replace('__DATA__',payload).replace('<header class="band">','</head>\n<body>\n<header class="band">',1)+'\n</body>\n</html>\n')
print('index.html を更新しました')

