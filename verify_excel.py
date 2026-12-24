"""独立公式验算表，不调用看板计算代码。"""
from openpyxl import Workbook
from openpyxl.styles import Font,PatternFill,Alignment
from openpyxl.utils import get_column_letter
from pathlib import Path

w=Workbook()
s=w.active;s.title='利润归因'
for row in [
 ['模拟单品 / 零运费零佣金','基期','本期','变化','预期差额'],
 ['签收量',100,120,'=C2-B2',20],
 ['净价',100,90,'=C3-B3',-10],
 ['单位成本',60,62,'=C4-B4',2],
 ['期间费',500,600,'=C5-B5',100],
 ['净收入','=B2*B3','=C2*C3','=C6-B6',800],
 ['经营利润','=B2*(B3-B4)-B5','=C2*(C3-C4)-C5','=C7-B7',-740],
 ['销量影响',None,None,'=D2*(B3-B4)',800],
 ['净价影响',None,None,'=C2*D3',-1200],
 ['成本影响',None,None,'=-C2*D4',-240],
 ['费用影响',None,None,'=-D5',-100],
 ['未解释差额',None,None,'=D7-SUM(D8:D11)',0]]:s.append(row)
s=w.create_sheet('目标销量')
s.append(['项目 / 每单一件','MQ 作业','降价方案','手机方案'])
for row in [['目标利润',18000,3000,79000],['固定费',150000,600,0],['其他商品贡献',0,0,0],['净价',12,81,2700],['变动成本',0,62,2100],['佣金比例',0,0,.03],['每单运费',0,0,20]]:s.append(row)
s.append(['单位贡献']+[f'={c}5-{c}6-ROUND({c}5*{c}7,2)-{c}8' for c in 'BCD'])
s.append(['目标销量']+[f'=IF({c}2+{c}3<={c}4,0,IF({c}9>0,ROUNDUP(({c}2+{c}3-{c}4)/{c}9,0),"无法达成"))' for c in 'BCD'])
s.append(['预期',14000,190,159])
s.append(['说明','以12代替已知单位贡献','无其他费用','维持原100件贡献'])
s=w.create_sheet('真实财报核对')
for row in [['小米手机 / 人民币百万元','2025 Q3','2026 Q3','变动','公告页码'],['收入',45969,45578.6,'=C2-B2',9],['销售成本',40873.5,41396.7,'=C3-B3',11],['披露毛利',5095.5,4181.9,'=C4-B4',13],['差额应为零','=ROUND(B2-B3-B4,1)','=ROUND(C2-C3-C4,1)','=ROUND(D2-D3-D4,1)']]:s.append(row)
for s in w:
    s.freeze_panes='B2';s.sheet_view.showGridLines=False
    for j in range(1,s.max_column+1):s.column_dimensions[get_column_letter(j)].width=30 if j==1 else 25
    for row in s:
        for c in row:
            head=c.row==1
            c.fill=PatternFill('solid',fgColor='123849' if head else ('EAF6F3' if c.row%2==0 else 'F5F8FA'))
            c.font=Font(name='Microsoft YaHei',bold=head,color='FFFFFF' if head else ('08766C' if c.data_type=='f' else '163855'))
            c.alignment=Alignment(vertical='center',indent=1)
            if c.data_type=='f':c.number_format='#,##0.00;[Red](#,##0.00);0.00'
            s.row_dimensions[c.row].height=26
Path('reports').mkdir(exist_ok=True)
w.save('reports/独立验算.xlsx')
