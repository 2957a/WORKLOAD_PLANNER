let staffingRange;
const fteText = (n) =>
  n.toLocaleString("ru", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });

function staffing(plan, gross, days, vacation, sick, routine, available) {
  if (
    ![plan, gross, days, vacation, sick, routine, available].every(
      (v) => Number.isFinite(v) && v >= 0,
    )
  )
    throw Error("Введите неотрицательные числа.");
  const net = gross - vacation - sick - days * routine;
  if (!days || net <= 0)
    throw Error(
      "Нет доступных рабочих часов. Проверьте период, фонд и вычеты.",
    );
  const required = plan / net;
  return {
    net,
    required,
    people: required > 0 ? Math.max(1, Math.ceil(required - 1e-10)) : 0,
    balance: available - required,
  };
}

function staffingPlan(start, end) {
  if (!Number.isFinite(start + end) || start > end || end - start > 3660 * day)
    throw Error("Укажите период до 10 лет.");
  const weekdays = [0];
  for (let t = start; t <= end; t += day)
    weekdays.push(weekdays.at(-1) + (new Date(t).getUTCDay() % 6 ? 1 : 0));
  const rootIndices = new Set(roots);
  const groups = new Map();
  let plan = 0,
    root;
  rows.forEach(([, , a, b, rate], i) => {
    if (rootIndices.has(i)) root = rowIds[i];
    if (!rate) return;
    const first = Math.max(+stamp(a), start),
      last = Math.min(+stamp(b), end);
    if (last < first) return;
    const hours =
      ((weekdays[(last - start) / day + 1] - weekdays[(first - start) / day]) *
        rate) /
      5;
    if (!hours) return;
    const id = projectLines[root] || 0;
    if (!groups.has(id))
      groups.set(id, { projects: new Set(), hours: 0, done: 0 });
    const group = groups.get(id);
    group.projects.add(root);
    group.hours += hours;
    group.done += (hours * (executionRecords[rowIds[i]]?.progress || 0)) / 100;
    plan += hours;
  });
  return { plan, groups, days: weekdays.at(-1) };
}

function openStaffing() {
  const [start, end] = staffingRange || [localDay(), localDay() + 6 * day];
  modal.classList.add("editor");
  modal.addEventListener("close", () => modal.classList.remove("editor"), {
    once: true,
  });
  const input = (key, title, placeholder = "0") =>
    "<label>" +
    title +
    '<input name="' +
    key +
    '" inputmode="decimal" placeholder="' +
    placeholder +
    '"></label>';
  show(`<h2>Численность отдела</h2>
 <form id="staffForm"><div class="fields">
 <label>С<input name="from" type="date" value="${isoDate(start)}"></label>
 <label>По включительно<input name="to" type="date" value="${isoDate(end)}"></label></div>
 <div id="staffTotal" aria-live="polite"></div>
 <details><summary>Уточнить фонд времени на одну ставку</summary>
 <p>За весь период на одного сотрудника. Вычитайте только то, что не вошло в план задач. При изменении дат вычеты и фонд сбросятся.</p>
 <div class="fields">${input("gross", "Фонд до вычетов, ч", "8 ч × дни пн–пт")}${input("routine", "Регулярная работа, ч/день")}${input("vacation", "Отпуск, ч")}${input("sick", "Больничные, ч")}</div></details>
 <div id="staffLines"></div></form>
 <small>Средняя потребность = план отдела ÷ доступные часы одной ставки. Штат в ставках = сумма недельных норм ÷ 40. Округление вверх предполагает полную занятость и не учитывает пиковые нагрузки. Настройки действуют до закрытия окна.</small>`);
  const form = $("#staffForm"),
    f = form.elements;
  form.onsubmit = (e) => e.preventDefault();
  let data;
  function render(event) {
    $("#staffLines").innerHTML = "";
    try {
      if (!event || event.target.type === "date") {
        data = null;
        for (const key of ["gross", "routine", "vacation", "sick"])
          f[key].value = "";
        data = staffingPlan(Date.parse(f.from.value), Date.parse(f.to.value));
      }
      if (!data) throw Error("Проверьте даты.");
      const { plan, groups, days } = data;
      const val = (name, fallback = 0) =>
        f[name].value.trim()
          ? Number(f[name].value.replace(",", "."))
          : fallback;
      const available = capacityFor(names.length) / 40;
      const { required, net, people, balance } = staffing(
        plan,
        val("gross", days * 8),
        days,
        val("vacation"),
        val("sick"),
        val("routine"),
        available,
      );
      $("#staffTotal").innerHTML =
        `<div class="staffCards"><div>Нужно ставок<b>${fteText(required)}</b>${people} чел. при 40 ч/нед.</div><div>В штате, ставок<b>${fteText(available)}</b>${names.length} чел.</div><div>${balance < -1e-10 ? "Дефицит" : "Резерв"}, ставок<b style="color:${balance < -1e-10 ? "#ae392e" : "#116a55"}">${fteText(Math.abs(balance))}</b></div></div>
   <p>${days} дн. (пн–пт) · План ${hoursText(plan)} · Доступно на ставку ${hoursText(net)}</p>`;
      if (groups.size)
        $("#staffLines").innerHTML =
          '<h3>Вклад линеек за период</h3><div class="lineGrid"><b>Линейка</b><b>Проекты</b><b>План</b><b>Ставки</b><b>Готовность</b>' +
          [...groups]
            .map(
              ([id, g]) =>
                "<span>" +
                escapeText(
                  productLibrary.find((l) => l[0] === id)?.[1] || "Без линейки",
                ) +
                "</span><span>" +
                g.projects.size +
                "</span><span>" +
                hoursText(g.hours) +
                "</span><span>" +
                fteText(g.hours / net) +
                "</span><span>" +
                percent(g.done / g.hours) +
                "</span>",
            )
            .join("") +
          "</div><p>Готовность по текущему прогрессу задач с учётом их плановых часов за период.</p>";
    } catch (e) {
      $("#staffTotal").textContent = e.message;
    }
  }
  form.oninput = render;
  render();
}
