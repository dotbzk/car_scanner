const fs=require("node:fs"),vm=require("node:vm"),assert=require("node:assert")
const file=fs.readFileSync("Insignia.html","utf8")
const src=file.split("<script type=module>")[1].split("</script>")[0]
const context={window:{},document:{querySelector(){return null}},assert}
vm.runInNewContext(src.slice(0,src.lastIndexOf("load().catch"))+`
info=archive.info
for (s of Object.values(archive.sessions)){
 for(page of Object.keys(pages)){
   chosen=[]
   const html=body()
   assert(html.length>10)
   assert(!html.includes("undefined"),page)
   if(chosen.length)assert(svg(s.rows,chosen).includes("svg"))
 }
}
`,context)
console.log("Rendered all page bodies for",context.window.archive.info.history.length,"sessions")
