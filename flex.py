"""Local, versioned import of tabular Excel data. Monetary inputs stored as integer fen."""
import copy
import json
import re
from decimal import Decimal
from io import BytesIO
from datetime import datetime
from zipfile import ZipFile
import pandas as pd
import openpyxl
from engine import cents, split

ALIASES = {
'日期':'date|salesdate|日期|销售日期|业务日期|签收日|签收日期|signeddate|orderdate|下单日|发货日|月份|month|period',
'订单号':'orderid|orderno|订单编号|单号','行号':'lineid|lineno|业务行号|订单行号',
'SKU':'productid|商品编码|商品编号|货号','商品':'商品名|产品名称|产品|product|productname|商品名称',
'区域':'大区|region|地区','省份':'province|省|销售省份|销售地区','渠道':'销售渠道|channel|platform|平台',
'数量':'qty|quantity|件数|销量|签收量','金额':'revenue|netrevenue|sales|salesamount|销售额|净收入|未税净收入|销售金额|签收额|下单额|发货额|amount',
'净成本':'cogs|cost|成本|净销售成本|销售成本|总成本|revisedcogs',
'单位成本':'unitcost|单件成本','运费':'freight|shipping|商家运费|物流费','佣金':'commission|平台佣金|净佣金',
'期间费':'期间费用|expenses|opex','费用号':'expenseid|feeid|费用编号','退货额':'退款额|refund|退货金额'}
TYPES=['销售明细或月汇总','补充成本','补充订单费用','期间费用']
BASES=['签收净收入（已扣退货）','签收额（同时提供验收月退货额）','下单额','发货额','签收额（退货未知）']
MONEY=['金额','净成本','单位成本','运费','佣金','期间费','退货额']
def guess(s):
    k=re.sub(r'[ _()（）-]','',s).lower()
    return next((f for f,aliases in ALIASES.items() if k in [f.lower()]+aliases.split('|')),'忽略')

def sheets(raw):
    with ZipFile(BytesIO(raw)) as z:
        if sum(i.file_size for i in z.infolist())>100_000_000:
            raise ValueError('工作簿解压后超过 100 MB，请分批导入')
    book=openpyxl.load_workbook(BytesIO(raw),read_only=True,data_only=False,keep_links=False)
    try:
        out={}
        for s in book.worksheets:
            if s.sheet_state!='visible':continue
            if (s.max_column or 0)>200 or (s.max_row or 0)>100001:raise ValueError(s.title+' 超出 200 列或 10 万行')
            rows=[]
            for row in s.iter_rows():
                rows.append([None if c.value is None else str(c.value).strip() if c.data_type not in ('f','e') else '=异常公式或错误值' for c in row])
            if rows and any(any(r) for r in rows):out[s.title]=rows
        return out
    finally:book.close()

def parse_sheet(rows,header,fields,kind,unit,source):
    used=[k for k in fields if k!='忽略']
    if len(set(used))!=len(used):raise ValueError(source+' 有重复字段映射')
    if not used:raise ValueError(source+' 尚未匹配字段')
    out=[]
    for i,values in enumerate(rows[header:],header+1):
        if not any(values):continue
        ref=f'{source} · 第 {i} 行'
        d={k:v for k,v in zip(fields,values) if v and k!='忽略'}
        try:
            if not d or any(v.startswith('=') for v in d.values()):raise ValueError('请将公式转为数值，检查空行或错误单元格')
            if '日期' in d:
                v=d['日期'].replace('/','-').replace('年','-').replace('月','-').replace('日','').rstrip('-').strip()
                if not re.fullmatch(r'\d{4}-\d{1,2}(-\d{1,2})?( 00:00:00)?',v):raise ValueError('日期需为 YYYY-MM 或 YYYY-MM-DD')
                d['日期']=pd.Timestamp(v).strftime('%Y-%m-%d' if v.count('-')==2 else '%Y-%m')
            for k in MONEY+['数量']:
                if k not in d:continue
                s=d[k]
                if not re.fullmatch(r'[+-]?(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?',s):raise ValueError(k+' 格式错误')
                n=Decimal(s.replace(',',''))
                if k=='数量':
                    if n<0 or n!=int(n):raise ValueError('数量应为非负整数')
                    d[k]=int(n)
                else:
                    n*=unit
                    if n*100!=cents(n) or abs(n)>10**12:raise ValueError(k+' 超出范围或精度超过分')
                    d[k]=cents(n)
            if kind in (0,3) and '日期' not in d:raise ValueError('缺少日期或月份')
            if kind==0 and '金额' not in d:raise ValueError('缺少销售金额')
            if kind==0 and any(k in d for k in ('期间费','费用号')):raise ValueError('期间费应按月单独导入，避免重复')
            if kind==1 and not {'净成本','单位成本'}&d.keys():raise ValueError('缺少成本')
            if kind==2 and not {'运费','佣金'}&d.keys():raise ValueError('缺少订单费用')
            if kind==3:
                if '金额' in d and '期间费' not in d:d['期间费']=d.pop('金额')
                if '期间费' not in d:raise ValueError('缺少期间费用金额')
            if '净成本' in d and '单位成本' in d:raise ValueError('净成本与单位成本只能选一种')
            d['_src']=ref
            out.append((kind,d))
        except Exception as e:raise ValueError(ref+' · '+str(e)) from e
    if not out:raise ValueError(source+' 没有业务记录')
    return out

