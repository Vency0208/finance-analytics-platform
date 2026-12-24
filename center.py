"""Excel intake, dry runs and immutable company snapshots."""
import json
import hashlib
import uuid
from pathlib import Path
from io import BytesIO
from zipfile import ZipFile, ZIP_DEFLATED
from datetime import datetime
import streamlit as st
import pandas as pd
import duckdb
import flex
from extra import DB,imports,table
from overview import board

STANDARD='标准八表'
def connect():
    c=duckdb.connect(str(DB/'imports.duckdb'))
    c.execute("CREATE TABLE IF NOT EXISTS batches(company VARCHAR,v INT,ts TIMESTAMP,note VARCHAR,body VARCHAR,settings VARCHAR,files BLOB,PRIMARY KEY(company,v))")
    c.execute("CREATE TABLE IF NOT EXISTS templates(company VARCHAR,sig VARCHAR,body VARCHAR,PRIMARY KEY(company,sig))")
    return c

def companies():
    if not (DB/'imports.duckdb').exists():return []
    with connect() as c:return [x[0] for x in c.execute('SELECT company FROM batches GROUP BY company ORDER BY max(ts) DESC').fetchall()]

def snapshot(company,v=None):
    with connect() as c:
        hit=c.execute('SELECT v,body FROM batches WHERE company=?'+(' AND v=?' if v else '')+' ORDER BY v DESC LIMIT 1',[company,v] if v else [company]).fetchone()
    return (hit[0],json.loads(hit[1])) if hit else (0,flex.empty())

def save(company,base,obj,note,settings,files,templates):
    with connect() as c:
        c.begin()
        if c.execute('SELECT coalesce(max(v),0) FROM batches WHERE company=?',[company]).fetchone()[0]!=base:
            raise ValueError('当前版本已经变化，请重新预览')
        c.execute('INSERT INTO batches VALUES(?,?,?,?,?,?,?)',[company,base+1,datetime.now(),note,json.dumps(obj,ensure_ascii=False),json.dumps(settings,ensure_ascii=False),files])
        for sig,v in templates.items():c.execute('INSERT OR REPLACE INTO templates VALUES(?,?,?)',[company,sig,json.dumps(v,ensure_ascii=False)])
        c.commit()

def switch(company):
    st.session_state.clear()
    st.session_state.target=company
    st.session_state.generation=uuid.uuid4().hex
    st.rerun()

def impact(old,new):
    vals=[]
    for x in (old,new):
        vals.append(flex.totals(*flex.compute(x)) if x['sales'] else {})
    data=[]
    for m in sorted(set(vals[0])|set(vals[1]),reverse=True):
        for i,n in enumerate([flex.label(new['basis']),'毛利率','贡献利润','经营利润']):
            a,b=[v.get(m,[None]*4)[i] for v in vals]
            def fmt(x):
                return '—' if x is None else (f'{x:.2f}%' if i==1 else f'{x/100:,.2f}')
            d='缺数据' if b is None else '新增' if a is None else ('不变' if a==b else (f'{b-a:+.2f} 个百分点' if i==1 else f'{(b-a)/100:+,.2f}'))
            data.append([m,n,fmt(a),fmt(b),d])
    return pd.DataFrame(data,columns=['月份','指标','当前版本','更新后','影响'])

@st.cache_data(show_spinner=False,max_entries=6,ttl=900)
def read_book(raw):
    return flex.sheets(raw)

def digest(x):return hashlib.sha256(x).hexdigest()

def show_book(company,obj,v):
    rows,pg=flex.compute(obj)
    st.title('经营总览')
    st.caption(f'{company}　/　灵活 Excel　·　V{v}　·　人民币元　·　'+flex.BASES[obj['basis']])
    board(rows,pg,flex.label(obj['basis']),digest(company.encode())+str(v))
    with st.expander('核对指标与原表来源'):
        table(impact(flex.empty(),obj)[['月份','指标','更新后']].rename(columns={'更新后':'当期'}))
        table(pd.DataFrame([{'日期':r['date'],'订单号':r['id'],'产品':r['p'],'金额':r['n']/100,'来源':r['src']} for r in rows]))
        table(pd.DataFrame([{'月份':r['日期'],'期间费用':r['期间费']/100,'来源':r['_refs']['期间费']} for r in obj['period'].values()]))

