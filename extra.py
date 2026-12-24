from pathlib import Path
import pandas as pd
import streamlit as st
import plotly.graph_objects as go
from engine import *
from sample import workbook
import hashlib, json, html
from datetime import datetime
import uuid

import os
DB=Path(os.getenv('FINANCE_HOME','local'));DB.mkdir(exist_ok=True,parents=True)
S=Path('samples')
source=Path('数据来源')
def db():
    con=duckdb.connect(str(DB/'finance.duckdb'))
    con.execute("CREATE TABLE IF NOT EXISTS versions(id VARCHAR PRIMARY KEY, name VARCHAR, ts TIMESTAMP, source_hash VARCHAR, raw BLOB, original BLOB)")
    con.execute("CREATE TABLE IF NOT EXISTS plans(id VARCHAR, ts TIMESTAMP, body VARCHAR)")
    return con

def sha(raw):return hashlib.sha256(raw).hexdigest()
def latest():
    with db() as con:
        r=con.execute('SELECT id,name,raw FROM versions ORDER BY ts DESC LIMIT 1').fetchone()
    if r:return r
    raw=(S/'三个月模拟业务.xlsx').read_bytes()
    return sha(raw),'模拟企业',raw

@st.cache_data(show_spinner=False)
def current(raw):
    f=parse(raw)
    ev,errors=account(f)
    if errors:raise ValueError(str(errors[:3]))
    return f,ev,summary(ev,f['期间费'])

def table(df,**kwargs):
    st.dataframe(df,width='stretch',hide_index=True,**kwargs)
def csvdownload(df,title,file):
    export=df.copy()
    for c in export.select_dtypes(include=['str','object']):
        export[c]=export[c].apply(lambda x:"'"+x if isinstance(x,str) and x.startswith(('=','+','-','@')) else x)
    st.download_button(title,export.to_csv(index=False).encode('utf-8-sig'),file,'text/csv')

