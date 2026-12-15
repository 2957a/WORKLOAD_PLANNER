const iso=d=>new Date(d).toISOString().slice(0,10)
const ru=d=>iso(d).split('-').reverse().join('.')
const num=n=>n.toLocaleString('ru',{maximumFractionDigits:1})
const percent=v=>num(v*100)+'%'
const modeNames=['Сводка','По дням','По неделям','По месяцам']
const note='Норма — 8 ч по будням. Перегрузка и резерв суммируются отдельно по дням каждого сотрудника.'
function reportData(from,to,ids,mode,only=false){
 const a=Date.parse(from),b=Date.parse(to)
 if(!ids.length)throw Error('Выберите хотя бы одного сотрудника.')
 if(!Number.isFinite(a+b)||b<a||b-a>365*day)throw Error('Выберите период от 1 до 366 дней с корректными датами.')
 const dates=[]
 for(let t=a;t<=b;t+=day)if(new Date(t).getUTCDay()%6)dates.push(t)
 if(!dates.length)throw Error('В выбранном периоде нет рабочих дней.')
 function stats(timeline,people){
  let plan=0,over=0,free=0
  for(const t of timeline)for(const j of people){
   const h=dayHours(t)[j];plan+=h;over+=Math.max(0,h-8);free+=Math.max(0,8-h)
  }
  const cap=8*timeline.length*people.length
  return [plan,cap,plan/cap,over,free]
 }
 const total=stats(dates,ids)
 if(!total[0])throw Error('На эти даты нет плановых часов. Измените период или выбор сотрудников.')
 const summary=ids.map(j=>[names[j],...stats(dates,[j])])
 const buckets=new Map()
 if(mode)for(const t of dates){
  const key=mode===1?t:mode===2?t-(new Date(t).getUTCDay()-1)*day:iso(t).slice(0,7)
  if(!buckets.has(key))buckets.set(key,[])
  buckets.get(key).push(t)
 }
 const detail=[]
 for(const days of buckets.values())for(const j of ids){
  const v=stats(days,[j])
  if(!only||v[3])detail.push([ru(days[0])+(days.length>1?' – '+ru(days.at(-1)):''),names[j],...v])
 }
 const title=ru(a)+' — '+ru(b)+'   /   '+dates.length+' раб. дн.   /   '+modeNames[mode]+(mode&&only?' · только периоды с перегрузкой':'')
 const cols=['Сотрудник','План, ч','Норма, ч','Загрузка','Сверх нормы, ч','Резерв, ч']
 return {title,total,summary,detail,mode,cols,filename:'Workload_'+from+'_'+to}
}
const ink='#192F50',blue='#2865D4',soft='#EDF3FC',muted='#536681',red='#AB4033'
async function makePDF(r,PDF,font){
 const p=new PDF({unit:'pt',format:'a4',orientation:'landscape',compress:true})
 p.addFileToVFS('DejaVuSans.ttf',font);p.addFont('DejaVuSans.ttf','DS','normal');p.setFont('DS')
 const W=p.internal.pageSize.getWidth(),H=p.internal.pageSize.getHeight(),margin=36
 const txt=(v,x,y,size=10,color=ink,align='left')=>p.setFontSize(size).setTextColor(color).text(String(v),x,y,{align})
 const rect=(x,y,w,h,c)=>p.setFillColor(c).rect(x,y,w,h,'F')
 let y=0
 function head(){
  rect(36,28,4,36,blue);txt('Загрузка сотрудников',52,48,20);txt('WORKLOAD PLANNER    /    ДЕМО',W-margin,45,9,muted,'right')
  txt(r.title,52,65,10,muted);y=88
 }
 function table(title,rows,detail=false){
  const headers=detail?['Период',...r.cols]:r.cols
  const offsets=detail?[9,165,366,451,536,663,758]:[9,302,405,508,645,758]
  function row(values,bg,header=false){
   rect(36,y,W-72,24,bg)
   values.forEach((v,i)=>{
    const text=typeof v==='number'?(i===values.length-3?percent(v):num(v)):v
    txt(text,36+offsets[i],y+16,header?9:9.5,header?'#FFFFFF':i===values.length-2&&v>0?red:ink,i<values.length-5?'left':'right')
   });y+=24
  }
  function start(){txt(title,36,y+12,12);y+=22;row(headers,ink,true)}
  if(y>H-142){p.addPage();head()}
  start()
  rows.forEach((v,i)=>{
   if(y>H-80){p.addPage();head();start()}
   row(v,!detail&&i===rows.length-1?soft:i%2?'#F6F8FB':'#FFFFFF')
  })
  if(!rows.length){txt('Перегрузок за период нет.',44,y+18);y+=24}
  y+=20
 }
 head()
 const metrics=[['План',r.total[0]+' ч'],['Загрузка',percent(r.total[2])],['Сверх нормы',r.total[3]+' ч'],['Резерв',r.total[4]+' ч']]
 metrics.forEach(([label,v],i)=>{const x=36+i*193;rect(x,y,186,56,soft);txt(label,x+12,y+17,9,muted);txt(v,x+12,y+42,17,i===2&&r.total[3]?red:ink)})
 y+=76;table('Сводка',[...r.summary,['Итого',...r.total]])
 if(r.mode)table('Детализация',r.detail,true)
 const count=p.getNumberOfPages()
 for(let i=1;i<=count;i++){p.setPage(i);rect(36,H-40,W-72,1,'#DAE3EF');txt(note,36,H-23,8,muted);txt(i+' / '+count,W-36,H-23,9,muted,'right')}
 return p.output('arraybuffer')
}
async function makeExcel(r,Excel){
 const book=new Excel.Workbook()
 function sheet(name,rows,detail=false){
  const sh=book.addWorksheet(name,{views:[{state:'frozen',ySplit:5,xSplit:detail?2:1,showGridLines:false}],pageSetup:{orientation:'landscape',paperSize:9,fitToPage:true,fitToWidth:1,fitToHeight:0,printTitlesRow:'1:5'}})
  const headers=detail?['Период',...r.cols]:r.cols
  sh.columns=(detail?[30,23,14,14,15,20,15]:[28,17,17,17,22,17]).map(width=>({width}))
  function style(row,bg,fg,bold=false,size=11){
   row.height=size>12?34:24
   row.eachCell(c=>{
    c.font={name:'Calibri',size,bold,color:{argb:'FF'+fg.slice(1)}}
    c.fill={type:'pattern',pattern:'solid',fgColor:{argb:'FF'+bg.slice(1)}}
    c.alignment={vertical:'middle',horizontal:typeof c.value==='number'?'right':'left',indent:1}
   })
  }
  ;['Загрузка сотрудников   /   '+name,r.title,note,'Workload Planner   ·   Демонстрационные данные'].forEach((v,i)=>{
   const row=sh.addRow([v]);sh.mergeCells(i+1,1,i+1,headers.length);style(row,i?'#FFFFFF':soft,i?muted:ink,!i,i?10:16)
  })
  style(sh.addRow(headers),ink,'#FFFFFF',true,10)
  function add(v,i,total=false){
   const row=sh.addRow(v);style(row,total?soft:i%2?'#F6F8FB':'#FFFFFF',ink,total)
   row.getCell(headers.length-2).numFmt='0.0%'
   const over=row.getCell(headers.length-1)
   if(over.value>0)over.font={...over.font,color:{argb:'FFAB4033'}}
  }
  rows.forEach((v,i)=>add(v,i))
  if(rows.length)sh.autoFilter={from:{row:5,column:1},to:{row:5+rows.length,column:headers.length}}
  if(!detail)add(['Итого',...r.total],0,true)
  else if(!rows.length)sh.addRow(['Перегрузок нет'])
 }
 sheet('Сводка',r.summary)
 if(r.mode)sheet('Детализация',r.detail,true)
 return book.xlsx.writeBuffer()
}
let lastReport=null
function openReport(){
 const span=[1,3,6,12][scale],m=Math.floor(month/span)*span
 const a=iso(date(m)),b=iso(+date(m+span)-day)
 const saved=lastReport?.period===a?lastReport:{from:a,to:b,ids:names.map((_,i)=>i),mode:2,only:false}
 modal.classList.add('report')
 modal.addEventListener('close',()=>modal.classList.remove('report'),{once:true})
 modal.innerHTML=`<form id="reportForm"><div class="rline"><h2>Отчёт по загрузке</h2><button type="button" aria-label="Закрыть" onclick="modal.close()">×</button></div>
 <div class="rline"><label>С<input type="date" name="from" value="${saved.from}"></label><label>По<input type="date" name="to" value="${saved.to}"></label><label>Детализация<select name="mode">${options(modeNames,modeNames[saved.mode])}</select></label></div>
 <h3>Сотрудники</h3><div class="rline">${names.map((n,i)=>'<label><input type="checkbox" name="emp" value="'+i+'" '+(saved.ids.includes(i)?'checked':'')+'>'+n+'</label>').join('')}</div>
 <label style="margin:18px 0"><input type="checkbox" name="only" ${saved.only?'checked':''}>В детализации показать только периоды с перегрузкой</label>
 <div id="rSummary" aria-live="polite"></div><p><small>${note} Данные демонстрационные.</small></p>
 <div class="rline"><button value="pdf">Скачать PDF</button><button class="primary" value="xlsx">Скачать Excel</button></div><div id="rStatus" role="status"></div></form>`
 const form=$('#reportForm'),buttons=form.querySelectorAll('button[value]'),status=$('#rStatus')
 function update(){
  const data=new FormData(form),mode=modeNames.indexOf(data.get('mode'))
  form.elements.only.disabled=!mode
  const opts={period:a,from:data.get('from'),to:data.get('to'),ids:data.getAll('emp').map(Number),mode,only:data.has('only')}
  status.textContent=''
  try{
   const r=reportData(opts.from,opts.to,opts.ids,mode,opts.only)
   lastReport=opts
   $('#rSummary').innerHTML=['План','Норма','Загрузка','Сверх нормы','Резерв'].map((l,i)=>'<div><small>'+l+'</small><strong>'+(i===2?percent(r.total[i]):r.total[i]+' ч')+'</strong></div>').join('')
   buttons.forEach(b=>b.disabled=false)
   return r
  }catch(e){$('#rSummary').textContent=e.message;buttons.forEach(b=>b.disabled=true)}
 }
 form.oninput=update;update()
 modal.showModal()
 form.onsubmit=async e=>{
  e.preventDefault()
  const r=update(),ext=e.submitter.value
  if(!r)return
  buttons.forEach(b=>b.disabled=true);status.textContent='Подготовка отчёта…'
  try{
   let bytes
   if(ext==='pdf'){
    const res=await fetch('personal/node_modules/dejavu-fonts-ttf/ttf/DejaVuSans.ttf')
    if(!res.ok)throw Error('Шрифт недоступен')
    const font=new Uint8Array(await res.arrayBuffer())
    let str=''
    for(let i=0;i<font.length;i+=8192)str+=String.fromCharCode(...font.subarray(i,i+8192))
    bytes=await makePDF(r,window.jspdf.jsPDF,btoa(str))
   }else bytes=await makeExcel(r,window.ExcelJS)
   const link=document.createElement('a')
   link.href=URL.createObjectURL(new Blob([bytes],{type:ext==='pdf'?'application/pdf':'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}))
   link.download=r.filename+'.'+ext;link.click();setTimeout(()=>URL.revokeObjectURL(link.href),30000)
   status.textContent='Файл подготовлен · '+link.download
  }catch(err){console.error(err);status.textContent='Не удалось создать файл. Проверьте доступность localhost.'}
  finally{buttons.forEach(b=>b.disabled=false)}
 }
}
