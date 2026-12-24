from pathlib import Path
import json
import zlib
import pandas as pd
import streamlit as st
from engine import cents
from flex import totals

ROOT=Path(__file__).parent

def standard_data(f,ev,demo=False):
    names=dict(zip(f['商品'].SKU,f['商品'].商品名))
    rows=[]
    refs={}
    for tbl,key in [('订单','订单号'),('履约','履约号'),('退货','退货号'),('费用','费用号')]:
        refs[tbl]={v:f'{tbl} · 第 {i} 行' for i,v in enumerate(f[tbl][key],2)}
    for r in ev.itertuples():
        tbl={'下单':'订单','签收':'履约','发货':'履约','退货':'退货','分摊运费':'订单'}.get(r.业务,'费用')
        places=['上海','江苏','浙江','安徽','福建','江西'] if r.区域=='华东' else ['广东','广西']
        province=places[zlib.crc32(r.订单号.encode())%len(places)] if demo else ''
        rows.append(dict(m=r.月份,date=r.日期,id=r.订单号,sku=r.SKU,p=names[r.SKU],ch=r.渠道,area=r.区域,prov=province,q=int(r.签收量),
                         n=cents(r.净收入),g=cents(r.毛利),c=cents(r.贡献利润),freight=cents(r.运费),fee=cents(r.佣金),
                         refund=cents(r.退货额),src=r.业务+' · '+refs[tbl].get(r.单据,r.单据)+' · '+r.行号))
    expenses={}
    for r in f['期间费'].itertuples():expenses[r.月份]=expenses.get(r.月份,0)+cents(r.金额)
    return rows,expenses

def board(rows,pg,metric='净收入',key='main',standard=False):
    geo=json.loads((ROOT/'provinces.json').read_text(encoding='utf8'))
    fields='m date id sku p ch area prov q n g c freight fee refund src'.split()
    payload=dict(rows=[[r[k] for k in fields] for r in rows],fields=fields,pg=pg,geo=geo,metric=metric,standard=standard)
    component=st.components.v2.component('operating_board',html='<div id="board"></div>',
        js=(ROOT/'board.js').read_text(encoding='utf8'),css=(ROOT/'board.css').read_text(encoding='utf8'))
    component(data=payload,key='board_'+key,height='content')
