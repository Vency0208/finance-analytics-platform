import os
import streamlit as st
st.set_page_config(page_title='经营分析与财务决策',layout='wide')
from extra import *
import center
import flex
from overview import board,standard_data
from html import escape
st.markdown("""<style>
#MainMenu,footer,[data-testid=stToolbar]{display:none}
[data-testid=stHeader]{background:transparent;height:0}
@media(max-width:850px){[data-testid=stToolbar]{display:flex!important}[data-testid=stHeader]{height:42px;background:#f5f7fa}.block-container{padding-top:3.5rem!important}}
.block-container{padding:2rem 3.2% 4rem;max-width:1580px}
[data-testid=stSidebar]{background:#102d3a;max-width:232px;min-width:218px}
[data-testid=stSidebar] [data-testid=stSidebarContent]{padding:0 4px}
[data-testid=stSidebar] [data-testid=stSidebarUserContent]{padding-top:2.4rem}
[data-testid=stSidebar] p{color:#dce9ee}
[data-testid=stSidebar] button{background:transparent;border:0;text-align:left;justify-content:flex-start;padding:12px 16px}
[data-testid=stSidebar] button[kind=primary]{background:#087769}
[data-testid=stSidebar] button:hover{background:#24515c}
[data-testid=stSidebar] button p{font-size:15px;letter-spacing:1px}
[data-testid=stSidebar] button span{color:#c4e5e6}
[data-testid=stSidebar] button >div{justify-content:flex-start;width:100%}
.strip{margin-bottom:14px}
[data-testid=stLayoutWrapper]:has(>div>div[data-testid=stVerticalBlock]){background:white;border-radius:12px}
[data-testid=stMetric],[data-testid=stVerticalBlockBorderWrapper],div[data-testid=stLayoutWrapper]:has(>div>div.st-key-panel){background:white}
[data-testid=stMetric]{border-radius:13px;border:1px solid #e0e7ec;padding:14px 18px}
[data-testid=stMetricValue]{font-weight:650;letter-spacing:-.7px;font-size:clamp(20px,2vw,32px)}
[data-testid=stMetricLabel] p{color:#586e80;font-size:14px}
[data-testid=stVerticalBlock][style*="border:"]{background:white}
h1{font-size:1.85rem!important;padding:0 0 .4rem!important}
h3{font-size:1.04rem!important;letter-spacing:.3px;padding:0!important}
h4{font-size:.96rem!important}
.tag{font-size:11px;letter-spacing:2px;color:#087769;font-weight:700}
.strip{padding:14px 18px;background:#e6f3f1;border-left:4px solid #087769;border-radius:6px;font-size:14px;line-height:1.8}
.risk{background:#fff2e9;border-color:#d26532}
.row{display:flex;justify-content:space-between;padding:11px 0;border-bottom:1px solid #eaf0f4;font-size:14px}
</style>""",unsafe_allow_html=True)
ss=st.session_state
# Public hosting is safe by default. The local launcher explicitly opts into full mode.
PUBLIC_DEMO = os.getenv('FINANCE_PUBLIC_DEMO', '1') != '0'
pages=['经营总览','数据导入中心','小米经营分析','定价模拟','管理月报']
def go_page(n):
    ss.page=n;st.rerun()
with st.sidebar:
    st.markdown('<div style="color:white;font-size:19px;font-weight:650;margin:4px 0 24px">经营分析与财务决策</div>',unsafe_allow_html=True)
    for j,(name,icon) in enumerate(zip(pages,['dashboard','database','monitoring','calculate','description'])):
        if PUBLIC_DEMO and j in (1,2):continue
        if st.button(name,icon=f':material/{icon}:',width='stretch',type='primary' if ss.get('page',0)==j else 'secondary'):go_page(j)
    st.divider()
    if PUBLIC_DEMO:
        books=[];ledger=center.STANDARD
        st.caption('当前账套：模拟企业 / 标准八表')
        st.caption('公开演示 · 仅使用内置模拟数据')
        st.caption('方案仅保留在当前浏览器会话，不写入数据库。')
    else:
        books=center.companies()
        options=[center.STANDARD]+books
        if 'target' in ss:ss.ledger=ss.pop('target')
        if ss.get('ledger') not in options:ss.ledger=center.STANDARD
        ledger=st.selectbox('当前账套',options,key='ledger')
        st.caption('本地工作区  ·  V2.0')
    st.caption('消费电子  /  财务管理')
page=ss.get('page',0)
if PUBLIC_DEMO:
    if page not in (0,3,4):ss.page=page=0
    # Never query the app-wide ledger or history in public mode.
    raw=(S/'三个月模拟业务.xlsx').read_bytes()
    version,filename=sha(raw),'模拟企业'
