let lineSettings = {}, commonTasks = new Set(), foldedLines = new Set(), selectedTimelineLine = null;
const lineOffset = iso => (Date.parse(iso) - Date.UTC(2026,11,1))/86400000 + 1;

function linePlan(id, source=tasks) {
  const members = source.filter(t => t[3] == null && projectLines[t[0]] === id);
  const projects = members.filter(t => !commonTasks.has(t[0]));
  const shared = members.filter(t => commonTasks.has(t[0]));
  const [owner, manual] = lineSettings[id] || [];
  const first = manual || members.map(t=>t[4]).sort()[0];
  const last = (projects.length ? projects : shared).map(t=>t[5]).sort().at(-1);
  return {projects,shared,owner,manual,first,last};
}

function toggleLine(key) {
  selectedTimelineLine=key>0?key:null;
  if (!foldedLines.delete(key)) foldedLines.add(key);
  sel=-1;
  draw();
}

function lineTree() {
  const result=[], index=new Map(rowIds.map((id,i)=>[id,i]));
  const children=new Map();
  for(const t of tasks){
    if(!children.has(t[3])) children.set(t[3],[]);
    children.get(t[3]).push(t);
  }
  const today=new Date().toLocaleDateString('sv-SE');
  function actual(t){
    const rec=executionRecords[t[0]];
    const end=rec?.finish || (rec?.start ? today : '');
    return (children.get(t[0])||[]).reduce((max,c)=>{
      const finish=actual(c);
      return finish>max?finish:max;
    },end);
  }
  function visit(t,depth,plan){
    const i=index.get(t[0]);
    result.push({i,depth,plan,finish:depth===1?actual(t):null});
    if(!closed.includes(i))
      for(const child of children.get(t[0])||[]) visit(child,depth+1,plan);
  }
  for(const [id,label] of productLibrary){
    if(selectedLine && selectedLine!==id) continue;
    const p=linePlan(id);
    const finish=p.projects.map(actual).sort().at(-1);
    result.push({key:id,label,depth:0,...p,finish});
    if(foldedLines.has(id)) continue;
    if(p.shared.length){
      result.push({key:-id,label:'Общие задачи линейки',depth:1,
        first:p.shared.map(t=>t[4]).sort()[0],last:p.shared.map(t=>t[5]).sort().at(-1),plan:p});
      if(!foldedLines.has(-id)) for(const t of p.shared) visit(t,2,p);
    }
    for(const t of p.projects) visit(t,1,null);
  }
  const free=(children.get(null)||[]).filter(t=>!projectLines[t[0]]);
  if(!selectedLine && free.length){
    if(productLibrary.length) result.push({key:0,label:'Без линейки',depth:0});
    if(!productLibrary.length || !foldedLines.has(0)) for(const t of free) visit(t,productLibrary.length?1:0,null);
  }
  return result;
}
