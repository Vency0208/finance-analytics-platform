from decimal import Decimal, ROUND_HALF_UP
from collections import defaultdict
import pandas as pd
import duckdb
from sample import KEYS,frames
from io import BytesIO

def cents(x):
    d=Decimal(str(x))
    if not d.is_finite(): raise ValueError('金额非有限值')
    return int((d*100).quantize(Decimal('1'),rounding=ROUND_HALF_UP))

def split(total,weights,known):
    left=total-sum(known.values())
    missing=[k for k in weights if k not in known]
    denom=sum(weights[k] for k in missing)
    if left<0 or (left and denom<=0): raise ValueError('运费无法分摊，请核对明细和整单金额')
    out=dict(known)
    for k in missing:out[k]=left*weights[k]//denom if left else 0
    for k in sorted(missing,key=lambda k:(-(left*weights[k]%max(1,denom)),k))[:total-sum(out.values())]:
        out[k]+=1
    return out

def price_plan(price,cost,rate,shipping,items,fixed,target,other=0):
    if items<1 or price<0 or not 0<=rate<=100:raise ValueError('参数超出范围')
    before=cents(price)-cents(cost)-cents(Decimal(str(price))*Decimal(str(rate))/100)
    ship=cents(shipping); need=cents(target)+cents(fixed)-cents(other)
    batch=before*items-ship
    def gain(q):return before*q-ship*((q+items-1)//items)
    if need<=0:q=0
    elif batch<=0:q=None
    else:
        full=(need-1)//batch
        q=full*items+(need-full*batch+ship+before-1)//before
    return dict(unit=batch/100/items,qty=q,profit=None if q is None else (gain(q)+cents(other)-cents(fixed))/100)

def parse(raw):
    f=pd.read_excel(BytesIO(raw),sheet_name=None,dtype=str,keep_default_na=False)
    for k,cols in KEYS.items():
        if k not in f or not set(cols)<=set(f[k]): raise ValueError(f'{k} 工作表缺失或字段错误，需 {cols}')
        f[k]=f[k][cols].copy()
        for col in cols:
            f[k][col]=f[k][col].astype(str).str.strip()
            if col.endswith('日'):
                f[k][col]=f[k][col].str.replace(' 00:00:00$','',regex=True)
            if col=='月份':
                f[k][col]=f[k][col].str.replace('-01( 00:00:00)?$','',regex=True).where(f[k][col].str.len()>7,f[k][col])
            if f[k][col].str.startswith('=').any():raise ValueError('请粘贴为数值后导入')
    return f

def key(t):
    return ['月份','SKU'] if t=='成本' else [KEYS[t][0]]

def merge(old,new):
    out={};stats=[]
    for k in KEYS:
        idx=key(k)
        a,b=old[k],new[k]
        if b.duplicated(idx).any():raise ValueError(k+' 批次内重复主键')
        j=a.merge(b,on=idx,suffixes=('_旧','_新'))
        changes=sum(any(r[c+'_旧']!=r[c+'_新'] for c in KEYS[k] if c not in idx) for r in j.to_dict('records'))
        stats.append([k,len(b)-len(j),changes,len(j)-changes])
        out[k]=pd.concat([a,b],ignore_index=True).drop_duplicates(idx,keep='last').reset_index(drop=True)
    return out,pd.DataFrame(stats,columns=['表','新增','更新','未变'])

def check(f):
    issues=[]
    def bad(t,i,msg):issues.append([t,i+2,msg])
    for t,cols in KEYS.items():
        for i,r in f[t].iterrows():
            for c in cols:
                v=r[c]
                if not v:
                    if (t,c) not in [('履约','签收日'),('费用','行号'),('订单','整单运费')]:bad(t,i,c+'缺失')
                    continue
                try:
                    if c.endswith('日') or c=='月份':
                        if pd.Timestamp(v).strftime('%Y-%m' if c=='月份' else '%Y-%m-%d')!=v:raise ValueError()
                    elif c=='数量' and int(v)<1:raise ValueError()
                    elif c in ['取消','可入库'] and v not in ['0','1']:raise ValueError()
                    elif c in ['整单运费','未税净价','退款额','单位成本','金额']:
                        if cents(v)<0 and t!='费用':raise ValueError()
                        if Decimal(v)*100!=cents(v):raise ValueError()
                except Exception:bad(t,i,c+'格式或范围错误')
        for i in f[t].index[f[t].duplicated(key(t))]:bad(t,i,'主键重复')
    for t,c,ref in [('履约','行号','销售行'),('销售行','订单号','订单'),('销售行','SKU','商品'),('费用','订单号','订单'),('成本','SKU','商品'),('退货','履约号','履约')]:
        for i in f[t].index[~f[t][c].isin(f[ref][c])]:bad(t,i,c+'找不到原记录')
    for i in f['期间费'].index[f['期间费'].费用号.isin(f['费用'].费用号)]:bad('期间费',i,'与订单费用重复')
    return issues

NUM='下单额 发货额 签收量 签收额 销售成本 退货额 冲回成本 运费 佣金'.split()
def account(f):
    issues=check(f)
    if issues:return None,issues
    orders=f['订单'].set_index('订单号').to_dict('index')
    lines=f['销售行'].set_index('行号').to_dict('index')
    costs={(r.月份,r.SKU):cents(r.单位成本) for r in f['成本'].itertuples()}
    def bad(t,i,msg):issues.append([t,i+2,msg])
    events=[];weights=defaultdict(dict);known=defaultdict(dict)
    def event(l,date,kind,ref,**amounts):
        row=lines[l];o=orders[row['订单号']]
        events.append([date[:7],date,row['订单号'],l,row['SKU'],o['渠道'],o['区域'],kind,ref]+[amounts.get(n,0) for n in NUM])
    for l,r in lines.items():
        if r['取消']=='1':continue
        oid=r['订单号'];val=int(r['数量'])*cents(r['未税净价'])
        weights[oid][l]=val
        event(l,orders[oid]['下单日'],'下单',oid,下单额=val)
    shipped=defaultdict(int);signed={};shipdates={}
    for i,r in f['履约'].iterrows():
        l=r.行号;v=lines[l];q=int(r.数量);p=cents(v['未税净价']);shipped[l]+=q
        if v['取消']=='1' or shipped[l]>int(v['数量']) or r.发货日<orders[v['订单号']]['下单日'] or (r.签收日 and r.签收日<r.发货日):
            bad('履约',i,'取消、超量或日期顺序异常');continue
        event(l,r.发货日,'发货',r.履约号,发货额=q*p)
        shipdates[l]=min(shipdates.get(l,r.发货日),r.发货日)
        if r.签收日:
            c=costs.get((r.签收日[:7],v['SKU']))
            if c is None:bad('履约',i,f'{l} 缺少 {r.签收日[:7]} {v["SKU"]} 成本');continue
            event(l,r.签收日,'签收',r.履约号,签收量=q,签收额=q*p,销售成本=q*c)
            signed[r.履约号]=[l,r.签收日,q,p,c]
    for i,r in f['退货'].iterrows():
        q=int(r.数量)
        if r.履约号 not in signed:bad('退货',i,'无有效签收');continue
        l,date,qty,p,c=signed[r.履约号]
        if r.验收日<date or q>qty or r.可入库!='1' or cents(r.退款额)!=p*q:
            bad('退货',i,'日期、数量、金额或入库状态异常');continue
        signed[r.履约号][2]-=q
        event(l,r.验收日,'退货',r.履约号,退货额=p*q,冲回成本=q*c)
    for i,r in f['费用'].iterrows():
        oid=r.订单号;l=r.行号;a=cents(r.金额)
        if r.类别 not in ('佣金','运费','运费返还','佣金返还') or (a<0)!=r.类别.endswith('返还') or not weights[oid] or (l and l not in weights[oid]):
            bad('费用',i,'类型、符号或关联行无效');continue
        if r.类别=='运费':
            if not l:bad('费用',i,'整单运费填订单表，实际运费明细需行号');continue
            known[oid][l]=known[oid].get(l,0)+a
        parts={l:abs(a)} if l else split(abs(a),weights[oid],{})
        for k,x in parts.items():event(k,r.归属日,r.类别,r.费用号,**{r.类别[:2]:x if a>=0 else -x})
    for i,o in f['订单'].iterrows():
        oid=o.订单号; w=weights[oid]; k=known[oid]
        if not w:continue
        try:
            if o.整单运费=='' and len(w)!=len(k):raise ValueError('整单运费缺失且明细不全')
            total=cents(o.整单运费) if o.整单运费 else sum(k.values())
            for l,a in split(total,w,k).items():
                if l not in k and a and l in shipdates:event(l,shipdates[l],'分摊运费',oid,运费=a)
        except ValueError as e:bad('订单',i,str(e))
    if not events:bad('订单',0,'无有效明细')
    if issues:return None,issues
    ev=pd.DataFrame(events,columns='月份 日期 订单号 行号 SKU 渠道 区域 业务 单据'.split()+NUM)
    for n in NUM:
        if n!='签收量':ev[n]=ev[n]/100
    with duckdb.connect() as db:
        db.register('events',ev)
        ev=db.sql("""SELECT *, 签收额-退货额 AS 净收入, 签收额-销售成本-退货额+冲回成本 AS 毛利,
                  毛利-运费-佣金 AS 贡献利润 FROM events ORDER BY 日期,行号""").df()
    return ev,[]

def summary(ev,expenses):
    with duckdb.connect() as db:
        db.register('events',ev);db.register('fees',expenses)
        return db.sql("""WITH a AS (SELECT 月份, SUM(下单额) 下单额,SUM(发货额) 发货额,SUM(签收额) 签收额,
          SUM(退货额) 退货额,SUM(净收入) 净收入,SUM(毛利) 毛利,SUM(贡献利润) 贡献利润
          FROM events GROUP BY 月份), b AS (SELECT 月份,SUM(CAST(金额 AS DECIMAL(18,2))) 期间费用 FROM fees GROUP BY 月份)
          SELECT 月份,下单额,发货额,签收额,退货额,净收入,毛利,贡献利润,COALESCE(期间费用,0) 期间费用,
          贡献利润-COALESCE(期间费用,0) 经营利润 FROM a LEFT JOIN b USING(月份) ORDER BY 月份""").df().round(2).set_index('月份')

def bridge(ev,sm,a,b):
    base,now=[ev[ev.月份==m].groupby('SKU')[NUM].sum() for m in (a,b)]
    idx=base.index.union(now.index)
    x,y=[t.reindex(idx,fill_value=0) for t in (base,now)]
    d=pd.DataFrame(0.,index=idx,columns='销量 组合 净价 单位成本 新增及退出 退货 运费 佣金'.split())
    ok=(x.签收量>0)&(y.签收量>0)
    d['退货']=(y.冲回成本-y.退货额)-(x.冲回成本-x.退货额)
    for k in ['运费','佣金']:d[k]=x[k]-y[k]
    d.loc[~ok,'新增及退出']=((y.签收额-y.销售成本)-(x.签收额-x.销售成本))[~ok]
    if ok.any():
        x,y=x[ok],y[ok]
        q,r=x.签收量,y.签收量
        p,c=x.签收额/q,x.销售成本/q
        d.loc[ok,'销量']=(r.sum()-q.sum())*q/q.sum()*(p-c)
        d.loc[ok,'组合']=(r-r.sum()*q/q.sum())*(p-c)
        d.loc[ok,'净价']=y.签收额-r*p
        d.loc[ok,'单位成本']=r*c-y.销售成本
    d=d.round(2)
    s=d.sum();s['期间费用']=sm.loc[a,'期间费用']-sm.loc[b,'期间费用']
    diff=round(sm.loc[b,'经营利润']-sm.loc[a,'经营利润']-s.sum(),2)
    if diff:s['舍入差额']=diff
    return d,s.round(2)