else:
    version,filename,raw=latest()
f,ev,sm=current(raw)
names=dict(zip(f['商品'].SKU,f['商品'].商品名))
months=sm.index.tolist()
st.markdown('<div class="tag">'+['BUSINESS OVERVIEW','DATA CENTER','XIAOMI  /  FINANCIALS','PRICING LAB','MONTHLY REVIEW'][page]+'</div>',unsafe_allow_html=True)
if page in [1,2]:
    st.title(pages[page])
    if page==1:center.center(f,version,books,ledger)
    else:xiaomi()
    st.stop()
if ledger!=center.STANDARD:
    v,obj=center.snapshot(ledger)
    if page==0:center.show_book(ledger,obj,v)
    else:st.info('当前为灵活 Excel 账套。定价模拟和管理月报暂限标准八表，请在左侧切换账套。')
    st.stop()
if page==0:
    st.title('经营总览')
    st.caption(f'{filename}　/　标准八表　·　签收确认，退货当月冲减　·　人民币元　/　{version[:8]}')
    demo=sha(raw)==sha((S/'三个月模拟业务.xlsx').read_bytes())
    if demo:st.caption('演示账套 · 省份按模拟订单分配，仅用于地图试用。')
    board(*standard_data(f,ev,demo),key=version,standard=True)
    st.divider()
    st.subheader('订单追溯与利润归因')
    st.caption('以下为独立的月度核对工具，可自选两个期间。')
def choose(c,label,opts,key,default):
    if ss.get(key) not in opts:ss[key]=default
    def change():ss[key]=ss['_'+key]
    ss['_'+key]=ss[key]
    return c.selectbox(label,opts,key='_'+key,on_change=change)
left,base,now=st.columns([3,1,1])
b=choose(now,'本期',months[1:],'b',months[-1])
a=choose(base,'基期',months[:months.index(b)],'a',months[months.index(b)-1])
if page: left.title(pages[page])
left.caption(f'管理口径  ·  人民币元  /  {filename}  /  {version[:8]}  ·  已通过导入校验')
d,s=bridge(ev,sm,a,b)
x,y=sm.loc[a],sm.loc[b]
ids=list(d.index)
if ss.get('product') not in ids:ss.product=d.sum(axis=1).idxmin()
def money(z):return f'{z:,.2f}'
def pct(z):return '—' if pd.isna(z) else f'{z:.2%}'
def rate(z):return z.毛利/z.净收入 if z.净收入>0 else float('nan')
diff=y.经营利润-x.经营利润
worst=s.idxmin()
insight=f'经营利润较基期{"减少" if diff<0 else "增加"} {money(abs(diff))} 元。' if diff else '经营利润与基期持平。'
if s.min()<0:insight+=f'最大不利因素为{worst}，影响 {money(s.min())} 元。'
if s.max()>0:insight+=f'{s.idxmax()}带来 {money(s.max())} 元正向影响。'
def planlist():
    if PUBLIC_DEMO:return list(ss.get('demo_plans', []))
    with db() as con:
        return [json.loads(z[0]) for z in con.execute('SELECT body FROM plans ORDER BY ts DESC').fetchall()]
if page==0:
    st.markdown(f'<div class="strip {"risk" if diff<0 else ""}"><b>本月解读　</b>{escape(insight)}</div>',unsafe_allow_html=True)
    with st.expander('核对下单、发货、签收及退货  /  公司损益明细'):
        table(sm.reset_index())
        st.caption('三种业务时点不可相加。归因按总销量、组合、净价、单位成本依次替换，退货和费用另算。')
    st.subheader('追查变动')
    c1,c2,c3,c4=st.columns([1.3,1,1,1])
    factor=choose(c1,'影响因素',s.index.tolist(),'factor',worst)
    channel=choose(c2,'渠道',['全部']+sorted(ev.渠道.unique()),'channel','全部')
    region=choose(c3,'区域',['全部']+sorted(ev.区域.unique()),'region','全部')
    c4.write('')
    if c4.button('清除筛选',width='stretch'):
        ss.channel=ss.region='全部';ss.factor=worst;ss.last_click=None;st.rerun()
    if factor=='期间费用':
        st.info('期间费用属于全公司，不随渠道或区域分摊。')
        table(f['期间费'][f['期间费'].月份.isin([a,b])]);st.stop()
    if factor not in d:st.caption('分项保留两位小数后的尾差。');st.stop()
    sub=ev.copy()
    for col,val in [('渠道',channel),('区域',region)]:
        if val!='全部':sub=sub[sub[col]==val]
    dd,_=bridge(sub,sm,a,b)
    if dd.empty:st.warning('筛选范围内无订单');st.stop()
    detail=dd[[factor]].rename(columns={factor:factor+'影响'}).copy()
    for m in [a,b]:
        g=sub[sub.月份==m].groupby('SKU')[NUM+['净收入','贡献利润']].sum()
        detail[m+' 净价']=g.签收额/g.签收量.replace(0,float('nan'))
    detail['签收量']=g.签收量;detail['净收入']=g.净收入;detail['贡献利润']=g.贡献利润
    detail.insert(0,'商品',detail.index.map(names))
    detail=detail.sort_values(factor+'影响')
    st.caption('筛选仅作用于以下明细，按选中范围重新分解。公司指标保持不变。点击行查看订单。')
    choice=st.dataframe(detail.round(2).reset_index(),hide_index=True,width='stretch',selection_mode='single-row',on_select='rerun',key='rows'+factor+a+b+channel+region)
    code=detail.index[choice.selection.rows[0] if choice.selection.rows else 0]
    ss.product=code
    c,r=st.columns([3,1])
    c.subheader(names[code]+'  /  业务明细')
    if r.button('带入定价模拟 →',type='primary',width='stretch'):go_page(3)
    lines=sub[(sub.SKU==code)&sub.月份.isin([a,b])]
    order=st.selectbox('追踪订单（含其他月份及同单商品）',['全部']+sorted(lines.订单号.unique()))
    if order!='全部':lines=ev[ev.订单号==order]
    table(lines);csvdownload(lines,'下载明细','orders.csv')
    st.stop()
