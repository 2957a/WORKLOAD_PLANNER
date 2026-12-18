// Shared Windows-style selection for the main tables, excluding modal editors.
const rowSelection={scope:null,keys:new Set(),anchor:null};
function clearRowSelection(){rowSelection.keys.clear();rowSelection.anchor=null;}
function selectionRows(){return [...document.querySelectorAll('main table tbody tr')].filter(r=>r.cells.length>1);}
function selectionKey(row){return row.dataset.selectionKey||[page,page===6?activityYear:'',row.sectionRowIndex,row.cells[0]?.textContent].join(':');}
function paintRowSelection(){
 const scope=page+':'+(page===6?activityYear:'');
 if(rowSelection.scope!==scope){clearRowSelection();rowSelection.scope=scope;}
 const rows=selectionRows(),visible=new Set(rows.map(selectionKey));
 rowSelection.keys=new Set([...rowSelection.keys].filter(k=>visible.has(k)));
 for(const row of rows){
  const selected=rowSelection.keys.has(selectionKey(row));
  row.classList.toggle('multi-selected',selected);
  row.classList.toggle('selected',selected);
  row.setAttribute('aria-selected',String(selected));
 }
 let count=document.querySelector('#rowSelectionCount');
 if(!count&&document.querySelector('main section')){
  count=document.createElement('span');count.id='rowSelectionCount';count.setAttribute('role','status');
  document.querySelector('main section').append(count);
 }
 if(count){const text=rowSelection.keys.size>1?'Выбрано строк: '+rowSelection.keys.size:'';if(count.textContent!==text)count.textContent=text;}
}
document.addEventListener('mousedown',event=>{
 if((event.ctrlKey||event.metaKey||event.shiftKey)&&event.target.closest('main tbody tr')&&!event.target.closest('button,input,select,textarea,a'))event.preventDefault();
},true);
document.addEventListener('click',event=>{
 const row=event.target.closest('main table tbody tr');
 if(!row||row.cells.length<2||event.target.closest('button,input,select,textarea,a'))return;
 const rows=selectionRows(),key=selectionKey(row),toggle=event.ctrlKey||event.metaKey;
 paintRowSelection();
 if(event.shiftKey&&rows.some(r=>selectionKey(r)===rowSelection.anchor)){
  const a=rows.findIndex(r=>selectionKey(r)===rowSelection.anchor),b=rows.indexOf(row);
  if(!toggle)rowSelection.keys.clear();
  rows.slice(Math.min(a,b),Math.max(a,b)+1).forEach(r=>rowSelection.keys.add(selectionKey(r)));
 }else if(toggle){
  if(rowSelection.keys.has(key))rowSelection.keys.delete(key);else rowSelection.keys.add(key);
  rowSelection.anchor=key;
 }else{rowSelection.keys=new Set([key]);rowSelection.anchor=key;}
 if(toggle||event.shiftKey){
  event.preventDefault();event.stopImmediatePropagation();
  // Multi-selection must not expand/collapse projects or open row details.
  if(row.dataset.primary!==undefined)sel=Number(row.dataset.primary);
 }
 if(!rowSelection.keys.size)sel=-1;
 queueMicrotask(paintRowSelection);
},true);
document.addEventListener('click',event=>{
 const button=event.target.closest('main section button');
 if(rowSelection.keys.size>1&&button&&['Редактировать','Изменить','Удалить','Архив / вернуть','Сохранить как типовой проект'].includes(button.textContent.trim())){
  event.preventDefault();event.stopImmediatePropagation();
  show('<p>Для этого действия выберите одну строку обычным щелчком.</p>');
 }
},true);
new MutationObserver(paintRowSelection).observe(document.querySelector('main'),{childList:true,subtree:true});
paintRowSelection();
