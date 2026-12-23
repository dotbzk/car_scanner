const $=s=>document.querySelector(s)
const esc=x=>String(x??"—").replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;")
const fmt=x=>typeof x==="number"?x.toLocaleString("ru",{maximumFractionDigits:4}):esc(x)
const pages={home:"Обзор",live:"Поток данных",engine:"Двигатель",inj:"Форсунки",dpf:"Сажевый фильтр",egr:"Система EGR",turbo:"BiTurbo",at:"АКПП",electric:"Электрика",fuel:"Расход топлива",faults:"Коды ошибок",sessions:"Сессии",history:"История",reports:"Отчёты",settings:"Настройки"}
const colors=["#59e2c5","#f5b960","#90abff","#f282b1","#c1ed85","#ba96ff"]
const archive=window.archive
let info,s,page="home",mode="all",index=0,timer,dispose,chosen=[],metric="rpm",widgets=["rpm","ect","volts","boost"]
try{widgets=JSON.parse(localStorage.widgets||"null")||widgets}catch{}
const label=k=>info.meta[k]?.[2]||k
const unit=k=>({"-":"",count:"",sec:"с",RPM:"об/мин",kPa:"кПа",V:"В",h:"ч",km:"км","km/h":"км/ч","g/s":"г/с","l/h":"л/ч","l/100 km":"л/100 км","mg/stroke":"мг/такт"})[info.meta[k]?.[1]]??info.meta[k]?.[1]
const opts=(obj,v)=>Object.entries(obj).map(([k,t])=>`<option value="${k}" ${k===v?"selected":""}>${esc(t)}</option>`).join("")
const badge=k=>`<span class="tag ${k}">${info.status[k]}</span>`
const table=(heads,lines)=>`<table><thead><tr>${heads.map(h=>`<th>${h}</th>`).join("")}</tr></thead><tbody>${lines.map(row=>`<tr>${row.map(v=>`<td>${v}</td>`).join("")}</tr>`).join("")}</tbody></table>`
const card=(title,body)=>`<section><h2>${title}</h2>${body}</section>`
const selected=()=>Object.keys(s?.modes.all||{})
const source=x=>`<span class="source">${info.sources[x.source]} · № ${x.id}</span>`
const group=()=>["engine","inj","turbo","at","dpf","electric","egr","fuel"].includes(page)
const related={engine:["volts","fuel","iat","rail"],inj:["rpm","ect"],dpf:["rpm","ect","fuel"],egr:["map","boost"],turbo:["maf","rpm","load"],fuel:["regen","rpm","speed"],electric:["starter","rpm"],at:["speed","rpm"]}
const channels=()=>selected().filter(k=>!group()||info.meta[k][0]===page||related[page].includes(k))
async function api(url,body){
 if(archive){
   if(url.startsWith("/api/info/"))return archive.garage[url.split("/")[3]]||archive.info
   if(url==="/api/info")return archive.info
   let item=archive.sessions[url.split("/")[3]]
   return url.endsWith("replay")?item.rows:item
 }
 const res=await fetch(url,body?{method:"POST",headers:{"Content-Type":"application/json","X-Insignia":"1"},body:JSON.stringify(body)}:{})
 if(!res.ok){
  const msg=await res.text()
  throw Error(res.status===413?"Файл слишком большой":res.status===422&&!msg.startsWith("{")?msg:"Проверьте параметры и формат файла")
 }
 return res.json()
}
let requestId=0
async function load(id,vehicleId=info?.vehicle_id){
 const ticket=++requestId
 clearInterval(timer)
 if(!vehicleId&&!archive)try{vehicleId=Number(localStorage.vehicleId)}catch{}
 let next
 try{next=await api(vehicleId&&vehicleId!==1?"/api/info/"+vehicleId:"/api/info")}
 catch(error){
  if(!vehicleId||vehicleId===1)throw error
  next=await api("/api/info")
 }
 if(ticket!==requestId)return
 info=next
 if(!archive)try{localStorage.vehicleId=info.vehicle_id}catch{}
 id=id||info.history[0]?.id
 if(id&&!info.history.some(x=>x.id===+id))throw Error("Сессия другого автомобиля")
 const record=id?await api("/api/sessions/"+id):null
 if(ticket!==requestId)return
 s=record
 index=Math.max(0,(s?.count||0)-1)
 chosen=[];mode="all";render()
}
function svg(rows,keys){
 const lines=keys.map((k,i)=>{
  const vs=rows.flatMap(r=>r[k]==null?[]:[r[k]])
  const lo=vs.reduce((a,b)=>Math.min(a,b),Infinity),hi=vs.reduce((a,b)=>Math.max(a,b),-Infinity)
  if(vs.length===1)return '<circle cx="500" cy="115" r="5" fill="'+colors[i]+'"/>'
  let pen=false,path=""
  for(const r of rows){
   if(r[k]==null){pen=false;continue}
   const x=10+970*(r.time-rows[0].time)/(rows.at(-1).time-rows[0].time||1)
   const y=hi===lo?115:210-190*(r[k]-lo)/(hi-lo)
   path+=(pen?"L":"M")+x.toFixed(2)+" "+y.toFixed(2)
   pen=true
  }
  return `<path d="${path}" stroke="${colors[i]}" fill="none" stroke-width="2.3" vector-effect="non-scaling-stroke"/>`
 })
 return `<svg viewBox="0 0 1000 250" preserveAspectRatio="none">${[20,68,115,163,210].map(y=>`<path stroke="#304050" d="M10 ${y}H980"/>`).join("")}${lines.join("")}<line id="cursor" y1="10" y2="215" stroke="#98abbf" stroke-dasharray="4 4"/><g fill="#95a7bb">${[0,.25,.5,.75,1].map(f=>`<text x="${10+f*925}" y="240">${fmt(rows[0].time+(rows.at(-1).time-rows[0].time)*f)} с</text>`).join("")}</g></svg>`
}
function plot(){
 const keys=channels()
 if(!keys.length)return card("Измерения","Доступных каналов нет")
 chosen=chosen.filter(k=>keys.includes(k))
 if(!chosen.length)chosen=keys.slice(0,group()?3:2)
 const tiles=(group()?keys:[...widgets.filter(k=>keys.includes(k)),...keys.filter(k=>!widgets.includes(k))].slice(0,widgets.length||4))
 return `<div class="tiles">${tiles.map(k=>`<div class="tile"><span class="muted">${label(k)}</span><b data-key="${k}"></b><small>${unit(k)} · ср. ${fmt(s.modes.all[k].mean)}</small></div>`).join("")}</div>`+
 card("Динамика параметров",`<div>${chosen.map((k,i)=>`<label style="color:${colors[i]}">● ${label(k)} · ${unit(k)}</label>`).join("")}</div>
 <small>Независимые шкалы по диапазону каждого канала · время в секундах</small>
 <div id="chart"></div><div id="tip"></div><input id="seek" type="range" min="0" max="${s.rows.length-1}" value="${index}">
 <div class="row"><button id="play">▶ Воспроизвести</button><small id="pos"></small><select id="rate">${opts({"0.5":"× 0,5",1:"× 1",2:"× 2",5:"× 5"},"1")}</select></div>
 <details class="noprint"><summary>Выбор параметров · до шести</summary>${keys.map(k=>`<label><input class="channel" type="checkbox" value="${k}" ${chosen.includes(k)?"checked":""}>${label(k)}</label>`).join("")}</details>`)
}
function update(){
 const r=s.rows[index]
 document.querySelectorAll("[data-key]").forEach(el=>el.textContent=fmt(r[el.dataset.key]))
 $("#pos").textContent=`${index+1} / ${s.count} · ${fmt(r.time)} с`
 $("#seek").value=index
 $("#tip").textContent=chosen.map(k=>label(k)+" "+fmt(r[k])+" "+unit(k)).join("    ·    ")
 const c=$("#cursor")
 if(c)c.setAttribute("x1",10+970*(r.time-s.rows[0].time)/(s.rows.at(-1).time-s.rows[0].time||1)),c.setAttribute("x2",c.getAttribute("x1"))
}
function bindChart(){
 if(!$("#chart"))return
 const chart=$("#chart")
 if(window.renderChart)dispose=window.renderChart(chart,s.rows,chosen,info.meta,colors)
 else{
  chart.innerHTML=svg(s.rows,chosen)
  chart.onpointermove=e=>{
   if(timer)return
   const t=s.rows[0].time+(s.rows.at(-1).time-s.rows[0].time)*e.offsetX/chart.clientWidth
   index=s.rows.findIndex(r=>r.time>=t)
   if(index<0)index=s.count-1
   update()
  }
 }
 update()
 $("#seek").oninput=e=>{index=+e.target.value;update()}
 $("#play").onclick=async()=>{
  if(timer){clearInterval(timer);timer=null;$("#play").textContent="▶ Продолжить";return}
  if(index===s.count-1)index=0
  const rows=await api("/api/sessions/"+s.id+"/replay")
  $("#play").textContent="Ⅱ Пауза"
  let last=performance.now(),t=rows[index].time
  timer=setInterval(()=>{
   const now=performance.now()
   t+=(now-last)*Number($("#rate").value)/1000;last=now
   while(index+1<rows.length&&rows[index+1].time<=t)index++
   update()
   if(index===rows.length-1)$("#play").click()
  },40)
 }
 document.querySelectorAll(".channel").forEach(el=>el.onchange=()=>{
   chosen=[...document.querySelectorAll(".channel:checked")].map(x=>x.value).slice(0,6)
   render();$(".channel").closest("details").open=true
 })
}
function checks(){
 const list=s.checks.filter(r=>!group()||r.group===page||(page==="engine"&&r.id==="rail"))
 if(!list.length)return card("Диагностика","В этом профиле для раздела доступны измерения без специализированных правил.")
 const alerts=list.filter(r=>!["NORMAL","INSUFFICIENT_DATA"].includes(r.status))
 const show=r=>`<details ${alerts.includes(r)||page==="reports"?"open":""}><summary>${badge(r.status)}<strong>${r.name}</strong> · ${r.mode}</summary><p>${r.reason}</p><p>${r.required.map(k=>label(k)+" "+unit(k)).join(", ")}</p><p>${r.cause} ${r.action}</p><small>${r.source} Уверенность низкая.</small></details>`
 return card("Результаты проверок · "+alerts.length+" замечаний",alerts.map(show).join("")+list.filter(r=>!alerts.includes(r)).map(show).join(""))
}
function oil(){
 return card("Пуск и давление масла",`<p>Прогрев от холодного режима до 80 °C, с · ${fmt(s.warmup)}. Пуск определяется по переходу через 600 об/мин. Задержка измеряется до первого снятия явной тревоги. Точность ограничена интервалами записи. Контакт не измеряет давление.</p>${s.events.map(e=>Object.entries(e).map(([k,v])=>esc(k)+" · "+fmt(v)).join(" &nbsp; / &nbsp; ")).join("<br>")||"Пуск не зафиксирован"}`)
}
function stats(){
 const data=s.modes[mode]||{}
 return card("Статистика",`<select id="mode">${opts(info.modes,mode)}</select> <small>Скользящее среднее по последним 10 отсчётам · выбросы за 3σ</small>`+
 table(["Канал","N","Мин.","Среднее","Макс.","σ","Ср. 10","Наклон / с","Выбросы","Пред. ср.","Медиана истории"],channels().filter(k=>data[k]).map(k=>{
  const v=data[k]
  return [label(k)+" · "+unit(k),...[v.n,v.min,v.mean,v.max,v.std,v.moving,v.slope,v.outliers,s.previous[mode]?.[k]?.mean,s.baseline[mode]?.[k]].map(fmt)]
 })))
}
function faults(records){
 return card("Ошибки модулей",records.flatMap(x=>x.faults.map(d=>`<details open><summary>${source(x)} ${badge(d.severity)} <strong>${esc(d.code)} · ${esc(d.module)}</strong> · ${d.status}</summary>
 <p>Описание из файла · ${esc(d.description)}</p><p>${d.cause}. ${d.action}</p><p>Стоп-кадр · ${esc(d.frame||"нет")}</p>
 <small>Связанные измерения в этой сессии · ${d.related.map(k=>label(k)+" "+fmt(x.modes.all?.[k]?.mean)+" "+unit(k)).join(", ")||"нет"} · совпадение по времени не подтверждено</small></details>`)).join("")||"Коды не импортированы")
}
function history(){
 const list=info.history.filter(x=>x.source===s.source)
 const metrics=Object.fromEntries(Object.keys(info.meta).filter(k=>k!=="time").map(k=>[k,label(k)]))
 const means=list.map(x=>x.modes[mode]?.[metric]?.mean).filter(v=>v!=null)
 const trend=means.length>=3&&means.slice(1,3).every((v,i)=>v<means[i])?"Рост в трёх записях":means.length>=3&&means.slice(1,3).every((v,i)=>v>means[i])?"Снижение в трёх записях":"Нет устойчивого направления"
 return card("Сравнение сессий · "+info.sources[s.source],`<select id="metric">${opts(metrics,metric)}</select> <select id="mode">${opts(info.modes,mode)}</select><p>${trend}. Порядок по добавлению. Медиана доступна от трёх предыдущих сессий. История не задаёт норму.</p>`+
 table(["Сессия","Дата записи или добавления","км","Среднее, "+unit(metric),"Холодный","Прогретый","Пуск при ОЖ <35 °C · задержка, с"],list.map(x=>[x.id,esc(x.date||x.created),fmt(x.km),fmt(x.modes[mode]?.[metric]?.mean),fmt(x.modes.cold?.[metric]?.mean),fmt(x.modes.warm?.[metric]?.mean),x.events.filter(e=>e["ОЖ, °C"]!=null&&e["ОЖ, °C"]<35).map(e=>fmt(e["Задержка снятия тревоги, с"])).join(", ")||"—"])))
}
function assistant(){
 if(archive||!info.assistant)return ""
 return card("Локальный помощник",'<p>Сводка сессии будет передана модели на этом компьютере. Ответ может содержать ошибки.</p><button id="explain">Запросить объяснение</button><p id="answer" style="white-space:pre-wrap"></p>')
}
function reports(){
 return card("Экспорт",`<div class="row"><button id="html">Сохранить HTML</button><button id="print">Печать / PDF</button><a download="session.json" href="/api/sessions/${s.id}">JSON</a><a download="session.csv" href="/api/sessions/${s.id}/csv">CSV</a></div>`)+plot()+oil()+checks()+stats()+faults([s])+assistant()
}
function settings(){
 return card("Виджеты обзора",Object.keys(info.meta).filter(k=>k!=="time").map(k=>`<label><input class="widget" type="checkbox" value="${k}" ${widgets.includes(k)?"checked":""}>${label(k)}</label>`).join(""))+
 card("Подключение",archive?"Файл просмотра не проверяет USB.":'<div id="usbDetails">Проверка USB…</div>')
}
function body(){
 if(page==="settings")return settings()
 if(page==="sessions")return card("Все записи",info.history.map(x=>`<p><button data-load="${x.id}">${source(x)} ${esc(x.date||x.created)} · ${x.scenario} · ${x.count} отсч.</button></p>`).join("")||"Пока нет записей")
 if(!s)return card("Начало работы","Выберите «Новая сессия» для импорта CSV, TXT или запуска демонстрации.")
 if(page==="faults")return faults(info.history)
 if(page==="history")return history()+stats().replace('id="mode"','hidden')
 if(page==="reports")return reports()
 let text=""
 if(page==="engine")text=oil()
 if(page==="at"&&info.profile==="expert")text=card("Идентификация","В отчёте 03.02.2024 указан AWF8HIM4 A20DTR · AISIN0200. Модель не подтверждена. Применяются только общие эвристики.")
 if(page==="dpf")text=card("Циклы регенерации",`Интервалы, км · ${s.intervals.join(", ")||"—"} / Длительность, с · ${s.durations.join(", ")||"—"} / До следующей, км · ${fmt(s.estimate)}. Нужно минимум три наблюдения.`)
 if(page==="fuel")text=card("Средний расход, л/ч",["all","idle","regen"].map(m=>info.modes[m]+" · "+fmt(s.modes[m]?.fuel?.mean)).join(" / "))
 if(page==="home"){
  const alerts=s.checks.filter(x=>["WARNING","CRITICAL"].includes(x.status))
  const current=s.faults.filter(d=>d.status==="Текущая")
  if(current.length)text=faults([s])
  text+=card("Состояние по записи",alerts.map(x=>badge(x.status)+" "+x.name+" · "+x.action).join("<br>")||"Нет предупреждений по датчикам. Исправность не подтверждена.")
 }
 return text+plot()+(page==="live"?stats():checks()+stats())
}
function dialog(){
 return `<dialog><form id="sessionForm"><div class="row"><h2>Новая сессия</h2><button type="button" id="close">Закрыть</button></div>
 <small>${esc(info.car)} · ${info.profiles[info.profile]}</small>
 <label>Источник<select name="source">${opts(info.sources,"csv")}</select></label>
 <label>Сценарий<select name="scenario">${opts(Object.fromEntries(Object.entries(info.scenarios).map(([k,v])=>[k,v[0]])),"all")}</select></label>
 <p id="condition"></p><label>Пробег, км<input name="km" type="number" value="${info.profile==="expert"?265000:""}" min="0"></label><small>Если пробег неизвестен, очистите поле</small><label>Дата записи при отсутствии в файле<input type="date" name="date"></label>
 <div id="files">${info.profile==="obd"?"CSV измерений, кодов или ответов Time;Response":"CSV или TXT OP-COM"}<input type="file" name="file" accept=".csv,.txt"></div>
 <div id="extra">Дополнительно · коды ошибок<input type="file" name="fault" accept=".csv,.txt"></div>
 <div id="step">Интервал симуляции, с <input name="step" type="number" value="0.2" step="0.05" min="0.05" max="2"></div>
 <div id="manual">Манометр в барах · время от начала записи, секунды. По одной строке на точку.<textarea name="values" placeholder="0,6;1,2"></textarea></div>
 <div id="msg"></div><button class="primary">Проанализировать и сохранить</button></form></dialog>`
}
function base64(file){
 return new Promise((resolve,reject)=>{
  const reader=new FileReader()
  reader.onload=()=>resolve(reader.result.split(",")[1])
  reader.onerror=()=>reject(Error("Ошибка чтения"))
  reader.readAsDataURL(file)
 })
}
function bindDialog(){
 const f=$("#sessionForm"),el=f.elements
 $("#new").onclick=()=>$("dialog").showModal()
 $("#close").onclick=()=>$("dialog").close()
 f.onchange=()=>{
  const kind=el.source.value
  $("#files").hidden=!["csv","example"].includes(kind)
  $("#extra").hidden=$("#files").hidden
  $("#step").hidden=kind!=="mock"
  $("#manual").hidden=kind!=="manual"
  $("#condition").textContent=info.scenarios[el.scenario.value][1]
 }
 f.onchange()
 f.onsubmit=async e=>{
  e.preventDefault()
  const item={vehicle_id:info.vehicle_id,source:el.source.value,scenario:el.scenario.value,date:el.date.value,km:el.km.value===""?null:+el.km.value,step:+el.step.value}
  try{
   if(!$("#files").hidden){
    if(!el.file.files.length)throw Error("Выберите файл")
    item.data=await base64(el.file.files[0])
    if(el.fault.files.length)item.faults=await base64(el.fault.files[0])
   }
   if(item.source==="manual")item.data=btoa("Time;Mechanical Oil Pressure\nsec;bar\n"+el.values.value)
   f.querySelector(".primary").disabled=true
   const result=await api("/api/sessions",item)
   page="home";await load(result.id)
  }catch(err){$("#msg").textContent=err.message}finally{f.querySelector(".primary").disabled=false}
 }
}
let usbTimer,usbState
function usbLabel(data){
 const issue=data.devices?.some(d=>d.match!=="candidate"&&(d.problem>0||d.started===false))
 return {detected:issue?"OP-COM · проверьте драйвер":"OP-COM обнаружен",absent:"OP-COM не найден",
  candidate:"FTDI · требуется проверка",error:"Ошибка проверки USB",unsupported:"Проверка USB недоступна"}[data.status]||"Проверка USB…"
}
function driverText(d){
 if(d.problem>0)return "Ошибка Windows "+d.problem+({28:" · драйвер не установлен",22:" · устройство отключено",10:" · устройство не запускается"}[d.problem]||"")
 return d.started==null?"Статус неизвестен":d.started?"Драйвер запущен":"Драйвер не запущен"
}
function usbDetails(data){
 const devices=(data.devices||[]).map(d=>`<p><b>${esc(d.name||"Устройство USB")}</b> · VID ${esc(d.vid)} / PID ${esc(d.pid)}<br>
 ${({id:"ИД совпадает с OP-COM USB V2 из INF",name:"По названию устройства",candidate:"Чип FTDI, принадлежность к OP-COM не установлена"})[d.match]}<br>
 ${esc(d.service||"")} ${driverText(d)}</p>`).join("")
 return `<div class="row"><b>${usbLabel(data)}</b><button id="rescan">Проверить USB</button></div>${devices}
 <p>Связь с ЭБУ не установлена. Версия прошивки неизвестна. Приложение читает список устройств ОС и не отправляет команды.</p>
 <small>Если штатная программа видит адаптер, сверьте VID и PID в диспетчере устройств. Для анализа сохраните лог в OP-COM и импортируйте его через «Новая сессия».</small>`
}
async function refreshUsb(){
 clearTimeout(usbTimer)
 const button=$("#usb")
 if(!button)return
 if(usbState)button.textContent=usbLabel(usbState)
 try{usbState=await api("/api/usb")}catch{usbState={status:"error"}}
 if(button!==$("#usb"))return
 button.textContent=usbLabel(usbState)
 if($("#usbDetails")){
  $("#usbDetails").innerHTML=usbDetails(usbState)
  $("#rescan").onclick=refreshUsb
 }
 usbTimer=setTimeout(refreshUsb,6000)
}
function garagePanel(){
 const names=Object.fromEntries(info.vehicles.map(v=>[v.id,"№ "+v.id+" · "+v.car+" · "+info.profiles[v.profile]]))
 return `<div class="row noprint"><label>Автомобиль<select id="vehicle">${opts(names,String(info.vehicle_id))}</select></label>
 ${archive?"":'<button id="addVehicle">＋ Автомобиль</button>'}</div>
 <p class="muted">${esc(info.car)} · ${info.profiles[info.profile]}</p>`
}
function garageDialog(){
 return `<dialog id="garage"><form><div class="row"><h2>Добавить автомобиль</h2><button type="button" id="cancelVehicle">Закрыть</button></div>
 <label>Режим<select name="profile">${opts({gm:info.profiles.gm,obd:info.profiles.obd},"gm")}</select></label>
 <small>Режим «Insignia · Эксперт» закреплён за вашим A20DTR. Для остальных машин доступен анализ записей. Поддержка конкретного блока зависит от источника файла.</small>
 <label>Марка<select name="gmBrand">${opts(Object.fromEntries(info.gm_brands.map(x=>[x,x])),"Opel")}</select><input name="brand" maxlength="40" placeholder="Например, Toyota"></label>
 <label>Модель и обозначение<input name="model" required maxlength="80" placeholder="Модель, год, двигатель"></label>
 <p class="alert" id="garageError" hidden></p><button class="primary">Создать профиль</button></form></dialog>`
}
function bindGarage(){
 $("#vehicle").onchange=e=>{page="home";load(null,+e.target.value)}
 if(archive)return
 $("#usb").onclick=()=>{page="settings";render();$("#usbDetails").scrollIntoView()}
 refreshUsb()
 const modal=$("#garage"),form=modal.querySelector("form"),el=form.elements
 $("#addVehicle").onclick=()=>modal.showModal()
 $("#cancelVehicle").onclick=()=>modal.close()
 el.profile.onchange=()=>{
  el.gmBrand.hidden=el.profile.value!=="gm"
  el.brand.hidden=!el.gmBrand.hidden
  el.brand.required=el.gmBrand.hidden
 }
 el.profile.onchange()
 form.onsubmit=async e=>{
  e.preventDefault()
  const submit=form.querySelector(".primary")
  submit.disabled=true
  try{
   const car=await api("/api/vehicles",{profile:el.profile.value,brand:el.gmBrand.hidden?el.brand.value:el.gmBrand.value,model:el.model.value})
   page="home";await load(null,car.id)
  }catch(err){
   $("#garageError").hidden=false;$("#garageError").textContent=err.message
  }finally{submit.disabled=false}
 }
}
function navigation(){
 if(info.profile==="expert")return pages
 const items={...pages,turbo:"Впуск и наддув"}
 if(info.profile==="obd")for(const key of ["inj","dpf","egr","at"])delete items[key]
 return items
}