def imports(old,version):
    t,u,v=st.tabs(['模拟企业  /  导入','Amazon  /  交易核对','批次记录'])
    with t:
        st.subheader('导入业务工作簿')
        st.caption('先下载样例，新增月份按主键更新。修订不会移除旧行，整套替换可切换到新的独立账套。')
        for col,p in zip(st.columns(4),sorted(p for p in S.glob('*.xlsx') if not p.name.startswith('灵活'))):
            col.download_button(p.stem,p.read_bytes(),p.name)
        mode=st.radio('处理方式',['追加或按主键修订','整套替换'],horizontal=True)
        file=st.file_uploader('上传与模板一致的八表工作簿',type='xlsx')
        if file:
            try:
                raw=file.getvalue()
                with db() as con:
                    duplicate=con.execute("SELECT 1 FROM versions WHERE source_hash=? OR id=? LIMIT 1",[sha(raw),sha(raw)]).fetchone()
                if duplicate or sha(raw)==version:
                    st.info('所有记录均已存在于当前或历史批次，该文件不会重复入账。')
                    st.stop()
                new=parse(raw)
                preview,stats=merge(old,new)
                if mode=='整套替换':preview=new
                differences=[]
                for sheet in old:
                    keys=key(sheet)
                    a=old[sheet].set_index(keys).to_dict('index')
                    for row in new[sheet].to_dict('records'):
                        pk=tuple(row[k] for k in keys) if len(keys)>1 else row[keys[0]]
                        for k in row:
                            if pk in a and k not in keys and row[k]!=a[pk][k]:
                                differences.append([sheet,str(pk),k,a[pk][k],row[k]])
                table(stats if mode!='整套替换' else pd.DataFrame([[k,len(d)] for k,d in new.items()],columns=['工作表','行数']))
                keyname=st.selectbox('原始文件预览',list(new))
                table(new[keyname].head(20))
                ev,err=account(preview)
                if err:
                    st.error(f'{len(err)} 项异常，未更改当前批次。行号按合并后的工作表计算。')
                    e=pd.DataFrame(err,columns=['表','工作表行','原因']);table(e)
                    csvdownload(e,'下载异常明细','issues.csv')
                elif not stats[['新增','更新']].to_numpy().sum() and mode!='整套替换':
                    st.info('所有记录均已存在，本次不会重复入账。')
                else:
                    result=summary(ev,preview['期间费'])
                    table(result.reset_index())
                    tag=sha(raw)+mode+version
                    missing=set(result.index)-set(preview['期间费'].月份)
                    ok=True
                    if differences:
                        st.caption('同键差异　·　请核对原值与新值')
                        table(pd.DataFrame(differences,columns=['表','原记录','字段','原值','新值']))
                        prior=current(workbook(old))[2]
                        table((result[['净收入','毛利','贡献利润','经营利润']]-prior[['净收入','毛利','贡献利润','经营利润']]).round(2).reset_index())
                        ok=st.checkbox('已核对差异与利润影响，同意更新',key='approve'+tag)
                    if missing:
                        ok=st.checkbox('确认这些月份的期间费确为零：'+', '.join(sorted(missing)),key='zero'+tag) and ok
                    if mode=='整套替换':
                        ok=st.checkbox('确认将当前标准账套切换到此完整工作簿',key='replace'+tag) and ok
                    if len(result)<2:st.warning('请至少提供两个可比较的月份。')
                    elif st.button('确认启用以上数据',type='primary',disabled=not ok):
                        if latest()[0]!=version:
                            st.warning('当前批次已更新，请刷新后重新核对。')
                            st.stop()
                        data=workbook(preview)
                        vid=uuid.uuid4().hex
                        with db() as con:
                            con.execute("INSERT INTO versions VALUES (?,?,?,?,?,?)",[vid,file.name,datetime.now(),sha(raw),data,raw])
                        st.session_state.clear();st.rerun()
            except Exception as ex:st.error('文件未导入 · '+str(ex))
    with u:
        st.subheader('购买记录核对')
        st.caption('DataHive 公开购买样本 · 美元 · 按下单日 · 仅做价税检查，不计入模拟利润。')
        upl=st.file_uploader('可选：替换为同结构 CSV',type='csv')
        try:
            data=pd.read_csv(upl or source/'02_Amazon订单/orders.csv',dtype=str)
            data=data[['order_id','order_date','asin','product_name','currency','quantity','unit_price','unit_price_tax','total_amount']].copy()
            data['order_date']=pd.to_datetime(data.order_date)
            if st.checkbox('仅看 2024 年以来',True):data=data[data.order_date>='2024-01-01'].copy()
            for k in ['quantity','unit_price','unit_price_tax','total_amount']:data[k]=pd.to_numeric(data[k],errors='coerce')
            data['价税差额']=(data.total_amount-data.quantity*(data.unit_price+data.unit_price_tax)).round(2)
            data['需复核']=data.duplicated(keep=False)|data.isna().any(axis=1)|(data.价税差额!=0)|(data.currency!='USD')
            data['分类建议']='其他或待核'
            def mask(p):return data.product_name.str.contains(p,case=False,na=False)
            data.loc[mask('iphone|smartphone|cell phone|headphones|earbuds|wireless mouse|keyboard'),'分类建议']='电子整机候选'
            data.loc[mask('case |protector|adapter|cable|charger|ear tips|eartips|replacement|compatible with|for iphone|screwdriver|phone wallet'),'分类建议']='配件候选'
            for c,k,x in zip(st.columns(3),['全品类记录','独立订单','待核对行'],[len(data),data.order_id.nunique(),data.需复核.sum()]):c.metric(k,str(x))
            st.caption('价税差额 = 总额 − 数量 ×（未税单价 + 单位税额）。优惠或运费可能引起差额。商品名称仅供初筛，请按 ASIN 复核。')
            cat=st.selectbox('分类',['全部']+list(data.分类建议.unique()))
            if cat!='全部':data=data[data.分类建议==cat]
            if st.checkbox('仅显示待核对行'):data=data[data.需复核]
            table(data);csvdownload(data,'下载当前核对结果','amazon_check.csv')
        except Exception as ex:st.error('CSV 字段或日期有误 '+str(ex))
    with v:
        st.caption('当前版本 '+version[:12])
        with db() as con:
            table(con.sql('SELECT name 文件名,ts 时间,id 版本,source_hash 源文件摘要 FROM versions ORDER BY ts DESC').df())
        st.download_button('下载当前完整工作簿',workbook(old),'当前数据.xlsx')
        with db() as con:
            versions=con.execute('SELECT id,name,ts FROM versions ORDER BY ts DESC').fetchall()
        if versions:
            choices={i:str(t)[:19]+' · '+n for i,n,t in versions if i!=version}
            sample=(S/'三个月模拟业务.xlsx').read_bytes()
            choices[sha(sample)]='初始模拟数据'
            prev=st.selectbox('恢复标准八表版本',list(choices),format_func=choices.get)
            if prev==sha(sample):data=sample
            else:
                with db() as con:data=con.execute('SELECT raw FROM versions WHERE id=?',[prev]).fetchone()[0]
            if st.checkbox('保留已有历史并恢复此版本',key=prev+version) and st.button('确认恢复标准账套'):
                if latest()[0]!=version:st.error('批次已变化，请刷新');st.stop()
                with db() as con:con.execute('INSERT INTO versions VALUES(?,?,?,?,?,?)',[uuid.uuid4().hex,'恢复 '+choices[prev],datetime.now(),sha(data),data,data])
                st.session_state.clear();st.rerun()

