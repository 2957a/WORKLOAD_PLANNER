function cardTimelineDate(value){
 if(!value)return 'Не указано';
 const match=/^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
 return match ? `${match[3]}.${match[2]}.${match[1]}` : 'Не указано';
}
function cardTimelineItem(title,date,detail,state='planned'){
 return `<li class="timeline-item timeline-${state}"><span class="timeline-dot" aria-hidden="true"></span><div><small>${escapeText(date)}</small><strong>${escapeText(title)}</strong>${detail?`<span>${escapeText(detail)}</span>`:''}</div></li>`;
}
function taskTimelineEntries(task){
 const record=executionRecords[task[0]];
 const out=[cardTimelineItem('Начало по плану',cardTimelineDate(task[4]),'Текущий план')];
 if(record?.start)out.push(cardTimelineItem('Начало работ',cardTimelineDate(record.start),'Фактическая дата','done'));
 if(record?.finish)out.push(cardTimelineItem('Работа завершена',cardTimelineDate(record.finish),'Фактическая дата','done'));
 else if(record?.start)out.push(cardTimelineItem('В работе',`Готовность ${record.progress}%`,record.spent==null?'':`Затрачено ${num(record.spent)} ч`,'active'));
 out.push(cardTimelineItem('Окончание по плану',cardTimelineDate(task[5]),'Текущий план'));
 return out.join('');
}
function timelineComparison(items){
 const rows=items.map(task=>{
  const record=executionRecords[task[0]];
  const status=record?.finish?'Завершено':record?.start?`В работе · ${record.progress}%`:'Не начато';
  const state=record?.finish?'done':record?.start?'active':'planned';
  const fact=record?.start||record?.finish
   ? `${cardTimelineDate(record.start)} — ${cardTimelineDate(record.finish)}`
   : 'Не указано';
  return `<li class="timeline-comparison-row"><div class="timeline-comparison-name">${escapeText(task[1])}</div><div class="timeline-comparison-cell timeline-plan"><span class="timeline-dot" aria-hidden="true"></span><small>${escapeText(cardTimelineDate(task[4]))}<br>— ${escapeText(cardTimelineDate(task[5]))}</small></div><div class="timeline-comparison-cell timeline-${state}"><span class="timeline-dot" aria-hidden="true"></span><small>${escapeText(fact).replace(' — ', '<br>— ')}</small><span>${escapeText(status)}</span></div></li>`;
 }).join('');
 return `<h3>Этапы и сроки</h3><div class="timeline-columns"><strong>План</strong><strong>Факт</strong></div><ol class="card-timeline timeline-comparison">${rows}</ol>`;
}
function timelineCard(){
 const line=selectedTimelineLine!=null?productLibrary.find(([id])=>id===selectedTimelineLine):null;
 if(line){
  const plan=linePlan(line[0]);
  const members=[...plan.projects,...plan.shared].sort((a,b)=>a[4].localeCompare(b[4]));
  return `<aside class="timeline-card"><small>КАРТОЧКА ЛИНЕЙКИ</small><h2>${escapeText(line[1])}</h2>${members.length?timelineComparison(members):'<h3>Этапы и сроки</h3><p>В линейке пока нет проектов и общих задач.</p>'}</aside>`;
 }
 const task=tasks.find(t=>t[0]===rowIds[sel]);
 if(!task)return '<aside class="timeline-card"><small>КАРТОЧКА</small><h2>Выберите задачу, проект или линейку</h2></aside>';
 const children=tasks.filter(t=>t[3]===task[0]).sort((a,b)=>a[4].localeCompare(b[4]));
 const assignees=taskAssigneeNames(task);
 return `<aside class="timeline-card"><small>КАРТОЧКА ${children.length?'ПРОЕКТА / ЭТАПА':'ЗАДАЧИ'}</small><h2>${escapeText(task[1])}</h2>${btn('Внести факт','editExecution()')}${btn('Зависимости','editLinks()')}<hr><small>Исполнители</small><p><b>${assignees||'—'}</b></p>${timelineComparison(children.length?children:[task])}</aside>`;
}