let updateTimer
async function updateStatus(action){
 clearTimeout(updateTimer)
 const button=$("#update")
 if(!button)return
 button.disabled=true
 try{
  const result=await api("/api/update",action?{action}:undefined)
  if(button!==$("#update"))return
  const {status,current,latest}=result
  const messages={
   checking:"Проверяем обновления…",loading:"Загрузка версии "+latest+"…",
   available:"Доступна версия "+latest,current:"Установлена последняя версия",
   offline:"Нет доступа к релизу. Работаем автономно.",
   failed:"Ошибка загрузки или проверки файла. Версия сохранена.",
   ready:result.installed?"Версия "+latest+" готова. Закройте окно для установки.":"Версия "+latest+" готова. Закройте приложение и запустите start.cmd.",
   disabled:"Проверка отключена или используется среда разработки",idle:""
  }
  $("#version").textContent="v"+current+" · "+messages[status]
  button.hidden=["ready","disabled"].includes(status)
  button.textContent=status==="available"?"↓ Обновить":"Проверить обновления"
  if(["checking","loading"].includes(status)){
   updateTimer=setTimeout(()=>updateStatus(),1200)
  }else{
   button.disabled=false
   button.onclick=()=>updateStatus(status==="available"?"install":"check")
  }
 }catch{
  if(button!==$("#update"))return
  $("#version").textContent="Сервер недоступен"
  button.disabled=false
  button.onclick=()=>updateStatus()
 }
}

