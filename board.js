export default function({parentElement,data}) {
 const root=parentElement.querySelector('#board')
 if(!root||!data)return
 const esc=x=>String(x??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'","&#39;")
 const rows=data.rows.map(r=>Object.fromEntries(data.fields.map((k,i)=>[k,r[i]])))
 const geo=data.geo, metrics=[data.metric,'毛利率','贡献利润','经营利润']
 const uniq=a=>[...new Set(a)]
 const months=uniq(rows.map(r=>r.m)).sort()
 const monthNo=m=>Number(m.slice(0,4))*12+Number(m.slice(5))-1
 const monthStr=n=>Math.floor(n/12)+'-'+String(n%12+1).padStart(2,'0')
 const sum=(rs,k)=>rs.length&&rs.every(r=>r[k]!=null)?rs.reduce((v,r)=>v+r[k],0):null
 const diff=(a,b)=>a==null||b==null?null:a-b
 const pct=(a,b)=>a!=null&&b>0?a/b*100:null
 const nf=(n,d=2)=>n==null?'—':n.toLocaleString('zh-CN',{minimumFractionDigits:d,maximumFractionDigits:d})
 const money=v=>v==null?'—':nf(v/100)
 const fmt=(v,k)=>v==null?'—':k===1?nf(v)+'%':money(v)
 const sign=(v,k=0)=>v==null?'—':(v>0?'+':'')+(k===1?nf(v)+' 个百分点':money(v))
 const color=v=>v>0?'#007967':v<0?'#ba452a':'#607888'
 const classed=(v,t)=>'<b style="color:'+color(v)+'">'+t+'</b>'
 const sumUp=rs=>{
   const n=sum(rs,'n'),g=sum(rs,'g'),c=sum(rs,'c'),ms=uniq(rs.map(r=>r.m))
   const e=sum(ms.map(m=>({v:data.pg[m]})),'v')
   return {n,g,c,e,rate:pct(g,n),values:[n,pct(g,n),c,diff(c,e)]}
 }
 const knownProvs=geo.map(g=>g[0])
 const prov=r=>r.prov||(/省$|自治区$|市$/.test(r.area)||knownProvs.includes(r.area)?r.area:'')
 const hasProv=rows.some(r=>prov(r))
 const anyCh=rows.some(r=>r.ch||r.area),anyProd=rows.some(r=>r.sku||r.p!=='未提供商品')
 const names=new Map()
 rows.forEach(r=>{
   r.product=r.sku||r.p
   if(!names.has(r.product)||r.p!==r.sku)names.set(r.product,r.p)
   r.channel=JSON.stringify([r.area,r.ch])
   r.location=hasProv?(prov(r).replace(/省$|市$|壮族自治区$|回族自治区$|维吾尔自治区$|自治区$/,'')||'未定位'):(r.area||'未定位')
 })
 const products=uniq(rows.map(r=>r.product)),channels=uniq(rows.map(r=>r.channel)).sort()
 const title=p=>esc(names.get(p))+(p!==names.get(p)?' · '+esc(p):'')
 const chName=c=>JSON.parse(c).filter(Boolean).map(esc).join(' · ')||'未提供渠道'
 const s=root._view||{size:0,month:months.at(-1),compare:0,layout:0,tab:0,k:0,why:0,heat:1,prod:-1,ch:-1,place:-1,map:0,limit:10}
 root._view=s
 const btn=(key,i,text,cls='',attr='')=>'<button type="button" class="'+cls+'" data-act="'+key+'" data-v="'+i+'" aria-pressed="'+(s[key]===i)+'" '+attr+'>'+text+'</button>'
 const tabs=(key,arr)=>'<div class="group">'+arr.map((t,i)=>btn(key,i,t)).join('')+'</div>'
 const opts=(k,arr,val)=>'<select aria-label="'+k+'" data-select="'+k+'">'+arr.map(([x,t])=>'<option value="'+x+'" '+(x===val?'selected':'')+'>'+t+'</option>').join('')+'</select>'
 const heading=(i,t)=>'<h3><em>'+i+'</em> '+t+'</h3>'
 const line=(n,v)=>'<div class="line"><span class="name">'+n+'</span><b>'+v+'</b></div>'
 const grade=(values,v,blue=false)=>{
   const vs=uniq(values.filter(x=>x!=null)).sort((a,b)=>a-b)
   const ratio=v===vs.at(-1)?1:.72*vs.indexOf(v)/Math.max(1,vs.length-2)
   const light=95-78*ratio
   return [v==null?'#f1f4f6':'hsl('+(blue?'218 90% ':'155 74% ')+light+'%)',light<39?'white':'#102b35']
 }
 function draw(){
   const size=[1,3,12][s.size]
   const group=m=>Math.floor(monthNo(m)/size)*size
   const periods=uniq(months.map(group)),cur=group(s.month)
   const label=p=>size===1?monthStr(p):Math.floor(p/12)+(size===3?' Q'+(1+(p%12)/3):'年')
   const at=p=>rows.filter(r=>group(r.m)===p)
   const selected=at(cur),prev=at(cur-(s.compare?12:size))
   const A=sumUp(selected),B=sumUp(prev)
   const coverage=r=>uniq(r.map(x=>x.m)).length
   const comparable=coverage(selected)===size&&coverage(prev)===size
   if(A.values[s.k]==null)s.k=0
   const k=s.k,metric=metrics[k]
   const delta=i=>comparable?diff(A.values[i],B.values[i]):null
   const missing=i=>data.metric!=='净收入'?'需确认净收入':A.g==null?'缺净销售成本':i===1?'净收入非正':A.c==null?'缺运费或佣金':'缺期间费用'
   const cards=metrics.map((n,i)=>{
     const v=A.values[i],d=delta(i),b=B.values[i]
     const change=d==null?'无完整可比期':classed(d,(d>0?'↑ ':d<0?'↓ ':'')+sign(d,i)+(i!==1&&b>0?' · '+(d>0?'+':'')+nf(100*d/b,1)+'%':''))
     return btn('k',i,'<span class="flex"><b>'+n+'</b><small>'+(v==null?'未开放':i===k?'● 已选':'↗')+'</small></span><span class="num">'+fmt(v,i)+'</span>'+(v==null?'<small>'+missing(i)+'</small>':change+'<small>'+(d==null?'仅看当期':'对比 '+fmt(b,i))+'</small>'),'kpi',v==null?'disabled':'')
   }).join('')
   let top='<div class="flex"><div class="group">'+opts('期间',periods.slice().reverse().map(p=>[p,label(p)]),cur)+tabs('size',['月','季','年'])+'</div>'+(size===12?'年度同比':tabs('compare',['环比','同比']))+tabs('layout',['连续浏览','分主题'])+'</div><div class="grid">'+cards+'</div>'
   const productsNow=products.map((p,i)=>{
     const a=selected.filter(r=>r.product===p),b=prev.filter(r=>r.product===p)
     return {i,p,a,b,x:sumUp(a),y:sumUp(b)}
   }).filter(u=>u.a.length||u.b.length).sort((a,b)=>(b.x.n||0)-(a.x.n||0))
   const productDelta=(u,f)=>comparable?diff(u.a.length?u.x[f]:0,u.b.length?u.y[f]:0):null
   const f=k===0?'n':k===1?'g':'c'
   const drivers=productsNow.map(u=>[title(u.p),productDelta(u,f)])
   drivers.sort((a,b)=>Math.abs(b[1])-Math.abs(a[1]))
   const d=delta(k)
   let note=label(cur)+'　'+metric+' '+fmt(A.values[k],k)
   if(d!=null)note+='　较'+label(cur-(s.compare?12:size))+' '+classed(d,sign(d,k))+(drivers[0]&&drivers[0][1]&&k!==1&&k!==3?'　·　变动最大的产品为 '+drivers[0][0]+' '+sign(drivers[0][1]):'')
   if(coverage(selected)<size)note+='　·　仅含 '+coverage(selected)+' 个月，未作整期比较'
   top+='<div class="summary">'+note+'</div>'+(s.layout?tabs('tab',['经营表现','产品与渠道','区域与订单']):'')
   const start=Math.max(0,Math.min(periods.indexOf(cur)-6,periods.length-12))
   const seq=periods.slice(start,start+12)
   const values=seq.map(p=>sumUp(at(p)).values[k])
   const good=values.filter(v=>v!=null)
   const lo=Math.min(...good),hi=Math.max(...good),pad=(hi-lo||Math.abs(hi)||1)*.22
   const xs=i=>seq.length===1?50:4+i*92/(seq.length-1)
   const ys=v=>100*(hi+pad-v)/(hi-lo+2*pad)
   const unit=k===1?'%':Math.max(...good.map(Math.abs))>=1000000?'万元':'元'
   const tick=v=>nf(v/(k===1?1:unit==='万元'?1000000:100),2)
   let path='',scales='',markers=''
   for(let j=0;j<=4;j++)scales+='<span class="yval" style="top:'+j*25+'%">'+tick(hi+pad-(hi-lo+2*pad)*j/4)+'</span>'
   values.forEach((v,i)=>{
     if(v!=null&&i&&values[i-1]!=null&&seq[i]-seq[i-1]===size)path+='<line x1="'+xs(i-1)+'" y1="'+ys(values[i-1])+'" x2="'+xs(i)+'" y2="'+ys(v)+'" stroke="var(--a)" stroke-width="2.6" vector-effect="non-scaling-stroke"/>'
     const t=label(seq[i]),gap=Math.ceil(seq.length/(root.clientWidth<650?3:6)),show=seq[i]===cur||seq.length<=4||(i%gap===0&&Math.abs(i-seq.indexOf(cur))>=gap)
     markers+='<button class="tpoint" data-act="time" data-v="'+seq[i]+'" aria-pressed="'+(seq[i]===cur)+'" aria-label="'+t+' '+fmt(v,k)+'" title="'+t+' '+fmt(v,k)+'" style="left:'+xs(i)+'%;width:'+Math.min(25,90/seq.length)+'%">'+(v==null?'—':'<span style="top:'+ys(v)+'%"></span>'+(seq[i]===cur?'<b style="top:'+ys(v)+'%">'+tick(v)+'</b>':''))+(show?'<small>'+(size===1?t.slice(2).replace('-','/'):t)+'</small>':'')+'</button>'
   })
   const trend='<section><div class="flex">'+heading('01',metric+'趋势')+'<small>'+unit+'　·　'+label(seq[0])+' — '+label(seq.at(-1))+'</small></div><div class="trendfield"><div class="canvasline" style="background:repeating-linear-gradient(to bottom,#dce5eb 0 1px,transparent 1px 25%)"><svg viewBox="0 0 100 100" preserveAspectRatio="none">'+path+'</svg></div>'+scales+markers+'</div><div class="note">'+label(cur)+'　'+metric+'　<b>'+fmt(A.values[k],k)+'</b>'+'</div></section>'
   let detail=''
   if(s.why&&d!=null){
     let parts=drivers
     if(k===1){
       const common=productsNow.filter(u=>u.x.n>0&&u.y.n>0)
       const mix=common.reduce((t,u)=>t+(u.x.n/A.n-u.y.n/B.n)*u.y.rate,0)
       const change=common.reduce((t,u)=>t+u.x.n/A.n*(u.x.rate-u.y.rate),0)
       parts=[['销售结构变化',mix],['产品毛利率变化',change],['新增、退出及非正收入产品',d-mix-change]]
     }
     if(k===2)parts=[['毛利变化',A.g-B.g],['运费影响',sum(prev,'freight')-sum(selected,'freight')],['佣金影响',sum(prev,'fee')-sum(selected,'fee')]]
     if(k===3)parts=[['贡献利润变化',A.c-B.c],['期间费用影响',B.e-A.e]]
     const max=Math.max(1,...parts.map(a=>Math.abs(a[1])))
     detail='<div class="roll">'+parts.map(([n,v])=>line(n,classed(v,sign(v,k))+spark(v,max))).join('')+'</div><div class="note">合计 '+sign(d,k)+'</div>'
   }else if(k===0){
     const parts=productsNow.filter(u=>u.a.length),colors=['#3466b0','#028576','#cc851c','#7b62ab','#cb5365','#52849a']
     let pos=0
     const pie=A.n>0&&parts.every(u=>u.x.n>=0)&&parts.length<=6
     const stops=parts.map((u,i)=>{const v=pos;pos+=u.x.n/A.n*100;return colors[i]+' '+v+'% '+pos+'%'}).join(',')
     detail='<div class="item">'+(pie?'<div class="circle" style="background:conic-gradient('+stops+')"><div><b>'+nf(parts[0].x.n/A.n*100,1)+'%</b><small>首位占比</small></div></div>':'')+'<div class="roll" style="flex:1;min-width:155px">'+parts.map((u,i)=>btn('prod',u.i,'<span class="name">'+(pie?'<b style="color:'+colors[i]+'">●</b> ':'')+title(u.p)+'</span><b>'+money(u.x.n)+'</b>','line rowfull')).join('')+'</div></div>'
     if(data.standard)detail+='<div class="note">签收 '+money(A.n+sum(selected,'refund'))+' − 退货 '+money(sum(selected,'refund'))+'</div>'
   }else if(k===1)detail=line('净收入',money(A.n))+line('毛利',money(A.g))+'<div class="roll">'+productsNow.filter(u=>u.a.length).map(u=>line(title(u.p),fmt(u.x.rate,1))).join('')+'</div>'
   else detail=k===2?line('毛利',money(A.g))+line('减　运费',money(sum(selected,'freight')))+line('减　佣金',money(sum(selected,'fee')))+line('贡献利润',money(A.c)):line('贡献利润',money(A.c))+line('减　期间费用',money(A.e))+line('经营利润',money(A.values[3]))
   const first='<div class="duo">'+trend+'<section><div class="flex">'+heading('02',metric+'拆解')+(d!=null?tabs('why',['当期构成','变化原因']):'')+'</div>'+detail+'</section></div>'

   function spark(v,max){
     if(v==null)return ''
     return '<div class="spark"><i style="'+(v<0?'right':'left')+':50%;width:'+Math.abs(v)/max*49+'%;background:'+color(v)+'"></i></div>'
   }
   const pd=productsNow.map(u=>[productDelta(u,'n'),productDelta(u,'c')])
   const max=Math.max(1,...pd.flat().map(Math.abs))
   const twins='<section>'+heading('03','产品表现')+'<small>'+(comparable?'金额变化 · 元　　← 减少　｜　增加 →':'当期金额 · 元')+'</small><div class="bodyline"><b>产品</b><b>'+data.metric+'</b><b>贡献利润</b></div><div class="roll">'+productsNow.map((u,i)=>btn('prod',u.i,'<span>'+title(u.p)+'</span>'+pd[i].map((v,j)=>'<span>'+(comparable?classed(v,sign(v))+spark(v,max):money(j?u.x.c:u.x.n))+'</span>').join(''),'bodyline')).join('')+'</div></section>'
   const chanIds=channels.map((c,i)=>i).filter(i=>selected.some(r=>r.channel===channels[i]))
   const canC=selected.some(r=>r.c!=null)
   if(!canC)s.heat=0
   const groups=productsNow.filter(u=>u.a.length)
   const matrix=groups.map(u=>chanIds.map(l=>sum(u.a.filter(r=>r.channel===channels[l]),s.heat?'c':'n')))
   const vals=matrix.flat().filter(v=>v!=null)
   const peak=Math.max(...vals)
   const peaks=[]
   const cells=groups.map((u,i)=>'<b style="overflow-wrap:anywhere">'+title(u.p)+'</b>'+matrix[i].map((v,l)=>{
     const j=chanIds[l],styles=grade(vals,v)
     if(v===peak)peaks.push(title(u.p)+' · '+chName(channels[j]))
     return '<button data-act="cell" data-v="'+u.i+','+j+'" aria-pressed="'+(s.prod===u.i&&s.ch===j)+'" '+(v==null?'disabled':'')+' style="background:'+styles[0]+';color:'+styles[1]+'" title="'+title(u.p)+' '+chName(channels[j])+' '+money(v)+' 元">'+(v==null?'—':nf(v/1000000,2))+'</button>'
   }).join('')).join('')
   const heat='<section><div class="flex">'+heading('04','产品 × 渠道')+tabs('heat',canC?[data.metric,'贡献利润']:[data.metric])+'</div><div class="wide roll"><div class="matrix" style="min-width:'+(chanIds.length*82+90)+'px;grid-template-columns:1.25fr repeat('+chanIds.length+',1fr)"><small>万元</small>'+chanIds.map(j=>'<span>'+chName(channels[j])+'</span>').join('')+cells+'</div></div><small>浅绿 → 深绿　按金额排名　·　— 无数据或未核齐</small>'+(peaks.length?'<div class="tagline">最高　'+peaks.slice(0,2).join('、')+'　'+money(peak)+' 元</div>':'')+(s.prod>=0&&s.ch>=0?'<div class="note">'+title(products[s.prod])+' · '+chName(channels[s.ch])+'　'+money(sum(selected.filter(r=>r.product===products[s.prod]&&r.channel===channels[s.ch]),s.heat?'c':'n'))+' 元</div>':'')+'</section>'
   const second=anyProd||anyCh?'<div class="duo half">'+twins+heat+'</div>':'<section>未提供商品或渠道，当前只能查看公司汇总。</section>'
   const sub=selected.filter(r=>(s.prod<0||r.product===products[s.prod])&&(s.ch<0||r.channel===channels[s.ch]))
   const places=uniq(sub.map(r=>r.location))
   const keys=['q','n','c'].filter(f=>sum(sub,f)!=null)
   if(!keys[s.map])s.map=0
   const mf=keys[s.map],pretty=v=>mf==='q'?nf(v,0)+' 件':money(v)+' 元'
   const rank=places.map((n,i)=>({n,i,v:sum(sub.filter(r=>r.location===n),mf)})).sort((a,b)=>b.v-a.v)
   const byPlace=rank.map(r=>r.v)
   const scale=Math.max(1,...byPlace.map(Math.abs))
   const match=rank.filter(r=>knownProvs.includes(r.n))
   const proj=([x,y])=>[(x-103)*16,(36-y)*18]
   const points=[[122,31.7],[119.4,33.65],[120,29.15],[116.9,31.6],[118.4,25.9],[115.1,27.5],[113.5,23],[108.6,23.7]]
   let shapes='',labels=''
   if(match.length)geo.forEach(([n,_,g],i)=>{
     const pt=rank.find(r=>r.n===n)
     const path=g.coordinates.flatMap(p=>p.map(r=>'M'+r.map(x=>proj(x).map(n=>n.toFixed(1)).join(',')).join('L')+'Z')).join('')
     shapes+='<path d="'+path+'" fill="'+(pt?grade(byPlace,pt.v,true)[0]:'#edf1f5')+'" stroke="white" '+(pt?'data-act="place" data-province data-v="'+pt.i+'"':'')+'><title>'+n+' '+(pt?pretty(pt.v):'无数据')+'</title></path>'
     if(pt){const [x,y]=proj(points[i]);labels+='<text x="'+x+'" y="'+y+'" text-anchor="middle">'+(s.place===pt.i?'✓':'')+n+'<tspan x="'+x+'" dy="13">'+(mf==='q'?nf(pt.v,0):nf(pt.v/1000000,2)+'万')+'</tspan></text>'}
   })
   const map=match.length?'<div class="mapbox"><svg viewBox="0 0 342 290">'+shapes+labels+'</svg><small>八省市示意 · 阿里云 DataV Areas v3　灰色无数据，其余地区见排名</small></div>':''
   const detailRows=sub.filter(r=>s.place<0||r.location===places[s.place])
   const third='<section><div class="flex">'+heading('05','区域与订单')+tabs('map',keys.map(f=>f==='q'?(data.metric==='下单额'?'下单量':data.metric==='发货额'?'发货量':'签收销量'):f==='n'?data.metric:'贡献利润'))+'</div><div class="band item">'+opts('商品',[[-1,'全部商品'],...groups.map(u=>[u.i,title(u.p)])],s.prod)+opts('渠道',[[-1,'全部渠道'],...chanIds.map(i=>[i,chName(channels[i])])],s.ch)+btn('reset',0,'清除筛选')+'</div>'+(rank.length?'<div class="tagline">'+(hasProv?'省份':'区域')+'排名　·　最高 '+esc(rank[0].n)+'　'+pretty(rank[0].v)+'</div><div class="'+(map?'duo half':'')+'">'+map+'<div class="roll">'+rank.map(r=>btn('place',r.i,'<span class="name">'+(r.i===s.place?'✓ ':'')+esc(r.n)+'</span><span class="trackbg"><i style="width:'+Math.abs(r.v)/scale*100+'%;background:'+grade(byPlace,r.v,true)[0]+'"></i></span><b>'+pretty(r.v)+'</b>','line rowfull')).join('')+'<small>蓝色越深，排名越高。条长为金额或件数的绝对值。'+(!hasProv?'未提供省份，按大区汇总。':'')+'</small></div></div>':'无匹配记录')+'<div class="note">'+esc(places[s.place]||'全部地区')+'　·　'+detailRows.length+' 条业务记录　·　'+data.metric+' '+money(sum(detailRows,'n'))+' 元　·　贡献利润 '+money(sum(detailRows,'c'))+'</div>'+detailRows.slice(0,s.limit).map(r=>'<details><summary>'+esc(r.date)+'　'+esc(r.id||'汇总记录')+'　'+title(r.product)+'　'+money(r.n)+' 元</summary>'+esc(r.src)+'<br>'+chName(r.channel)+'　'+esc(r.location)+'　毛利 '+money(r.g)+'　贡献利润 '+money(r.c)+'</details>').join('')+(detailRows.length>s.limit?btn('limit',s.limit+20,'显示更多 ↓'):'')+'</section>'
   root.innerHTML='<main>'+top+(s.layout?[first,second,third][s.tab]:first+second+third)+'</main>'
 }
 function act(key,v){
   if(key==='cell'){[s.prod,s.ch]=v.split(',').map(Number);s.place=-1}
   else if(key==='time'){s.month=months.find(m=>Math.floor(monthNo(m)/[1,3,12][s.size])*[1,3,12][s.size]===+v);s.place=-1}
   else if(key==='reset'){s.prod=s.ch=s.place=-1}
   else{
     s[key]=+v
     if(['prod','ch','size'].includes(key))s.place=-1
     if(key==='prod')s.ch=-1
     if(key==='k')s.tab=0
   }
   if(key!=='limit')s.limit=10
   draw()
 }
 root.onclick=e=>{const b=e.target.closest('[data-act]');if(b)act(b.dataset.act,b.dataset.v)}
 root.onchange=e=>{const k=e.target.dataset.select;if(k)act({'期间':'time','商品':'prod','渠道':'ch'}[k],e.target.value)}
 draw()
}
