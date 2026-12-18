// Annual funds already contain either the activity total or the manual fallback.
function routineDay(value) {
  const date = new Date(value);
  if (!includeRoutine || date.getUTCDay() % 6 === 0) return 0;
  return annualFunds[date.getUTCFullYear()]?.routine ?? 0;
}

function routinePeriod(value, index, singleDay) {
  const monday = +value - ((new Date(value).getUTCDay() + 6) % 7) * day;
  let hours = singleDay ? routineDay(value) : 0;
  if (!singleDay) {
    for (let i = 0; i < 5; i++) hours += routineDay(monday + i * day);
  }
  return hours * capacityFor(index) / 40;
}

function loadInfo() {
  show(`<h2>Как считается загрузка</h2>
    <p><b>Стандартный режим</b> — проектные часы ÷ норма × 100%.</p>
    <p><b>С внепроектной занятостью</b> — (проектные + внепроектные часы) ÷ норма × 100%.</p>
    <p>При норме 40 ч и плане 34 ч загрузка равна 85%. Ещё 8 ч внепроектной работы дают 105%, перегрузка — 2 ч.</p>
    <p>Общие задачи линейки включены в проектные часы. У задач с подзадачами учитываются только часы конечных задач.</p>
    <p>Для каждого буднего дня берём среднее по активностям соответствующего года. Если таблица пуста, действует ручное значение. Для 20 ч в неделю берём половину значения полной ставки (40 ч).</p>
    <p>Для отдела суммируем часы и нормы сотрудников. Плюс означает резерв, минус — дефицит. Нажмите на ячейку, чтобы увидеть состав часов.</p>
    <p>Переключатель действует на таблицу, Heatmap, графики и отчёты. В годовом расчёте численности внепроектные часы всегда вычитаются из фонда один раз.</p>`);
}

const bands = [
  "#eff3f8",
  "#d9ebff",
  "#c6eddc",
  "#ffedb5",
  "#ffd7b3",
  "#f9b9b8",
];
const bandTitles = [
  "Нет задач",
  "До 50%",
  "До 80%",
  "До 100%",
  "До 120%",
  "Выше 120%",
];
let showSummary = true;
function loadLabel(p) {
  const rounded = Math.round(p);
  return (
    (p > rounded && [0, 50, 80, 100, 120].includes(rounded) ? ">" : "") +
    rounded +
    "%"
  );
}
function capacityCell(h, cap, click) {
  const pct = cap ? Number(((100 * h) / cap).toFixed(9)) : 0;
  const band = [0, 50, 80, 100, 120, Infinity].findIndex((x) => pct <= x);
  const free = Number((cap - h).toFixed(9));
  return (
    '<td class="heat normal"' +
    click +
    ' style="background:' +
    bands[band] +
    ";color:" +
    (band === 5 ? "#7b2429" : "#1c3854") +
    '">' +
    loadLabel(pct) +
    "<small>" +
    num(h) +
    " / " +
    num(cap) +
    " ч</small><strong>" +
    (free === 0
      ? "Без резерва"
      : (free > 0 ? "+" : "−") + num(Math.abs(free)) + " ч") +
    "</strong></td>"
  );
}
function updateSummary(view, ticks, width) {
  const host = $("#summary");

  const from = Math.max(0, Math.floor(view.scrollLeft / width + 0.5));
  const count = Math.max(1, Math.round((view.clientWidth - 218) / width));
  const period = ticks.slice(from, from + count);
  if (!period.length) return;
  if (!host || !showSummary) return;
  const annual = annualNeed(staffYear, annualFunds[staffYear]);
  let spare = 0,
    excess = 0,
    total = 0;
  const overloaded = new Set();
  for (const d of period) {
    const weekend = daily() && d.getUTCDay() % 6 === 0;
    if (weekend) continue;
    const hours = daily() ? dayHours(d) : weeklyHours(d);
    hours.forEach((h, j) => {
      const cap = capacityFor(j, daily());
      total += cap;
      spare += Math.max(0, cap - h);
      excess += Math.max(0, h - cap);
      if (h > cap) overloaded.add(j);
    });
  }
  const fmt = (d) =>
    d.toLocaleDateString("ru", {
      day: "numeric",
      month: "numeric",
      timeZone: "UTC",
    });
  const range =
    fmt(period[0]) +
    " — " +
    fmt(new Date(+period.at(-1) + (daily() ? 0 : 6) * day));
  host.innerHTML = [
    ["Период", range],
    ["Сотрудников", names.length],
    [
      "Загрузка",
      total ? num(((total - spare + excess) * 100) / total) + "%" : "—",
    ],
    [
      "Нужно за " + staffYear + " г.",
      annual.people + " чел. · " + fteText(annual.required) + " ст.",
    ],
    ["Перегружено", overloaded.size],
    ["Резерв", num(spare) + " ч"],
    ["Дефицит", num(excess) + " ч"],
  ]
    .map(([label, v]) => "<span>" + label + "<b>" + v + "</b></span>")
    .join("");
}
function goToday() {
  const now = localDay(),
    d = new Date(now);
  month = (d.getUTCFullYear() - 2026) * 12 + d.getUTCMonth();
  anchorDate =
    now -
    (daily() ? 1 : page === 4 || scale ? (d.getUTCDay() + 6) % 7 : 3) * day;
  draw();
}
function timeRange(view) {
  const slider = document.createElement("input");
  slider.type = "range";
  slider.id = "timeRange";
  slider.setAttribute("aria-label", "Перемещение по времени");
  $(".workspace").after(slider);
  slider.min = 0;
  slider.max = view.scrollWidth - view.clientWidth;
  slider.oninput = () => (view.scrollLeft = Number(slider.value));
  slider.onpointerdown = () => view.classList.add("sliding");
  const release = () => {
    view.classList.remove("sliding");
    view.dispatchEvent(new Event("scroll"));
  };
  slider.onlostpointercapture = slider.onpointercancel = release;
  return slider;
}