def versions(company):
    if not company:return
    with connect() as c:
        vs=c.execute('SELECT v,ts,note FROM batches WHERE company=? ORDER BY v DESC',[company]).fetchall()
        ts=c.execute('SELECT sig,body FROM templates WHERE company=?',[company]).fetchall()
    if not vs:st.info('此企业还没有已启用的批次。');return
    st.subheader('历史版本')
    table(pd.DataFrame(vs,columns=['版本','时间','说明']))
    version=st.selectbox('核对版本',[x[0] for x in vs],format_func=lambda x:f'V{x}',key='history_select')
    v,old=snapshot(company)
    _,obj=snapshot(company,version)
    with connect() as c:
        info,raw=c.execute('SELECT settings,files FROM batches WHERE company=? AND v=?',[company,version]).fetchone()
    with st.expander('导入规则与来源'):
        st.json(json.loads(info))
        if raw:st.download_button('下载该批原文件',raw,'batch_'+str(version)+'.zip')
    if version!=v:
        st.caption('恢复影响预览。恢复后会创建新版本，保留现有历史。')
        table(impact(old,obj))
        key=digest(f'{company}:{v}:{version}'.encode())
        if st.checkbox('确认恢复所选版本',key='restore'+key) and st.button('恢复为新版本',key='go'+key):
            save(company,v,obj,f'恢复自 V{version}',{'来自':version},None,{})
            switch(company)
    st.subheader('字段匹配模板')
    if not ts:st.caption('尚无已保存模板')
    for sig,raw in ts:
        t=json.loads(raw)
        with st.expander(t['sheet']+' · '+flex.TYPES[t['kind']]+' · '+sig[:6]):
            table(pd.DataFrame({'源列':t['cols'],'对应字段':t['fields']}))
            if st.button('删除此模板',key='delete'+sig):
                with connect() as c:c.execute('DELETE FROM templates WHERE company=? AND sig=?',[company,sig])
                st.rerun()

def flexible(company):
    v,old=snapshot(company)
    st.caption(f'{company}　·　当前 V{v}　·　增量补充　·　已有数据保留，重复内容跳过')
    uploads=st.file_uploader('选择一个或多个 Excel 工作簿',type='xlsx',accept_multiple_files=True,key='uploads_'+company)
    if not uploads:
        st.info('首次请提供销售明细或月汇总。以后可单独补成本、订单费用、期间费用。零费用请填 0，空白保留为缺失。')
        for c,path in zip(st.columns(3),sorted(Path('samples').glob('灵活*.xlsx'))):
            c.download_button(path.stem,path.read_bytes(),path.name,width='stretch')
        return
    if len(set(u.name for u in uploads))!=len(uploads):raise ValueError('同批文件重名，请修改文件名')
    if sum(u.size for u in uploads)>40_000_000:raise ValueError('本批超过 40 MB，请分批导入')
    st.subheader('01　工作表与字段匹配')
    pool={};settings={};records=[];errors=[]
    with connect() as c:templates={k:json.loads(s) for k,s in c.execute('SELECT sig,body FROM templates WHERE company=?',[company]).fetchall()}
    for u in uploads:
        for sheet,rows in read_book(u.getvalue()).items():
            pool[u.name+' / '+sheet]=(sheet,rows)
    chosen=st.multiselect('导入工作表',list(pool),default=list(pool))
    if not chosen:return
    if len(chosen)!=len(set(chosen)):raise ValueError('工作表重复')
    for src in chosen:
        sheet,rows=pool[src]
        prefix=digest((company+src).encode())
        with st.expander(src,expanded=len(chosen)==1):
            h=int(st.number_input('表头所在行',1,max(len(rows)-1,1),1,key='h'+prefix))
            cols=[s or f'未命名列{i+1}' for i,s in enumerate(rows[h-1])]
            sig=digest(json.dumps([sheet,cols]).encode())
            tmp=templates.get(sig)
            rec=[flex.guess(x) for x in cols]
            kind=3 if '期间费' in rec or '期间' in sheet else 0 if '金额' in rec else 1 if {'净成本','单位成本'}&set(rec) else 2
            prefix+=sig
            if tmp:st.caption('已套用企业字段模板，表头一致。请复核数据单位。')
            l,r=st.columns(2)
            kind=l.selectbox('业务类型',range(4),format_func=lambda x:flex.TYPES[x],index=tmp['kind'] if tmp else kind,key='type'+prefix)
            unit=r.selectbox('金额单位',[1,10000],format_func=lambda n:'人民币元' if n==1 else '人民币万元',index=int(bool(tmp and tmp['unit']==10000)),key='unit'+prefix)
            df=pd.DataFrame({'Excel 列':cols,'首行示例':[str(v or '') for v in rows[h]] if h<len(rows) else ['']*len(cols),'平台字段':tmp['fields'] if tmp else rec})
            result=st.data_editor(df,hide_index=True,width='stretch',disabled=['Excel 列','首行示例'],
                column_config={'平台字段':st.column_config.SelectboxColumn(options=['忽略']+list(flex.ALIASES),required=True)},key='mapping'+prefix)
            fields=result['平台字段'].tolist()
            settings[src]=dict(sheet=sheet,sig=sig,kind=kind,unit=unit,header=h,cols=cols,fields=fields)
            try:
                batch=flex.parse_sheet(rows,h,fields,kind,unit,src)
                records.extend(batch)
                st.caption(f'匹配 {len(batch)} 条记录')
                table(pd.DataFrame(rows[h:h+5],columns=[str(i+1)+' · '+x for i,x in enumerate(cols)]))
            except ValueError as e:errors.append(str(e))
    st.subheader('02　确认口径与校验')
    basis=st.selectbox('未税销售金额口径',range(5),index=old['basis'] or 0,format_func=lambda n:flex.BASES[n],disabled=bool(v))
    st.caption('按所选口径填写对应日期。成本填退货冲回后的净成本，单位成本只适用于数量与成本范围一致的记录。订单级费用使用费用号，整单与明细不能重复入账。')
    if errors:
        for err in errors:st.error(err)
        return
    obj,changes,counts=flex.merge_batch(old,records,basis)
    if counts[0]+counts[1]==0:st.info('所有记录均已存在，无需重复导入。');return
    for col,k,val in zip(st.columns(3),['新增字段值','变更字段值','未变字段值'],counts):col.metric(k,val)
    token=digest(json.dumps([company,v,settings,obj],sort_keys=True).encode())
    if changes:
        st.warning('同一业务记录发生变化，请核对原值、来源与修订金额。')
        table(pd.DataFrame(changes))
    st.subheader('03　经营影响与启用')
    summary=impact(old,obj)
    latest=summary.iloc[:4]
    st.caption(str(latest.iloc[0,0])+' · 更新后预计可用 '+str((latest['更新后']!='—').sum())+' / 4 项')
    for col,(_,row) in zip(st.columns(4),latest.iterrows()):
        col.metric(row['指标'],row['更新后'],None if row['影响'] in ('缺数据','不变') else row['影响'])
    table(summary)
    st.caption('— 表示尚不可计算。期间费缺失或任一销售行成本、运费、佣金未核齐时，相关公司利润暂不开放。')
    with st.expander('预览更新后的经营总览'):
        board(*flex.compute(obj),flex.label(basis),'preview'+token)
    keep=st.checkbox('保存本企业的字段匹配模板',value=True)
    ok=st.checkbox('已核对字段、未税金额、日期、单位与费用覆盖范围',key='confirm'+token)
    agreed=not changes or st.checkbox('同意上述差异并更新原记录',key='change'+token)
    if st.button('确认启用并查看总览',type='primary',disabled=not(ok and agreed),key='apply'+token):
        buf=BytesIO()
        with ZipFile(buf,'w',ZIP_DEFLATED) as z:
            for u in uploads:z.writestr(u.name.replace('\\','/').split('/')[-1],u.getvalue())
        save(company,v,obj,'、'.join(chosen),{'字段':settings,'收入口径':flex.BASES[basis],'差异':changes},buf.getvalue(),{t['sig']:t for t in settings.values()} if keep else {})
        switch(company)