if page==3:
    labels={names[k]+' · '+k:k for k in ids}
    code=labels[choose(st,'目标商品',list(labels),'sku_'+ss.product,names[ss.product]+' · '+ss.product)]
    lines=ev[(ev.月份==b)&(ev.SKU==code)]
    q=int(lines.签收量.sum())
    if not q:st.warning('本期无正向签收，请切换月份或商品。');st.stop()
    p=lines.签收额.sum()/q
    cost=lines.销售成本.sum()/q
    fees=lines[lines.业务=='佣金'].佣金.sum()
    rate0=100*fees/lines.签收额.sum() if lines.签收额.sum() else 0
    freight=lines[lines.运费>0].运费.sum()/max(1,lines[lines.业务=='发货'].订单号.nunique())
    other=y.贡献利润-lines.贡献利润.sum()
    st.markdown(f'<div class="strip">本期签收 <b>{q}</b> 件　·　平均未税价 <b>{money(p)}</b> 元　·　公司经营利润 <b>{money(y.经营利润)}</b> 元</div>',unsafe_allow_html=True)
    st.caption('按全渠道产品汇总。假设其他产品贡献保持本期水平，未来不发生退货。成本初值取当期单位销售成本，请核实其中的变动部分。')
    l,r=st.columns([1,1])
    prefix=version+code+b
    def num(label,v,minv=0.,maxv=None):
        return st.number_input(label,min_value=minv,max_value=maxv,value=None if v is None else float(round(v,2)),key=prefix+label,placeholder='请输入金额' if '目标' in label else '留空表示未验证')
    with l.container(border=True):
        st.subheader('01　方案假设')
        goal=num('下月企业目标经营利润（元）',None)
        c1,c2=st.columns(2)
        with c1:
            price=num('新未税净价',p)
            fee=num('佣金率（%）',min(rate0,100),0.,100.)
            items=st.number_input('每单件数',min_value=1,value=1,key=prefix+'items')
            fixed=num('企业固定费用',y.期间费用)
        with c2:
            unit=num('单位变动成本',cost)
            freight=num('每单运费',freight)
            cap=st.number_input('可用产能（件）',min_value=0,value=None,key=prefix+'cap',placeholder='未验证')
            other=num('其他产品贡献',other,-1e12)
    with r.container(border=True):
        st.subheader('02　目标可行性')
        calc=price_plan(price,unit,fee,freight,items,fixed,goal or 0,other)
        qty=calc['qty']
        st.metric('满单时每件贡献（元）',money(calc['unit']))
        if goal is None:st.info('填写左侧目标利润后计算最低销量。')
        elif qty is None:st.error('单位贡献不为正，增加销量无法覆盖目标。')
        else:
            status='产能未验证' if cap is None else (f'产能不足，缺 {qty-cap} 件' if cap<qty else f'产能可覆盖，剩余 {cap-qty} 件')
            st.metric('下月最低销量（件）',f'{qty:,}',f'{qty-q:+,} 件较本期',delta_color='off')
            st.metric('对应企业经营利润（元）',money(calc['profit']))
            (st.warning if cap is None or cap<qty else st.success)(status)
            st.caption('最后一单不足整单也收取运费。销量门槛不等于需求预测。')
            if st.button('生成本次会话月报' if PUBLIC_DEMO else '保存方案并生成月报',type='primary',width='stretch'):
                plan=dict(version=version,a=a,b=b,sku=code,product=names[code],goal=goal,price=price,cost=unit,rate=fee,freight=freight,items=items,fixed=fixed,other=other,cap=cap,status=status,qty=int(qty),base=q,profit=calc['profit'],created=datetime.now().strftime('%Y-%m-%d %H:%M:%S'),channel=ss.get('channel','全部'),region=ss.get('region','全部'))
                if PUBLIC_DEMO:
                    ss.demo_plans=[plan]+ss.get('demo_plans',[])[:19]
                else:
                    with db() as con:con.execute('INSERT INTO plans VALUES (?,?,?)',[version,datetime.now(),json.dumps(plan,ensure_ascii=False)])
                go_page(4)
    st.stop()