def xiaomi():
    st.caption('真实公开披露   /   智能手机业务   /   人民币百万元   /   2026 Q3 对比 2025 Q3')
    src=next(source.rglob('*2026Q3*英文.pdf'),None)
    if src is None:
        st.info('本地缺少小米英文业绩公告。将文件放入「数据来源」目录，文件名需包含 2026Q3，且以「英文.pdf」结尾。')
        return
    from pypdf import PdfReader
    import re
    @st.cache_data(show_spinner=False)
    def read_pdf(raw):
        pdf=PdfReader(BytesIO(raw));out=[]
        for n in [9,11,13]:
            line=next(l for l in pdf.pages[n-1].extract_text().splitlines() if 'Smartphones' in l and '%' in l and ',' in l)
            values=re.findall(r'[\d,]+\.\d+',line)
            out.append([float(values[j].replace(',','')) for j in [0,2]])
        return out
    try:
        rev,cost,gp=read_pdf(src.read_bytes())
        assert all(abs(a-b-c)<.11 for a,b,c in zip(rev,cost,gp))
    except Exception as ex:
        st.error('原始财报核验失败，请核对文件 '+str(ex));return
    frame=pd.DataFrame({'指标':['出货量（百万台）','平均售价（元）','收入','销售成本','毛利','毛利率（%）'],'2025 Q3':[43.3,1062.8,rev[1],cost[1],gp[1],100*gp[1]/rev[1]],'2026 Q3':[30.7,1486.1,rev[0],cost[0],gp[0],100*gp[0]/rev[0]]})
    for col,k,val,delta in zip(st.columns(4),['平均售价','出货量','手机毛利率','毛利变动'],['¥1,486.1','3,070 万台','9.2%',f'{(gp[0]-gp[1])/100:.3f} 亿元'],['39.8%','-29.1%','-1.9 个百分点','-17.9%']):col.metric(k,val,delta,border=True)
    with st.container(border=True):
        st.subheader('平均售价上涨，为什么毛利仍然下降？')
        st.write('收入减少 3.904 亿元，销售成本增加 5.232 亿元，两项合计使毛利减少 9.136 亿元。报告指出平均售价上涨部分抵消了出货量下降的影响，关键零部件涨价推高销售成本。')
        frame['差额']=frame['2026 Q3']-frame['2025 Q3']
        table(frame.round(2))
        st.caption('出货量、均价和同比取自报告文字。金额从英文公告第 9、11、13 页读取。百分比差额为百分点。按披露精度计算可能存在舍入差。')
    st.info('手机业务毛利率不等于集团净利率。平均售价受产品组合影响，不能作为单款手机的调价弹性。')
    st.download_button('查看原始业绩公告 · PDF',src.read_bytes(),src.name)
