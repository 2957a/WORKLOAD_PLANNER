function openTaskPeriods(){
 const task=tasks.find(t=>t[0]===rowIds[sel]);
 if(!task)return show('<p>Выберите задачу в таблице.</p>');
 if(tasks.some(t=>t[3]===task[0]))return show('<p>Выберите конечную задачу без подзадач.</p>');
 let periods=structuredClone(taskPeriods[task[0]]||[{id:null,start:task[4],finish:task[5],assignments:[{employee:task[2],weekly_hours:task[6]}]}]);
 modal.classList.add('editor');modal.addEventListener('close',()=>modal.classList.remove('editor'),{once:true});
 function drawPeriods(){
  modal.innerHTML='<h2>Периоды и исполнители</h2><p></p><div id="period-list"></div><button type="button" id="period-add">＋ Добавить период</button><p role="status"></p><button class="primary" id="period-save">Сохранить</button><button type="button" onclick="modal.close()">Отмена</button>';
  modal.querySelector('p').textContent=task[1]+' · часы указываются отдельно для каждого исполнителя за полную неделю. При переходе к факту периоды сохраняются.';
  const list=modal.querySelector('#period-list');
  periods.forEach((period,i)=>{
   const section=document.createElement('section');section.className='period-editor';
   section.innerHTML='<strong>Период '+(i+1)+'</strong><div class="fields"><label>Начало<input type="date" data-start></label><label>Окончание<input type="date" data-finish></label></div><div data-people></div><button type="button" data-add>＋ Исполнитель</button><button type="button" data-remove>Удалить период</button>';
   const start=section.querySelector('[data-start]'),finish=section.querySelector('[data-finish]');start.value=period.start;finish.value=period.finish;
   start.onchange=()=>period.start=start.value;finish.onchange=()=>period.finish=finish.value;
   const people=section.querySelector('[data-people]');
   period.assignments.forEach((a,j)=>{
    const row=document.createElement('div');row.className='period-person';row.innerHTML='<label>Исполнитель<select></select></label><label>Часов / нед.<input inputmode="decimal"></label><button type="button" data-fact>Факт</button><button type="button" data-remove aria-label="Убрать исполнителя">×</button>';
    const select=row.querySelector('select');for(const e of employees){if(!employeeProfile(e[0]).archived||e[0]===a.employee)select.add(new Option(e[1],e[0]))};select.value=a.employee;select.onchange=()=>a.employee=+select.value;
    const hours=row.querySelector('input');hours.value=a.weekly_hours;hours.oninput=()=>a.weekly_hours=hours.value;
    row.querySelector('[data-remove]').onclick=()=>{period.assignments.splice(j,1);drawPeriods()};
    const fact=row.querySelector('[data-fact]');fact.title='Сохранить периоды и внести факт';fact.onclick=async()=>{
     fact.disabled=true;
     try{
      const error=await window.pywebview.api.save_periods(task[0],periods);
      if(error){modal.querySelector('[role=status]').textContent=error;return}
      await refreshDatabase();
      const saved=(taskPeriods[task[0]]||[]).find(p=>p.start===period.start&&p.finish===period.finish);
      const person=saved?.assignments.find(p=>p.employee===a.employee);
      if(!person){modal.querySelector('[role=status]').textContent='Назначение не найдено. Обновите данные и повторите.';return}
      periods=structuredClone(taskPeriods[task[0]]);
      openAssignmentFact(saved,person);
     }catch{modal.querySelector('[role=status]').textContent='Не удалось сохранить периоды и открыть факт.'}
     finally{fact.disabled=false}
    };
    people.append(row);
   });
   section.querySelector('[data-add]').onclick=()=>{const e=employees.find(e=>!employeeProfile(e[0]).archived&&!period.assignments.some(a=>a.employee===e[0]));if(e){period.assignments.push({employee:e[0],weekly_hours:task[6]});drawPeriods()}};
   section.querySelector('[data-remove]').onclick=()=>{periods.splice(i,1);drawPeriods()};list.append(section);
  });
  modal.querySelector('#period-add').onclick=()=>{periods.push({id:null,start:task[4],finish:task[5],assignments:[{employee:task[2],weekly_hours:task[6]}]});drawPeriods()};
  modal.querySelector('#period-save').onclick=async e=>{e.target.disabled=true;try{const error=await window.pywebview.api.save_periods(task[0],periods);if(error){modal.querySelector('[role=status]').textContent=error;return}await refreshDatabase();modal.close()}catch{modal.querySelector('[role=status]').textContent='Не удалось сохранить периоды.'}finally{e.target.disabled=false}};
 }
 function openAssignmentFact(period,a){
  modal.close();
  modal.innerHTML='<h2>Факт исполнителя</h2><p></p><form id="period-fact"><div class="fields"><label>Начало<input name="start" type="date"></label><label>Окончание<input name="finish" type="date"></label><label>Готовность, %<input name="progress" type="number" min="0" max="100" required></label><label>Затрачено, ч<input name="spent" inputmode="decimal"></label></div><label>Причина отклонения / комментарий<input name="reason"></label><p role="status"></p><button class="primary">Сохранить</button><button type="button" onclick="modal.close()">Отмена</button></form>';
  modal.querySelector('p').textContent=(employees.find(e=>e[0]===a.employee)?.[1]||'Исполнитель')+' · '+period.start+' — '+period.finish;
  const form=modal.querySelector('#period-fact');for(const [field,value] of Object.entries({start:a.actual_start,finish:a.actual_finish,progress:a.progress??0,spent:a.actual_hours,reason:a.reason}))form.elements[field].value=value??'';
  const warning=document.createElement('p');warning.className='period-warning';form.insertBefore(warning,form.querySelector('[role=status]'));
  function checkFact(){const messages=[];if(form.elements.start.value&&form.elements.start.value<period.start)messages.push('Начало раньше плана.');if(form.elements.finish.value&&form.elements.finish.value>period.finish)messages.push('Окончание позже плана.');if(form.elements.start.value&&form.elements.finish.value){const first=Date.parse(period.start),last=Date.parse(period.finish);let days=0;for(let t=first;t<=last;t+=day)if(new Date(t).getUTCDay()%6)days++;const planned=days*(+a.weekly_hours)/5,spent=Number(form.elements.spent.value.replace(',','.'));if(form.elements.spent.value&&spent>planned)messages.push('Фактические часы выше плановых ('+num(planned)+' ч).');for(const [id,entries] of Object.entries(taskPeriods))if(+id!==task[0])for(const p of entries)for(const other of p.assignments)if(other.employee===a.employee&&other.actual_start&&other.actual_finish&&other.actual_start<=form.elements.finish.value&&other.actual_finish>=form.elements.start.value){const name=tasks.find(t=>t[0]===+id)?.[1]||'другая задача';messages.push('Возможное пересечение дат с задачей «'+name+'». Время выполнения не указано, проверьте записи.')}}warning.textContent=messages.join(' ')}
  form.addEventListener('input',checkFact);checkFact();
  form.onsubmit=async e=>{e.preventDefault();const button=form.querySelector('.primary');button.disabled=true;try{const error=await window.pywebview.api.save_period_fact(period.id,a.employee,Object.fromEntries(new FormData(form)));if(error){form.querySelector('[role=status]').textContent=error;return}await refreshDatabase();modal.close()}catch{form.querySelector('[role=status]').textContent='Не удалось сохранить факт.'}finally{button.disabled=false}};modal.showModal();
 }
 drawPeriods();modal.showModal();
}
