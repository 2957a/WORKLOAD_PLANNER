let employeeProfiles={};
const employeeProfile=id=>employeeProfiles[id]||{role:'',team:'',color:'#3072dc',note:'',archived:0};
async function employeeExchange(action){
 if(action==='import'&&!confirm('Импорт CSV обновит сотрудников с совпадающим именем и добавит новых. Используйте формат экспорта: UTF-8, разделитель «;». Продолжить?'))return;
 try{
  const result=await window.pywebview.api.employee_csv(action);
  await refreshDatabase();
  if(result)show('<p>'+escapeText(result)+'</p>');
 }catch(error){show('<p>Не удалось выполнить обмен списком сотрудников.</p>')}
}
function employeeAction(action){
 const employee=action==='+ Добавить'?null:employees[sel];
 if(!employee&&action!=='+ Добавить')return show('<h2>Выберите сотрудника в таблице</h2>');
 const profile=employeeProfile(employee?.[0]);
 const archive=action==='Архив / вернуть';
 const deleting=action==='Удалить';
 modal.innerHTML=deleting
  ? '<h2>Удалить сотрудника?</h2><p>'+escapeText(employee[1])+'</p><p>Карточка сотрудника будет удалена. Если нужно сохранить её, используйте архив.</p>'
  : archive
  ? '<h2>'+(profile.archived?'Вернуть из архива?':'Архивировать сотрудника?')+'</h2><p>'+escapeText(employee[1])+'</p><p>Задачи и история сохранятся.</p>'
  : `<h2>${employee?'Редактирование сотрудника':'Новый сотрудник'}</h2>
     <label>Имя<input id="employeeName" maxlength="200"></label>
     <label>Должность или роль<input id="employeeRole" list="employeeRoles"></label>
     <datalist id="employeeRoles"></datalist>
     <label>Отдел или команда<input id="employeeTeam"></label>
     <label>Ставка занятости, часов в неделю<input id="employeeCapacity" inputmode="decimal" list="employeeCapacities"></label>
     <datalist id="employeeCapacities"><option>20</option><option>30</option><option>40</option></datalist>
     <label>Цвет на диаграмме и графиках<input id="employeeColor" type="color"></label>
     <label>Комментарий или примечание<textarea id="employeeNote" rows="3"></textarea></label>`;
 modal.insertAdjacentHTML('beforeend','<p role="status" aria-live="polite"></p><button class="primary">'+(deleting?'Удалить':archive?(profile.archived?'Вернуть':'Архивировать'):'Сохранить')+'</button><button onclick="modal.close()">Отмена</button>');
 if(!archive&&!deleting){
  const roles=new Map();
  for(const item of Object.values(employeeProfiles)){
   const role=(item.role||'').trim();
   if(role&&!roles.has(role.toLocaleLowerCase('ru')))roles.set(role.toLocaleLowerCase('ru'),role);
  }
  for(const role of [...roles.values()].sort((a,b)=>a.localeCompare(b,'ru')))$('#employeeRoles').append(new Option(role,role));
  for(const [id,value] of Object.entries({employeeName:employee?.[1]??'',employeeCapacity:employee?.[2]??40,employeeRole:profile.role,employeeTeam:profile.team,employeeColor:profile.color,employeeNote:profile.note}))$('#'+id).value=value;
 }
 const submit=modal.querySelector('.primary');
 submit.onclick=async()=>{
  submit.disabled=true;
  try{
   const api=window.pywebview.api;
   const error=deleting?await api.delete_employee(employee[0]):archive?await api.archive_employee(employee[0],profile.archived?0:1):await api.save_employee(employee?.[0]??null,$('#employeeName').value,$('#employeeCapacity').value,$('#employeeRole').value,$('#employeeTeam').value,$('#employeeColor').value,$('#employeeNote').value,profile.archived);
   if(error){modal.querySelector('[role=status]').textContent=error;return}
   sel=-1;await refreshDatabase();modal.close();
  }catch(error){modal.querySelector('[role=status]').textContent='Не удалось сохранить сотрудника.'}
  finally{submit.disabled=false}
 };
 modal.showModal();
}