def empty():
    return {'sales':{},'period':{},'fees':{},'basis':None}

def key(r):
    if r.get('订单号') or r.get('行号'):
        fields=['订单号','行号'] if r.get('行号') else ['订单号','SKU' if 'SKU' in r else '商品']
    else:fields=['日期','SKU','商品','渠道','区域','省份']
    return json.dumps([(k,r.get(k,'')) for k in fields],ensure_ascii=False)

def merge_batch(old,records,basis):
    obj=copy.deepcopy(old)
    sales=obj['sales']
    changes=[]; seen=set();stats=[0,0,0]
    def put(row,k,v,src):
        mark=(id(row),k)
        if mark in seen:raise ValueError(src+' · 批次内重复业务键或金额字段 '+k)
        seen.add(mark)
        if k in row and row[k]==v:stats[2]+=1;return
        if k in row:
            changes.append(dict(记录=row.get('订单号') or row.get('费用号') or row.get('SKU','汇总'),
                                字段=k,原值=row[k]/100 if k in MONEY else row[k],新值=v/100 if k in MONEY else v,
                                差额=(v-row[k])/100 if k in MONEY else None,原来源=row['_refs'][k],新来源=src))
            stats[1]+=1
        else:stats[0]+=1
        row[k]=v;row['_refs'][k]=src
    index={}
    def candidates(d):
        k=next((k for k in ('行号','订单号','SKU','商品') if k in d),None)
        if not k:return sales.values()
        if k not in index:
            index[k]={}
            for r in sales.values():index[k].setdefault(r.get(k),[]).append(r)
        return index[k].get(d[k],[])
    for kind,d in sorted(records,key=lambda t:t[0]):
        src=d['_src'];m=d.get('日期','')[:7]
        if kind==0:
            if obj['basis'] is not None and obj['basis']!=basis:raise ValueError('该企业已使用另一收入口径，请核对或另建账套')
            obj['basis']=basis
            if basis==1 and '退货额' not in d:raise ValueError(src+' · 缺少验收月退货额，确无退货请填 0')
            if basis!=1 and '退货额' in d:raise ValueError(src+' · 当前口径不再扣退款，请忽略退货额列或调整口径')
            row=sales.setdefault(key(d),{'_refs':{}})
            if row.get('日期') and row['日期'][:7]!=m and '行号' not in d:
                raise ValueError(src+' · 同一订单跨月请提供不同业务行号，避免覆盖原销售月份')
            for k,v in d.items():
                if not k.startswith('_'):put(row,k,v,src)
        elif kind==3:
            pk=d.get('费用号') or m
            if any((k!=pk and (k==m or pk==m) and r['日期']==m) for k,r in obj['period'].items()):
                raise ValueError(src+' · 同月不能混合期间费汇总及明细')
            row=obj['period'].setdefault(pk,{'_refs':{}})
            for k,v in [('日期',m),('期间费',d['期间费']),('费用号',pk)]:put(row,k,v,src)
        else:
            selectors=[k for k in ('订单号','行号','SKU','商品','渠道','区域','省份') if k in d]
            if not selectors and not m:raise ValueError(src+' · 缺匹配键')
            rows=[r for r in candidates(d) if (not m or r['日期'][:7]==m) and all(r.get(k)==d[k] for k in selectors)]
            if not rows:raise ValueError(src+' · 未匹配到销售记录，请先补录或核实月份及业务键')
            if kind==2 and ('费用号' in d or len(rows)>1):
                if not d.get('订单号') or len({r['日期'][:7] for r in rows})!=1:raise ValueError(src+' · 订单费用需要同月订单号')
                pk=d.get('费用号') or '整单:'+d['订单号']
                row=obj['fees'].setdefault(pk,{'_refs':{}})
                for k in selectors+['费用号','运费','佣金']:
                    if k in d:put(row,k,d[k],src)
                put(row,'日期',rows[0]['日期'][:7],src)
                continue
            for k in (['净成本','单位成本'] if kind==1 else ['运费','佣金']):
                if k not in d:continue
                if len(rows)>1 and (k!='单位成本' or not m or not ('SKU' in d or '商品' in d)):
                    raise ValueError(src+' · 匹配多行，请补充行号。月度商品成本请使用单位成本')
                for row in rows:put(row,k,d[k],src)
    if not sales:raise ValueError('请先提供销售数据')
    grains={}
    for r in sales.values():
        m=r['日期'][:7]
        grain=('订单行' if '行号' in r else '订单' if '订单号' in r else
               ('日' if len(r['日期'])>7 else '月')+'汇总'+str(tuple(k for k in ('商品','SKU','渠道','区域','省份') if k in r)))
        if grains.setdefault(m,grain)!=grain:
            raise ValueError(m+' 同月销售来源粒度不同，请只保留一套汇总或明细，防止重复')
    for f in obj['period'].values():
        if f['日期'] not in grains:raise ValueError(f['日期']+' 期间费尚无对应销售月份，请核实后再补录')
    compute(obj)
    return obj,changes,stats

