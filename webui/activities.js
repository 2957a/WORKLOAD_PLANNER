let activityYears = {},
  activityYear;
const activityText = (n) =>
  n.toLocaleString("ru", { maximumFractionDigits: 4 });
const periods = ["День", "Неделя", "Месяц", "Год"];
function activityPage() {
  activityYear ??= staffYear;
  const items = activityYears[activityYear] || [];
  const total = annualFunds[activityYear]?.routine || 0;
  $("main").innerHTML = `<section>
 <label>Год<select onchange="activityYear=+this.value;activityPage()">${options(
   Array.from({ length: 101 }, (_, i) => 2000 + i),
   activityYear,
 )}</select></label>
 ${btn("+ Добавить активность", "editActivity()", "primary")}
 ${!items.length && activityYears[activityYear - 1] ? btn("Скопировать прошлый год", "copyActivities()") : ""}
 <em></em><strong>${items.length ? "Итого" : "Ручное значение"} на сотрудника · ${activityText(total)} ч/день</strong></section>
 <div class="workspace"><div class="scroll"><table class="activities">
 <thead><tr><th>№</th><th>Активность</th><th>Мин., мин</th><th>Макс., мин</th>${periods.map((p) => "<th>" + p + "</th>").join("")}<th>Ч/день</th><th>Действия</th></tr></thead>
 <tbody>${
   items
     .map(
       (
         [name, low, high, count, period],
         i,
       ) => `<tr><td>${i + 1}</td><td>${escapeText(name)}</td>
 <td>${activityText(low)}</td><td>${activityText(high)}</td>
 ${periods.map((_, j) => "<td>" + (period === j ? activityText(count) : "—") + "</td>").join("")}
 <td><b>${activityText(((low + high) * count) / (120 * [1, 5, 20, 240][period]))}</b></td>
 <td>${btn("Изменить", "editActivity(" + i + ")")} ${btn("Удалить", "removeActivity(" + i + ")")}</td></tr>`,
     )
     .join("") ||
   '<tr><td colspan="10">Добавьте первую активность. Таблица заменит ручное значение в расчёте численности за этот год.</td></tr>'
 }</tbody></table></div></div>
 <article>Часы на сотрудника в день = среднее время выполнения × число раз за период ÷ 60 ÷ дни периода. Для недели принято 5 дней, месяца — 20, года — 240.</article>`;
}
function saveActivities(items) {
  return window.pywebview.api.save_activities(
    activityYear,
    activityYears[activityYear] || [],
    items,
  );
}
async function applyActivities(items) {
  const error = await saveActivities(items);
  if (error) show(escapeText(error));
  else await refreshDatabase();
}
function copyActivities() {
  if (confirm("Использовать активности прошлого года вместо ручного значения?"))
    return applyActivities(activityYears[activityYear - 1]);
}
function removeActivity(i) {
  const items = activityYears[activityYear];
  if (
    confirm(
      "Удалить активность «" +
        items[i][0] +
        "»?" +
        (items.length === 1
          ? " Будет восстановлено прежнее ручное значение или 0."
          : ""),
    )
  )
    return applyActivities(items.filter((_, j) => i !== j));
}
function editActivity(i) {
  const items = activityYears[activityYear] || [];
  const [name, low, high, count, period] = items[i] || ["", "", "", 1, 0];
  const f = editor(
    i == null ? "Новая активность" : "Изменить активность",
    `<label>Название<input name="title" maxlength="300" required></label>
 <div class="fields"><label>Минимум, мин<input name="low" inputmode="decimal" required></label>
 <label>Максимум, мин<input name="high" inputmode="decimal" required></label>
 <label>Сколько раз за период<input name="frequency" inputmode="decimal" required></label>
 <label>Период<select name="period">${options(periods, periods[period])}</select></label></div>
 <p>Учитывайте только то, что не входит в план проектов. При фиксированной длительности укажите её в обоих полях.</p>`,
    () => {
      const next = items.slice();
      const values = [f.low, f.high, f.frequency].map((el) =>
        Number(el.value.trim().replace(",", ".")),
      );
      if (
        !values.every(Number.isFinite) ||
        values[0] < 0 ||
        values[1] < values[0] ||
        values[1] <= 0 ||
        values[2] <= 0
      )
        return "Проверьте диапазон времени и число выполнений.";
      next[i ?? items.length] = [
        f.title.value.trim(),
        ...values,
        f.period.selectedIndex,
      ];
      return saveActivities(next);
    },
  );
  f.title.value = name;
  f.low.value = low;
  f.high.value = high;
  f.frequency.value = count;
}
