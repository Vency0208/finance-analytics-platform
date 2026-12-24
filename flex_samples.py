"""Generate three separate practice uploads, entirely simulated."""
from pathlib import Path
from engine import parse,account
from sample import workbook
import pandas as pd

def build():
    root=Path('samples')
    f=parse((root/'三个月模拟业务.xlsx').read_bytes())
    ev,err=account(f)
    assert not err
    names=dict(zip(f['商品'].SKU,f['商品'].商品名))
    groups=ev.groupby(['月份','订单号','行号','SKU','渠道','区域'],as_index=False)[['签收量','净收入','毛利','运费','佣金']].sum().round(2)
    sales=[];fees=[]
    for i,r in enumerate(groups.itertuples()):
        places=['上海','江苏','浙江','安徽','福建','江西'] if r.区域=='华东' else ['广东','广西']
        line=r.月份+'-'+r.行号
        sales.append([r.月份,r.订单号,line,r.SKU,names[r.SKU],r.渠道,r.区域,places[i%len(places)],r.签收量,r.净收入,round(r.净收入-r.毛利,2)])
        fees.append([r.订单号,line,r.运费,r.佣金])
    targets=[r for r in sales if r[0]=='2026-12' and r[3]=='P01' and r[-1]==2150 and r[8]>0]
    first=targets[0]
    first[-1]=1000
    for r in targets[1:11]:r[-1]+=115
    df=pd.DataFrame(sales,columns='Month OrderID LineID SKU Product Channel Region Province Qty Revenue COGS'.split())
    costs=pd.DataFrame(fees,columns='OrderID LineID Freight Commission'.split())
    expenses=f['期间费'][['月份','费用号','金额']].copy()
    expenses.columns=['月份','费用号','期间费用']
    revision=pd.DataFrame([[first[1],first[2],1200]],columns=['OrderID','LineID','Revised COGS'])
    for name,frames in [('01_销售与成本',{'销售结算':df}),('02_订单及期间费',{'订单费用':costs,'期间费用':expenses}),('03_修订一笔成本',{'成本修订':revision})]:
        (root/('灵活'+name+'.xlsx')).write_bytes(workbook(frames))
if __name__=='__main__':build()
