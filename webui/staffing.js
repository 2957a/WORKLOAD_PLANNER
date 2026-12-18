let staffYear = new Date().getFullYear(),
  annualFunds = {};
let cachedAnnual;
function annualNeed(y, fund = {}) {
  if (cachedAnnual?.year !== y || cachedAnnual.tasks !== tasks) {
    cachedAnnual = {
      year: y,
      tasks,
      ...staffingPlan(Date.UTC(y, 0, 1), Date.UTC(y, 11, 31)),
    };
  }
  const { plan, days } = cachedAnnual;
  const available = capacityFor(names.length) / 40;
  return {
    ...cachedAnnual,
    available,
    ...staffing(
      plan,
      fund.gross ?? days * 8,
      days,
      fund.vacation ?? 0,
      fund.sick ?? 0,
      fund.routine ?? 0,
      available,
    ),
  };
}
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
    if (!rate && !taskPeriods[rowIds[i]]?.length) return;
    const task=tasks.find(t=>t[0]===rowIds[i]);
    const assignments=task?plannedAssignments(task):[{start:new Date(+stamp(a)).toISOString().slice(0,10),finish:new Date(+stamp(b)).toISOString().slice(0,10),hours:rate}];
    for(const assignment of assignments){
    const first = Math.max(Date.parse(assignment.start), start),
      last = Math.min(Date.parse(assignment.finish), end);
    if (last < first) continue;
    const hours =
      ((weekdays[(last - start) / day + 1] - weekdays[(first - start) / day]) *
        assignment.hours) /
      5;
    if (!hours) continue;
    const id = projectLines[root] || 0;
    if (!groups.has(id))
      groups.set(id, { projects: new Set(), hours: 0, done: 0 });
    const group = groups.get(id);
    if (!commonTasks.has(root)) group.projects.add(root);
    group.hours += hours;
    group.done += (hours * (executionRecords[rowIds[i]]?.progress || 0)) / 100;
    plan += hours;
    }
  });
  return { plan, groups, days: weekdays.at(-1) };
}

function openStaffing() {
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
  show(`<h2>Годовая потребность отдела</h2>
 <form id="staffForm">
 <label>Календарный год<select name="annualYear">${options(
   Array.from({ length: 101 }, (_, i) => 2000 + i),
   staffYear,
 )}</select></label>
 <div id="staffTotal" aria-live="polite"></div>
 <details><summary>Уточнить фонд времени на одну ставку</summary>
 <p>Укажите норму на одну полную ставку по производственному календарю до вычета отпусков и больничных. Если поле пустое, учитываются все дни с понедельника по пятницу по 8 часов.</p>
 <div class="fields">${input("gross", "Годовая норма рабочего времени, ч", "8 ч × дни пн–пт")}${input("routine", "Внепроектная занятость, ч/день")}${input("vacation", "Отпуск, ч")}${input("sick", "Больничные, ч")}</div><p>Во внепроектную занятость включайте только работу, которой нет в плане задач. Например, совещания и переписку. Вычет применяется ко всем дням пн–пт.</p></details>
 <p role="status"></p><button class="primary">Применить и сохранить на год</button><div id="staffLines"></div></form>
 <small>Средняя потребность = план отдела ÷ доступные часы одной ставки. Штат в ставках = сумма недельных норм ÷ 40. Округление вверх предполагает полную занятость и не учитывает пиковые нагрузки. Учитываются плановые часы с 1 января по 31 декабря. При неполном плане потребность будет занижена.</small>`);
  const form = $("#staffForm"),
    f = form.elements;
  const status = form.querySelector("[role=status]");
  const button = form.querySelector("button");
  let fund;
  function render(event) {
    status.textContent = "";
    button.disabled = true;
    $("#staffLines").innerHTML = "";
    try {
      const y = +f.annualYear.value;
      if (!event || event.target === f.annualYear) {
        for (const key of ["gross", "vacation", "sick", "routine"])
          f[key].value = annualFunds[y]?.[key] ?? "";
      }
      f.routine.disabled = !!activityYears[y]?.length;
      if(f.routine.disabled){
        f.routine.value=activityText(annualFunds[y].routine);
        status.textContent="Внепроектная занятость рассчитана по таблице за "+y+" год.";
      }
      const val = (key, fallback = 0) =>
        f[key].value.trim() ? Number(f[key].value.replace(",", ".")) : fallback;
      fund = {
        gross: val("gross", null),
        vacation: val("vacation"),
        sick: val("sick"),
        routine: f.routine.disabled ? annualFunds[y].routine : val("routine"),
      };
      const { plan, groups, days, available, required, net, people, balance } =
        annualNeed(y, fund);
      button.disabled = false;
      $("#staffTotal").innerHTML =
        `<div class="staffCards"><div>Задействовать<b>${people} чел.</b>Ставок по 40 ч — ${fteText(required)}</div><div>В штате, ставок<b>${fteText(available)}</b>${names.length} чел.</div><div>${balance < -1e-10 ? "Дефицит" : "Резерв"}, ставок<b style="color:${balance < -1e-10 ? "#ae392e" : "#116a55"}">${fteText(Math.abs(balance))}</b></div></div>
   <p>${days} дн. (пн–пт) · План ${hoursText(plan)} · Доступно на ставку ${hoursText(net)}</p>`;
      if (groups.size)
        $("#staffLines").innerHTML =
          '<h3>Вклад линеек за год</h3><div class="lineGrid"><b>Линейка</b><b>Проекты</b><b>План</b><b>Ставки</b><b>Готовность</b>' +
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
          "</div><p>Готовность по текущему прогрессу задач с учётом их плановых часов за год.</p>";
    } catch (e) {
      $("#staffTotal").textContent = e.message;
    }
  }
  form.onsubmit = async (e) => {
    e.preventDefault();
    if (button.disabled) return;
    const y = +f.annualYear.value,
      values = fund;
    button.disabled = true;
    try {
      const error = await window.pywebview.api.save_fund(
        y,
        values.gross,
        values.vacation,
        values.sick,
        values.routine,
      );
      if (error) {
        status.textContent = error;
        return;
      }
      annualFunds[y] = values;
      staffYear = y;
      modal.close();
      draw();
    } catch {
      status.textContent = "Не удалось сохранить настройки.";
    } finally {
      button.disabled = false;
    }
  };
  form.oninput = render;
  render();
}
