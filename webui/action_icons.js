// Small, self-contained outline icons; button labels remain the source of truth.
const actionIcons={
 users:'<circle cx="9" cy="8" r="3"/><path d="M3 19v-1a6 6 0 0 1 12 0v1M16 5a3 3 0 0 1 0 6m2 3a5 5 0 0 1 3 5"/>',
 userPlus:'<circle cx="9" cy="8" r="3"/><path d="M3 19v-1a6 6 0 0 1 12 0v1M18 8v6m-3-3h6"/>',
 list:'<path d="M9 6h12M9 12h12M9 18h12M3 6l1 1 2-2M3 12l1 1 2-2M3 18l1 1 2-2"/>',
 folder:'<path d="M3 6a2 2 0 0 1 2-2h5l2 2h7a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
 gantt:'<path d="M4 5h10M4 10h16M8 15h9M4 20h12"/>',
 chart:'<path d="M4 20V10h4v10M10 20V4h4v16M16 20v-7h4v7M2 20h20"/>',
 clock:'<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
 plus:'<path d="M12 5v14M5 12h14"/>',
 edit:'<path d="M4 20l4-.8L20 7l-3-3L5 16zM14 7l3 3"/>',
 archive:'<rect x="4" y="7" width="16" height="13" rx="2"/><path d="M3 4h18v3H3zM10 11h4"/>',
 trash:'<path d="M4 7h16M9 7V4h6v3m3 0-1 13H7L6 7m4 4v5m4-5v5"/>',
 upload:'<path d="M12 16V4m-4 4 4-4 4 4M4 16v4h16v-4"/>',
 download:'<path d="M12 4v12m-4-4 4 4 4-4M4 17v3h16v-3"/>',
 database:'<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 2 16 2 16 0V5M4 12c0 2 16 2 16 0"/>',
 filter:'<path d="M3 5h18l-7 8v6l-4 2v-8z"/>',
 calendar:'<rect x="3" y="4" width="18" height="17" rx="2"/><path d="M7 2v4m10-4v4M3 9h18M12 13v4m-2-2h4"/>',
 refresh:'<path d="M20 7V3l-2 2a9 9 0 0 0-14 3M4 17v4l2-2a9 9 0 0 0 14-3"/>',
 report:'<path d="M6 3h8l4 4v14H6zM14 3v5h4M9 17v-3m3 3v-6m3 6v-2"/>',
 link:'<path d="M10 13a5 5 0 0 0 7 0l3-3a5 5 0 0 0-7-7l-2 2M14 11a5 5 0 0 0-7 0l-3 3a5 5 0 0 0 7 7l2-2"/>',
 info:'<circle cx="12" cy="12" r="9"/><path d="M12 11v5m0-8h.01"/>',
 close:'<path d="M6 6l12 12M18 6 6 18"/>',
 save:'<path d="M5 3h12l3 3v15H4V3zm3 0v6h8V3M8 21v-8h8v8"/>',
 eye:'<path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
 copy:'<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h3"/>',
 check:'<path d="M5 12l5 5L20 6"/>',
 layers:'<path d="m12 3 9 5-9 5-9-5zm-9 9 9 5 9-5M3 16l9 5 9-5"/>'
};
const actionIconNames={
 'Сотрудники':'users','Справочник задач':'list','Справочник проектов':'folder','Задачи':'list','Диаграмма Ганта':'gantt','Загрузка':'chart','Внепроектная занятость':'clock',
 'Создать':'plus','+ Добавить':'userPlus','+ Добавить активность':'plus','+ Задача':'plus','+ Общая задача':'plus','+ Проект':'folder','+ Добавить проект':'folder','+ Линейка':'layers','Линейки продукции':'layers',
 'Редактировать':'edit','Изменить':'edit','Архив / вернуть':'archive','Удалить':'trash','Импорт CSV':'upload','Экспорт CSV':'download','Экспорт выбранного':'download','Импорт данных':'upload',
 'Создать резервную копию':'database','Сохранить копию базы SQLite':'database','Открыть папку данных':'folder','Управление данными':'database','Сбросить вид':'refresh','Проверить обновления':'refresh',
 'Сегодня':'calendar','Фильтры':'filter','Сбросить все фильтры':'filter','Внести факт':'check','Зависимости':'link','Численность':'users','Отчёт':'report','ⓘ Как считается загрузка?':'info',
 'Закрыть':'close','Отмена':'close','Сохранить':'save','Предпросмотр проекта':'eye','Скопировать прошлый год':'copy','Сохранить как типовой проект':'save','На диаграмму':'gantt',
 'Обычный':'list','Heatmap':'layers','Графики':'chart','Свернуть':'gantt','Развернуть':'gantt','Проекты':'folder'
};
function addActionIcons(root){
 const buttons=root.matches?.('button')?[root]:(root.querySelectorAll?.('button')||[]);
 for(const button of buttons){
  if(button.dataset.actionIcon)continue;
  const label=button.textContent.trim();let key=actionIconNames[label];
  if(!key&&label.startsWith('↻')&&label.includes('Обновить'))key='refresh';
  if(!key)continue;
  const icon=document.createElement('span');icon.className='action-icon';icon.setAttribute('aria-hidden','true');
  icon.innerHTML='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'+actionIcons[key]+'</svg>';
  if(button.closest('nav')||button.closest('dialog.data-panel'))icon.classList.add('action-icon-tile');
  if(key==='trash')icon.classList.add('action-icon-danger');
  button.dataset.actionIcon=key;
  button.prepend(icon);
 }
}
addActionIcons(document);
new MutationObserver(records=>{for(const r of records)for(const n of r.addedNodes)if(n.nodeType===Node.ELEMENT_NODE)addActionIcons(n)}).observe(document.body,{childList:true,subtree:true});
