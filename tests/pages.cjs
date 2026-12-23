const fs=require("node:fs"),vm=require("node:vm"),assert=require("node:assert")
const file=fs.readFileSync("Insignia.html","utf8")
const src=file.split("<script type=module>")[1].split("</script>")[0]
const context={window:{},document:{querySelector(){return null}},assert}
vm.runInNewContext(src.slice(0,src.lastIndexOf("load().catch"))+`
assert(usbLabel({status:"candidate",devices:[]}).includes("FTDI"))
assert(usbDetails({status:"detected",devices:[{name:"<test>",problem:28,match:"id"}]}).includes("драйвер не установлен"))
assert(Object.keys(archive.garage).length>=3)
for (s of Object.values(archive.sessions)){
 info=archive.garage[s.vehicle_id]
 assert(info.history.every(x=>x.vehicle_id===s.vehicle_id))
 assert(garagePanel().includes(info.car))
 assert(dialog().includes("sessionForm"))
 assert(garageDialog().includes("Добавить автомобиль"))
 for(page of Object.keys(navigation())){
   chosen=[]
   const html=body()
   assert(html.length>10)
   assert(!html.includes("undefined"),page)
   if(chosen.length)assert(svg(s.rows,chosen).includes("svg"))
 }
}
`,context)
console.log("Rendered all page bodies for",Object.keys(context.window.archive.sessions).length,"sessions")