plans=planlist()
matching=[z for z in plans if z['version']==version and z['a']==a and z['b']==b]
options=[z['created']+'  '+z['product']+'  ¥'+money(z['price']) for z in matching]
selected=st.selectbox('本次会话方案' if PUBLIC_DEMO else '本期已保存方案',options+['仅导出经营分析'])
pl=matching[options.index(selected)] if selected in options else None
if pl:
    action=f"评估{pl['product']}调至 {money(pl['price'])} 元的可行性，先核对需求和可用产能。"
    pricing=f"{pl['product']} · 企业目标 {money(pl['goal'])} 元 · 新净价 {money(pl['price'])} 元 · 需 {pl['qty']} 件（较本期 {pl['qty']-pl['base']:+} 件） · {pl['status']}。预计达到门槛时经营利润 {money(pl['profit'])} 元。"
    assumptions=f"成本 {pl['cost']} 元/件，佣金 {pl['rate']}%，运费 {pl['freight']} 元/单，每单 {pl['items']} 件，固定费 {pl['fixed']} 元，其他商品贡献 {pl['other']} 元。未假设新增退货。"
else:
    action='优先复核'+worst+'影响，核对对应业务记录。'
    pricing='本次未选定调价方案。';assumptions=''
act=st.text_input('拟采取的行动',action,max_chars=95,key='act'+selected+a+b)
follow=st.text_input('下月验证指标','实际签收量、单位贡献、退货金额和企业经营利润',max_chars=80)
def tr(k,v):return f'<tr><td>{escape(str(k))}</td><td>{escape(str(v))}</td></tr>'
parts=''.join(tr(k,f'{v:+,.2f}') for k,v in s.sort_values(key=abs,ascending=False).items() if v)
report=f"""<!doctype html><html lang="zh"><meta charset="UTF-8"><title>经营月报 {b}</title>
<style>@page{{size:A4;margin:12mm}}body{{max-width:720px;margin:auto;font:14px/1.55 'Microsoft YaHei',sans-serif;color:#173747}}h1{{border-bottom:3px solid #00796e;padding-bottom:10px}}h2{{color:#00796e;font-size:17px;margin:14px 0 6px}}table{{border-collapse:collapse;width:100%}}td{{border-bottom:1px solid #dae5ea;padding:3px}}td:last-child{{text-align:right}}small{{color:#476878}}p{{margin:6px 0;overflow-wrap:anywhere}}</style>
<body><h1>经营月报　{b}</h1><small>全公司 · {escape(filename)}　对比 {a}　人民币元　批次 {version[:12]}</small>
<h2>01　经营表现</h2><p>净收入 {money(y.净收入)}　毛利率 {pct(rate(y))}　贡献利润 {money(y.贡献利润)}　经营利润 {money(y.经营利润)}</p><p>{insight}</p>
<h2>02　利润变动分解</h2><table>{parts}{tr('合计',money(diff))}</table>
<h2>03　定价与行动</h2><p>{escape(pricing)}</p><small>{escape(assumptions)} 销量门槛不代表市场需求。</small><p>{escape(act)}</p>
<h2>04　下月验证</h2><p>{escape(follow)}</p><small>追查范围　{escape(str((pl or ss).get('channel','全部')))}渠道 / {escape(str((pl or ss).get('region','全部')))}区域　·　定价按全渠道产品测算　·　签收确认，退货当月冲减</small></body></html>"""
st.download_button('下载一页月报 · HTML',report.encode(),f'经营月报_{b}.html','text/html',type='primary')
st.caption('下载后打开文件，按 Ctrl + P 选择 A4 并保存为 PDF。')
st.markdown(insight)
table(s.rename('利润影响（元）').rename_axis('因素').reset_index())
st.write(pricing)
if plans:
    with st.expander('本次会话方案记录' if PUBLIC_DEMO else '全部方案记录 · 其他版本请重新测算'):
        table(pd.DataFrame(plans))
