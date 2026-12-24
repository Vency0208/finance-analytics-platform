from engine import *
from pathlib import Path
from sample import sample,workbook
import pytest
from pypdf import PdfReader

def test_allocation():
    w={'手机':3000,'耳机':300}
    assert split(2200,w,{})=={'手机':2000,'耳机':200}
    assert split(2200,w,{'手机':1800})['耳机']==400
    with pytest.raises(ValueError):split(2200,w,{'手机':2300})
    assert sum(split(5,dict(a=1,b=1,c=1),{}).values())==5

def test_pricing():
    assert price_plan(12,0,0,0,1,150000,18000)['qty']==14000
    assert price_plan(81,62,0,0,1,600,3000)['qty']==190
    assert price_plan(2700,2100,3,20,1,0,79000)['qty']==159
    assert price_plan(100,100,0,0,1,0,10)['qty'] is None
    assert price_plan(10,1,0,11,3,0,17)['qty']==5
    assert price_plan(90,62,0,0,1,600,3500)['qty']==147

def test_monthly():
    raw=frames({'商品':[['P','手机']],'订单':[['A','2026-12-30','东','平台',20]],
        '销售行':[['L','A','P',1,3000,0]],'履约':[['H','L','2026-12-31','2027-01-02',1]],
        '成本':[['2027-01','P',2100],['2027-02','P',2500]],'退货':[['R','H','2027-02-01',1,3000,1]],
        '费用':[['C','A','L','2027-01-02','佣金',90],['B','A','L','2027-02-01','佣金返还',-90]]})
    f=parse(workbook(raw));ev,err=account(f);assert not err
    sm=summary(ev,f['期间费'])
    assert sm.净收入.tolist()==[0,3000,-3000]
    assert sm.毛利.tolist()==[0,900,-900]
    assert sm.经营利润.sum()==-20
    f['退货'].loc[0,'数量']='2'
    assert account(f)[1]

def test_bridge():
    rows=[]
    for m,q,p,c in [('01',100,100,60),('02',120,90,62)]:
        rows.append(dict(月份=m,SKU='A',**dict.fromkeys(NUM,0))|dict(签收量=q,签收额=q*p,销售成本=q*c))
    sm=pd.DataFrame({'期间费用':[500,600],'经营利润':[3500,2760]},index=['01','02'])
    _,s=bridge(pd.DataFrame(rows),sm,'01','02')
    assert s[['销量','净价','单位成本','期间费用']].tolist()==[800,-1200,-240,-100]
    assert s.sum()==-740

def test_sample():
    a,b=[parse(workbook(x)) for x in sample()]
    f,t=merge(a,b)
    again,t=merge(f,b);assert t.新增.sum()+t.更新.sum()==0
    ev,err=account(again);assert err==[]
    sm=summary(ev,f['期间费']);assert len(sm)==4
    for i,j in zip(sm.index,sm.index[1:]):
        _,s=bridge(ev,sm,i,j)
        assert round(s.sum(),2)==round(sm.loc[j,'经营利润']-sm.loc[i,'经营利润'],2)
        assert abs(s.get('舍入差额',0))<.1
    assert account(parse(next(Path('samples').glob('异常*')).read_bytes()))[1]

def test_actual():
    if not all(next(Path('数据来源').rglob(p),None) for p in ('orders.csv','*2026Q3*英文.pdf','*completed.xlsx')):
        pytest.skip('独立验算需要未随代码发布的外部数据与课程文件')
    f=pd.read_csv(next(Path('数据来源').rglob('orders.csv')),dtype=str)
    assert f[f.order_date>='2024'].order_id.nunique()==514
    pdf=PdfReader(next(Path('数据来源').rglob('*2026Q3*英文.pdf')))
    for i,v in [(9,'45,578.6'),(11,'41,396.7'),(13,'4,181.9')]:
        assert v in pdf.pages[i-1].extract_text()
    assert round((5095.5-4181.9)/100,3)==9.136
    mq=pd.read_excel(next(Path('数据来源').rglob('*completed.xlsx')),sheet_name='Q1_Result')
    assert len(mq)==148
    assert mq['Order Number'].nunique()==148 and mq['Ordering Quantity'].sum()==1808
    assert round(mq.Bill.sum(),4)==41078.2071
