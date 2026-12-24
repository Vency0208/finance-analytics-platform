from pathlib import Path
import flex as f
import pytest

def sample(i):
    data=f.sheets(next(Path('samples').glob(f'灵活0{i}*.xlsx')).read_bytes())
    return [item for s,rows in data.items() for item in f.parse_sheet(rows,1,[f.guess(x) for x in rows[0]],{'销售结算':0,'订单费用':2,'期间费用':3,'成本修订':1}[s],1,s)]

def test_pipeline():
    obj=f.empty()
    for i in range(1,4):
        rec=sample(i)
        obj,changes,_=f.merge_batch(obj,rec,0)
        n,rate,c,o=f.totals(*f.compute(obj))['2026-12']
        assert n==39432000
        if i==1:assert c is None and o is None
        if i==2:assert c==8448470 and o==5898470
        if i==3:assert c==8428470 and o==5878470 and changes[0]['差额']==200
        assert f.merge_batch(obj,rec,0)[2][:2]==[0,0]

def test_partial():
    r=(0,dict(订单号='A',日期='2026-03',金额=5000,_src='s'))
    a=f.merge_batch(f.empty(),[r],0)[0]
    assert f.totals(*f.compute(a))['2026-03']==[5000,None,None,None]
    with pytest.raises(ValueError):f.merge_batch(a,[r,r],0)
    with pytest.raises(ValueError):f.merge_batch(a,[(1,dict(订单号='X',净成本=123,_src='x'))],0)
    a=f.merge_batch(a,[(1,dict(订单号='A',净成本=3000,_src='c')),(2,dict(订单号='A',佣金=0,运费=0,_src='f'))],0)[0]
    assert f.totals(*f.compute(a))['2026-03']==[5000,40,2000,None]

def test_freight():
    rec=[(0,dict(订单号='A',行号=str(i),日期='2026-10',金额=n,_src='s')) for i,n in enumerate([1000,2000,3000])]
    rec[0][1]['运费']=50
    rec.append((2,dict(订单号='A',费用号='abc',运费=150,佣金=60,_src='f')))
    rows,_=f.compute(f.merge_batch(f.empty(),rec,0)[0])
    assert [r['freight'] for r in rows]==[50,40,60]
    assert [r['fee'] for r in rows]==[10,20,30]

def test_summary_not_added_to_detail():
    r=dict(日期='2026-01',金额=300,_src='s')
    old=f.merge_batch(f.empty(),[(0,r)],0)[0]
    with pytest.raises(ValueError):f.merge_batch(old,[(0,dict(r,订单号='A'))],0)
    assert f.totals(*f.compute(old))['2026-01'][0]==300

def test_monthly_unit_cost():
    r=dict(日期='2026-01',金额=300,数量=2,SKU='P',_src='s')
    obj=f.merge_batch(f.empty(),[(0,r),(1,dict(日期='2026-01',SKU='P',单位成本=60,_src='c'))],0)[0]
    assert f.compute(obj)[0][0]['g']==180

def test_stage():
    r=dict(日期='2026-01',金额=300,净成本=50,运费=0,佣金=0,_src='s')
    obj=f.merge_batch(f.empty(),[(0,r)],2)[0]
    assert f.totals(*f.compute(obj))['2026-01']==[300,None,None,None]
    with pytest.raises(ValueError):f.merge_batch(obj,[(0,r)],0)
