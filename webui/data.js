function dataPanel() {
  modal.innerHTML = `
    <h2>Управление данными</h2>
    <p>Для коллег передавайте только типовые задачи и шаблоны проектов. Проверьте примечания перед передачей.</p>
    <button data-action="export">Экспорт справочников</button>
    <button data-action="import">Импорт справочников</button>
    <hr>
    <p>Полная база содержит сотрудников, проекты, сроки и фактическую загрузку.</p>
    <button data-action="backup">Создать резервную копию</button>
    <button data-action="database">Экспорт всей базы</button>
    <button data-action="folder">Открыть папку данных</button>
    <p role="status" style="overflow-wrap:anywhere"></p>
    <button onclick="modal.close()">Закрыть</button>`;
  const status = modal.querySelector('[role=status]');
  const buttons = modal.querySelectorAll('button');
  for (const button of modal.querySelectorAll('[data-action]')) {
    button.onclick = async () => {
      const action = button.dataset.action;
      if (action === 'import' && !confirm('Добавить справочники из JSON? Перед импортом будет создана резервная копия. Одноимённые проекты останутся без изменений.')) return;
      if (action === 'database' && !confirm('Копия будет содержать все рабочие и персональные данные. Продолжить?')) return;
      buttons.forEach(b => b.disabled = true);
      try {
        status.textContent = await window.pywebview.api.manage_data(action) || '';
        if (action === 'import') await refreshDatabase();
      } catch {
        status.textContent = 'Не удалось выполнить операцию. Проверьте доступ к файлу.';
      } finally {
        buttons.forEach(b => b.disabled = false);
      }
    };
  }
  modal.showModal();
}