def compute(obj):
    rows=copy.deepcopy(list(obj['sales'].values()))
    pools={}
    by_order={}
    for i,r in enumerate(rows):by_order.setdefault(r.get('订单号'),[]).append((i,r))
    for f in obj['fees'].values():
        ix=tuple(i for i,r in by_order.get(f["订单号"],[]) if r['日期'][:7]==f['日期'] and all(r.get(k)==f[k] for k in ('订单号','行号','SKU','商品','渠道','区域','省份') if k in f))
        if not ix:raise ValueError('费用未匹配 '+str(f.get('费用号',f['订单号'])))
        for k in ['运费','佣金']:
            if k in f:pools.setdefault((ix,k),[]).append(f)
    for (ix,k),fs in sorted(pools.items(),key=lambda item:len(item[0][0])):
        total=sum(f[k] for f in fs)
        weights={i:max(0,rows[i]['金额']) for i in ix}
        known={i:rows[i][k] for i in ix if k in rows[i]}
        if known and (k!='运费' or len(known)==len(ix)):raise ValueError('订单费用在明细和汇总中重复，请核对 '+fs[0]['订单号'])
        if total<0 and known:raise ValueError('返还请按明细提供净额')
        if len(ix)==1:parts={ix[0]:total}
        else:parts={i:(-v if total<0 else v) for i,v in split(abs(total),weights,known).items()}
        for i,v in parts.items():
            rows[i][k]=v
            rows[i]['_refs'][k]='、'.join(f['_refs'][k] for f in fs)
    pg={}
    for f in obj['period'].values():pg[f['日期']]=pg.get(f['日期'],0)+f['期间费']
    out=[]
    for r in rows:
        if '单位成本' in r:
            if '净成本' in r or '数量' not in r:raise ValueError(r['_refs']['金额']+' · 单位成本需数量且不能重复提供净成本')
            r['净成本']=r['单位成本']*r['数量']
        base=obj['basis']
        n=r['金额']-r.get('退货额',0)
        g=n-r['净成本'] if base<2 and '净成本' in r else None
        cp=g-r['运费']-r['佣金'] if g is not None and '运费' in r and '佣金' in r else None
        out.append(dict(m=r['日期'][:7],date=r['日期'],id=r.get('订单号',''),sku=r.get('SKU',''),p=r.get('商品') or r.get('SKU','未提供商品'),
                        area=r.get('区域',''),prov=r.get('省份',''),ch=r.get('渠道',''),q=r.get('数量'),n=n,g=g,c=cp,
                        freight=r.get('运费'),fee=r.get('佣金'),refund=r.get('退货额'),src=' ｜ '.join(dict.fromkeys(r['_refs'].values()))))
    return out,pg

def label(base):
    return ['净收入','净收入','下单额','发货额','签收额'][base]

def totals(rows,pg):
    result={}
    for m in sorted(set(r['m'] for r in rows)):
        subset=[r for r in rows if r['m']==m]
        def total(k):
            return sum(r[k] for r in subset) if all(r[k] is not None for r in subset) else None
        n,g,c=map(total,['n','g','c'])
        result[m]=[n,100*g/n if g is not None and n>0 else None,c,c-pg[m] if c is not None and m in pg else None]
    return result
