import {createRoot} from "react-dom/client"
import {useEffect} from "react"
import * as echarts from "echarts"
import "./theme.css"
import "./style.css"

type Sample = Record<string,number>
type Channel = [string,string,string]
function chart(el:HTMLElement,rows:Sample[],keys:string[],meta:Record<string,Channel>,colors:string[]){
  const graph=echarts.init(el,"dark")
  graph.setOption({
    backgroundColor:"transparent",color:colors,
    tooltip:{trigger:"axis",renderMode:"richText"},grid:{left:45,right:45,top:15,bottom:45},
    dataZoom:[{type:"inside"}],xAxis:{type:"value",name:"с"},
    yAxis:keys.map((k,i)=>({type:"value",scale:true,show:i<2,position:i?"right":"left"})),
    series:keys.map((k,i)=>({type:"line",name:meta[k][2]+" "+meta[k][1],showSymbol:false,yAxisIndex:i,data:rows.map(r=>[r.time,r[k]??null])}))
  })
  const observer=new ResizeObserver(()=>graph.resize())
  observer.observe(el)
  return ()=>{observer.disconnect();graph.dispose()}
}
function Workspace(){
  useEffect(()=>{
    Object.assign(window,{renderChart:chart})
    void import("./app.js")
  },[])
  return <div className="min-h-screen antialiased" id="app"/>
}
createRoot(document.getElementById("root")!).render(<Workspace/>)
