"""可复现模拟数据。金额为未税人民币元。"""
from pathlib import Path
import random
import pandas as pd
from io import BytesIO

COLS={
'商品':'SKU 商品名',
'订单':'订单号 下单日 区域 渠道 整单运费',
'销售行':'行号 订单号 SKU 数量 未税净价 取消',
'履约':'履约号 行号 发货日 签收日 数量',
'成本':'月份 SKU 单位成本',
'退货':'退货号 履约号 验收日 数量 退款额 可入库',
'费用':'费用号 订单号 行号 归属日 类别 金额',
'期间费':'费用号 月份 类别 金额'}
KEYS={k:v.split() for k,v in COLS.items()}

def frames(rows):
    return {k:pd.DataFrame(rows.get(k,[]),columns=v) for k,v in KEYS.items()}

def workbook(data):
    f=BytesIO()
    with pd.ExcelWriter(f,engine='openpyxl') as w:
        for k,d in data.items():
            d.to_excel(w,sheet_name=k,index=False)
            s=w.sheets[k];s.freeze_panes='A2'
            for col in s.columns:
                s.column_dimensions[col[0].column_letter].width=20
    return f.getvalue()

def sample():
    rng=random.Random(5215)
    rows={k:[] for k in KEYS}
    rows['商品']=[['P01','Nova 手机'],['A02','Wave 耳机'],['W03','Pulse 手表']]
    for i,m in enumerate(['2026-10','2026-11','2026-12','2027-01']):
        nxt=['2026-11','2026-12','2027-01','2027-02'][i]
        for j,(sku,_) in enumerate(rows['商品']):
            rows['成本'].append([m,sku,[[2040,2100,2150,2130],[158,160,165,165],[430,430,420,425]][j][i]])
        rows['期间费'] += [[m+'-R',m,'办公与租金',16000],[m+'-M',m,'市场推广',[7800,8400,9500,8500][i]]]
        for j,qty in enumerate([[90,72,44],[100,80,50],[122,106,54],[130,101,60]][i]):
            sku=rows['商品'][j][0]
            price=[[3050,3000,2700,2780],[300,300,290,290],[690,690,690,699]][j][i]
            for n in range(qty):
                oid=f'{m}-{j}{n:03d}'
                day=rng.randint(1,24)
                dt=f'{m}-{day:02d}'
                ship=f'{m}-{day+1:02d}'
                sign=f'{m}-{day+3:02d}'
                if n==0:sign=nxt+'-02'
                channel=['直营','平台'][n%2]
                combo=(j==0 and n in (2,4))
                freight=22 if combo else (20 if j==0 else 9)
                rows['订单'].append([oid,dt,rng.choice(['华东','华南']),channel,freight])
                for index,(code,p) in enumerate([(sku,price)]+([('A02',300)] if combo else [])):
                    line=oid+str(index)
                    rows['销售行'].append([line,oid,code,1,p,0])
                    rows['履约'].append(['S'+line,line,ship,sign,1])
                    if n%2:rows['费用'].append(['C'+line,oid,line,sign,'佣金',round(p*.03,2)])
                    if n==4 and j==0 and not index:rows['费用'].append(['F'+line,oid,line,sign,'运费',18])
                    if n==1 or (n==3 and i==2):
                        rd=nxt+'-04'
                        rows['退货'].append(['R'+line,'S'+line,rd,1,p,1])
                        rows['费用'].append(['B'+line,oid,line,rd,'佣金返还',-round(p*.03,2)])
    all_data=frames(rows)
    # 每个批次按业务发生日切分，跨月签收的履约行在新月份更新
    def upto(month):
        dates=['','下单日','','发货日','月份','验收日','归属日','月份']
        out={k:(v[v[col].str[:7]<=month].copy() if col else v.copy()) for (k,v),col in zip(all_data.items(),dates)}
        out['销售行']=out['销售行'][out['销售行'].订单号.isin(out['订单'].订单号)]
        h=out['履约'];h.loc[h.签收日.str[:7]>month,'签收日']=''
        return out
    a,b=upto('2026-12'),upto('2027-01')
    delta={k:d[~d.merge(a[k],how='left',indicator=True)['_merge'].eq('both').to_numpy()] for k,d in b.items()}
    return a,delta

if __name__=='__main__':
    path=Path('samples');path.mkdir(exist_ok=True)
    a,d=sample()
    for name,data in [('三个月模拟业务',a),('新增月份_2027-01',d),('导入模板',frames({})),('异常_缺成本',dict(a,成本=a['成本'].iloc[:-1]))]:
        (path/(name+'.xlsx')).write_bytes(workbook(data))
