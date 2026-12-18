function dataPanel() {
 modal.classList.add('data-panel');
 modal.addEventListener('close',()=>modal.classList.remove('data-panel'),{once:true});
 const sections=[['employees','Сотрудники: роли, ставки, цвета, примечания и архив'],['catalog','Справочники задач и шаблоны проектов'],['lines','Линейки продукции'],['tasks','Проекты и задачи: сроки, назначения, нормативы и зависимости'],['execution','Фактическое выполнение: прогресс, сроки и затраты'],['annual','Годовой фонд времени и внепроектная занятость']];
 modal.innerHTML=`<h2>Управление данными</h2><h3>Что экспортировать</h3>
 <label style="display:flex;gap:8px;align-items:center"><input type="checkbox" id="exportAll" checked style="width:auto"> Все данные</label>
 ${sections.map(([key,title])=>`<label style="display:flex;gap:8px;align-items:center"><input type="checkbox" name="exportSection" value="${key}" checked style="width:auto"> ${title}</label>`).join('')}
 <p><small>Проекты и задачи требуют сотрудников и справочников — они включаются автоматически. Настройки окна и авторизация не переносятся.</small></p>
 <button class="primary" data-exchange="export">Экспорт выбранного</button>
 <hr><h3>Начать работу из файла</h3><p>Импорт общего JSON-экспорта. Перед заменой текущих данных создаётся резервная копия.</p>
 <button data-exchange="import">Импорт данных</button>
 <hr><h3>Резервные копии</h3>
 <button data-action="backup">Создать резервную копию</button>
 <button data-action="database">Сохранить копию базы SQLite</button>
 <button data-action="folder">Открыть папку данных</button>
 <p role="status" aria-live="polite" style="overflow-wrap:anywhere"></p><div class="data-panel-footer"><button onclick="modal.close()">Закрыть</button></div>`;
 const boxes=[...modal.querySelectorAll('[name=exportSection]')],all=modal.querySelector('#exportAll');
 const sync=()=>{
  const checked=key=>boxes.find(b=>b.value===key).checked;
  if(checked('execution'))boxes.find(b=>b.value==='tasks').checked=true;
  if(checked('tasks'))for(const key of ['employees','catalog','lines'])boxes.find(b=>b.value===key).checked=true;
  for(const box of boxes)box.disabled=(box.value==='tasks'&&checked('execution'))||(['employees','catalog','lines'].includes(box.value)&&checked('tasks'));
  all.checked=boxes.every(b=>b.checked);all.indeterminate=!all.checked&&boxes.some(b=>b.checked);
  modal.querySelector('[data-exchange=export]').disabled=!boxes.some(b=>b.checked);
 };
 all.onchange=()=>{boxes.forEach(b=>b.checked=all.checked);sync()};boxes.forEach(b=>b.onchange=sync);sync();
 for(const button of modal.querySelectorAll('[data-action],[data-exchange]'))button.onclick=async()=>{
  const status=modal.querySelector('[role=status]'),controls=[...modal.querySelectorAll('button,input')];
  controls.forEach(b=>b.disabled=true);
  try{
   const action=button.dataset.exchange;
   let replace=false;
   if(action==='import')replace=confirm('После резервной копии текущие данные будут заменены содержимым файла. Продолжить?');
   if(action==='import'&&!replace){status.textContent='Импорт отменён.';return}
   status.textContent=action?await window.pywebview.api.exchange_data(action,boxes.filter(b=>b.checked).map(b=>b.value),replace)||'Операция отменена.':await window.pywebview.api.manage_data(button.dataset.action)||'';
   if(action==='import')await refreshDatabase();
  }catch{status.textContent='Не удалось выполнить операцию. Проверьте доступ к файлу.'}
  finally{controls.forEach(b=>b.disabled=false);sync()}
 };
 modal.showModal();
}