def center(f,version,books,book):
    entry=st.segmented_control('入口',['灵活 Excel','标准八表与交易核对','版本与模板'],default='灵活 Excel',label_visibility='collapsed',key='entry_'+st.session_state.get('generation','init'))
    if entry=='标准八表与交易核对':
        st.caption('此入口只操作标准八表账套。切换企业时先下载备份，使用整套替换。')
        imports(f,version)
        return
    if entry=='版本与模板' and not books:st.info('暂无灵活导入版本，八表历史在标准入口的批次记录中。');return
    opts=books+(['＋ 新建企业'] if entry!='版本与模板' else [])
    choice=st.selectbox('目标企业',opts,index=books.index(book) if book in books else 0,key='dest_'+str(book)+str(len(opts)))
    company=st.text_input('新企业名称',max_chars=60).strip() if choice=='＋ 新建企业' else choice
    if not company:
        st.info('填写企业名称后可选择多份 Excel。正式数据请单独建账。')
        st.subheader('用模拟数据试一次')
        st.caption('按顺序导入三份练习文件，先看收入和毛利率，再补费用，最后核对一笔成本变动。')
        for c,path in zip(st.columns(3),sorted(Path('samples').glob('灵活*.xlsx'))):
            c.download_button(path.stem,path.read_bytes(),path.name,width='stretch')
        return
    if company in [STANDARD,'＋ 新建企业'] or (choice=='＋ 新建企业' and company in books):
        st.warning('名称已存在，请选择已有账套或更换名称。');return
    try:
        if entry=='版本与模板':versions(company)
        else:flexible(company)
    except Exception as e:st.error('本批未启用 · '+str(e))