function render(){
 clearInterval(timer);timer=null;dispose?.();dispose=null
 const last=info.history[0]
 $("#app").innerHTML=`<aside><div class="logo"><i>∕∕</i> INSIGNIA</div><nav>${Object.entries(navigation()).map(([k,v],i)=>`${[2,10].includes(i)?"<hr>":""}<button data-page="${k}" class="${page===k?"active":""}"><span>${String(i+1).padStart(2,"0")}</span>${v}</button>`).join("")}</nav></aside>
 <main><header><div><small>${info.profiles[info.profile]}</small><h1>${navigation()[page]}</h1></div>
 <div class="row">${archive?"":'<button id="usb" class="noprint">Проверка USB…</button>'}${archive?"Автономный просмотр":'<button class="primary" id="new">＋ Новая сессия</button>'}</div></header>
 ${archive?"":'<div class="row noprint"><small id="version" role="status"></small><button id="update" disabled>Обновить</button></div>'}
 ${garagePanel()}
 ${info.profile==="expert"?'<div class="alert">При предупреждении о давлении масла на работающем двигателе безопасно остановитесь и заглушите мотор. Для описанного случая нужна проверка манометром в сервисе. Не повторяйте пуски ради записи.</div>':'<small>Анализ файлов · общие эвристики. Совместимость с адаптером и блоками автомобиля не проверена.</small>'}
 ${s?`<section><div class="row">${source(s)} <b>${s.scenario} · ${fmt(s.km)} км</b><span>${esc(s.date||s.created)}</span></div>
 <p>${s.condition} · ${s.valid?"Условия найдены":"Недостаточно данных"} ${s.missing.join(", ")}</p>
 <small>${s.count} отсч. · добавлено ${esc(s.created)} · последняя сессия № ${last.id} · ${s.faults.length} кодов</small>
 ${s.ignored.length?`<details><summary>Пропущенные каналы или значения · ${s.ignored.length}</summary>${s.ignored.map(esc).join(", ")}</details>`:""}</section>`:""}
 ${body()}</main>${archive?"":dialog()+garageDialog()}`
 document.querySelectorAll("[data-page]").forEach(b=>b.onclick=()=>{page=b.dataset.page;chosen=[];mode="all";render();window.scrollTo(0,0)})
 document.querySelectorAll("[data-load]").forEach(b=>b.onclick=()=>{page="home";load(b.dataset.load)})
 document.querySelectorAll(".widget").forEach(b=>b.onchange=()=>{
  widgets=[...document.querySelectorAll(".widget:checked")].map(x=>x.value)
  try{localStorage.widgets=JSON.stringify(widgets)}catch{}
 })
 if($("#mode"))$("#mode").onchange=e=>{mode=e.target.value;render()}
 if($("#metric"))$("#metric").onchange=e=>{metric=e.target.value;render()}
 bindGarage()
 if(!archive){bindDialog();updateStatus()}
 bindChart()
 if($("#explain"))$("#explain").onclick=async()=>{
  const output=$("#answer")
  output.textContent="Анализ…"
  try{output.textContent=(await api("/api/explain",{id:s.id})).text}
  catch{output.textContent="Локальная модель недоступна"}
 }
 if($("#print")){
  $("#print").onclick=()=>window.print()
  if(archive)document.querySelectorAll("a").forEach(a=>a.remove())
  $("#html").onclick=async()=>{
   const main=$("main").cloneNode(true)
   if(main.querySelector("#chart"))main.querySelector("#chart").innerHTML=svg(s.rows,chosen)
   main.querySelectorAll("button,a,input,select,.noprint").forEach(n=>n.remove())
   const css=Array.from(document.styleSheets).flatMap(sheet=>Array.from(sheet.cssRules,r=>r.cssText)).join("\n")
   const blob=new Blob(['<!doctype html><html lang="ru"><meta charset="utf-8"><title>Отчёт</title><style>',css,"main{margin:auto}</style>",main.outerHTML,"</html>"],{type:"text/html"})
   const a=document.createElement("a")
   a.href=URL.createObjectURL(blob);a.download="Insignia-"+s.id+".html";a.click()
   setTimeout(()=>URL.revokeObjectURL(a.href),1000)
  }
 }
}
load().catch(e=>$("#app").textContent=e.message)

export {}
