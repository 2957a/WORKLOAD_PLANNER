const fs=require('fs'),{jsPDF}=require('jspdf'),Excel=require('exceljs')
const src=fs.readFileSync('../planner.html','utf8').split('<script>').pop().split('function calendar()')[0]
const get=new Function('document',src+'\n'+fs.readFileSync('../report.js','utf8')+'\nreturn reportData')({querySelector:()=>({firstChild:{}})})
const font=fs.readFileSync('node_modules/dejavu-fonts-ttf/ttf/DejaVuSans.ttf').toString('base64')
const lib=new Function(fs.readFileSync('../report.js','utf8')+'\nreturn {makePDF,makeExcel}')()
;(async()=>{
 for(const [name,opts] of [['December',['2026-12-01','2026-12-31',[0,1,2],2]],['Daily',['2026-01-01','2026-12-31',[1],1,true]]]){
 const r=get(...opts)
 console.log(r.total,r.detail.length)
 fs.writeFileSync('../'+name+'.pdf',Buffer.from(await lib.makePDF(r,jsPDF,font)))
 fs.writeFileSync('../'+name+'.xlsx',await lib.makeExcel(r,Excel))
 }
})()
