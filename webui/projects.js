let projectLibrary = [],
  taskColors = {};
const isoDate = (ms) => new Date(ms).toISOString().slice(0, 10);
const localDay = () => {
  const d = new Date();
  return Date.UTC(d.getFullYear(), d.getMonth(), d.getDate());
};
const workday = (ms) =>
  ms + [1, 0, 0, 0, 0, 0, 2][new Date(ms).getUTCDay()] * day;
function plannedEnd(ms, count) {
  const start = workday(ms),
    index = new Date(start).getUTCDay() - 1;
  return start + (count - 1 + 2 * Math.floor((index + count - 1) / 5)) * day;
}
const durationOf = (t) => t.count * (t.unit === "Рабочие недели" ? 5 : 1);
function totals(ids) {
  const items = catalog.filter((t) => ids.includes(t.id));
  return (
    items.length +
    " этапов · " +
    items.reduce((s, t) => s + durationOf(t), 0) +
    " раб. дн. · " +
    num(items.reduce((s, t) => s + t.total, 0)) +
    " ч"
  );
}
function libraryPage() {
  $("main").innerHTML =
    "<section>" +
    btn("Линейки продукции", "manageLines()") +
    btn("+ Добавить проект", "editProject()", "primary") +
    '<span>Шаблоны для создания новых проектов</span></section><div class="workspace"><div class="scroll"><table><thead><tr><th>Название шаблона</th><th>Состав и трудоёмкость</th><th>Действия</th></tr></thead><tbody>' +
    projectLibrary
      .map(
        (p, i) =>
          "<tr><td><strong>" +
          escapeText(p.name) +
          "</strong>" +
          (p.dynamic ? " · весь справочник" : "") +
          "</td><td>" +
          totals(p.ids) +
          "</td><td>" +
          btn(
            "Создать проект",
            "taskAction('+ Проект',null,projectLibrary[" + i + "])",
          ) +
          btn("Изменить", "editProject(projectLibrary[" + i + "])") +
          btn("Удалить", "deleteProject(" + i + ")") +
          "</td></tr>",
      )
      .join("") +
    "</tbody></table></div></div>";
}
async function deleteProject(i) {
  const p = projectLibrary[i];
  if (
    !confirm("Удалить шаблон «" + p.name + "»? Созданные проекты сохранятся.")
  )
    return;
  const error = await window.pywebview.api.save_project_template(
    p.id,
    "",
    null,
  );
  if (error) alert(error);
  else await refreshDatabase();
}
function editor(title, body, save) {
  modal.classList.add("editor");
  modal.addEventListener("close", () => modal.classList.remove("editor"), {
    once: true,
  });
  modal.innerHTML =
    "<h2>" +
    title +
    '</h2><form id="planForm">' +
    body +
    '<p role="status"></p><div class="actions"><button type="button" onclick="modal.close()">Отмена</button><button class="primary">Сохранить</button></div></form>';
  const form = $("#planForm"),
    button = form.querySelector("button.primary");
  form.onsubmit = async (e) => {
    e.preventDefault();
    if (button.disabled) return;
    button.disabled = true;
    try {
      const error = await save();
      if (error) form.querySelector("[role=status]").textContent = error;
      else if (error !== false) {
        await refreshDatabase();
        modal.close();
      }
    } catch (e) {
      console.error(e);
      form.querySelector("[role=status]").textContent =
        "Ошибка операции. Проверьте данные.";
    } finally {
      button.disabled = false;
    }
  };
  modal.showModal();
  return form.elements;
}
function checklist(host, ids, change) {
  host.innerHTML =
    '<div class="tools"><input type="search" placeholder="Найти по №, названию или категории"><button type="button">Выбрать все</button><button type="button">Снять все</button></div><div class="checklist"></div><p class="total"></p>';
  const list = host.querySelector(".checklist");
  for (const t of catalog) {
    const row = document.createElement("label");
    row.innerHTML =
      '<input type="checkbox" value="' +
      t.id +
      '"><b>' +
      t.id +
      "</b><span>" +
      escapeText(t.name) +
      "<small>" +
      escapeText(t.category) +
      "</small></span><small>" +
      durationOf(t) +
      " дн. · " +
      num(t.total) +
      " ч</small>";
    row.firstChild.checked = ids.includes(t.id);
    list.append(row);
  }
  const read = () =>
    Array.from(list.querySelectorAll(":checked"), (x) => +x.value);
  function update() {
    const selected = read();
    host.querySelector(".total").textContent = totals(selected);
    change?.(selected);
  }
  host.querySelector("input").oninput = (e) => {
    for (const row of list.children)
      row.hidden = !row.textContent
        .toLowerCase()
        .includes(e.target.value.trim().toLowerCase());
  };
  host.querySelectorAll("button").forEach(
    (b, i) =>
      (b.onclick = () => {
        for (const row of list.children) row.firstChild.checked = !i;
        update();
      }),
  );
  list.onchange = update;
  update();
  return read;
}
let taskSources = {};

function colorSample(color) {
  const hex = /^#[0-9a-f]{6}$/i.test(color) ? color : "#2177df";
  return (
    '<span class="colorSample" style="background-color:' +
    hex +
    '" title="' +
    hex +
    '" role="img" aria-label="Цвет ' +
    hex +
    '"></span>'
  );
}

function saveAsProject() {
  const first = group(sel);
  if (first === undefined || !rows[sel] || commonTasks.has(rowIds[first])) {
    show("<h2>Выберите проект или его задачу</h2>");
    return;
  }
  const end = roots.find((i) => i > first) ?? rows.length;
  const ids = new Set();
  const skipped = [];
  const parents = new Set(tasks.map((t) => t[3]));
  for (let i = first; i < end; i++) {
    const key = rowIds[i];
    if (parents.has(key)) continue;
    const source = taskSources[key];
    const t = catalog.find((t) => t.id === source);
    if (!t || ids.has(source)) skipped.push(rows[i][0]);
    else ids.add(source);
  }
  const root = tasks.find((t) => t[0] === rowIds[first]);
  editProject({ name: root[1], ids: [...ids] });
  if (skipped.length) {
    $("#composition").insertAdjacentHTML(
      "beforebegin",
      "<p>Проверьте состав. Повторные этапы и задачи без действующего норматива не добавлены автоматически — " +
        skipped.join(", ") +
        ".</p>",
    );
  }
}

function editProject(p) {
  const f = editor(
    p?.id ? "Изменить шаблон" : "Добавить проект в справочник",
    '<label>Название шаблона<input name="title" required maxlength="200"></label><div id="composition"></div>',
    () =>
      window.pywebview.api.save_project_template(
        p?.id ?? null,
        f.title.value,
        read(),
      ),
  );
  f.title.value = p?.name ?? "";
  const read = checklist($("#composition"), p?.ids ?? []);
}
function openCreateDialog() {
  modal.innerHTML = `<div class="create-choice"><h2>Что создать?</h2>
    <p>Выберите элемент, который хотите добавить.</p>
    <div class="create-choice-options">
      <button type="button" data-create-kind="line"><strong>Линейка</strong><small>Объединяет проекты и общие задачи</small></button>
      <button type="button" data-create-kind="project"><strong>Проект</strong><small>Проект в составе линейки</small></button>
      <button type="button" data-create-kind="common" ${productLibrary.length ? '' : 'disabled'}><strong>Общая задача</strong><small>${productLibrary.length ? 'Работа, относящаяся ко всей линейке' : 'Сначала создайте линейку'}</small></button>
      <button type="button" data-create-kind="task"><strong>Задача</strong><small>Задача в проекте или отдельная задача</small></button>
    </div><div class="create-choice-footer"><button type="button" data-create-cancel>Отмена</button></div></div>`;
  modal.querySelector('[data-create-cancel]').onclick = () => modal.close();
  for (const button of modal.querySelectorAll('[data-create-kind]')) {
    button.onclick = () => {
      const kind = button.dataset.createKind;
      modal.close();
      if (kind === 'line') manageLines();
      else if (kind === 'project') taskAction('+ Проект');
      else if (kind === 'common') addCommonTask();
      else taskAction('+ Задача');
    };
  }
  modal.showModal();
}

function addCommonTask() {
  taskAction("+ Задача", null, null, true);
}

function taskAction(action, template = null, preset = null, shared = false) {
  const adding = action.startsWith("+"),
    project = action === "+ Проект";
  const byId = new Map(tasks.map((t) => [t[0], t]));
  const selected = shared || template || project ? null : byId.get(rowIds[sel]);
  const old = adding ? null : selected;
  if (!adding && !old) return show("<h2>Выберите задачу в таблице</h2>");
  if (!employees.length) return show("<h2>Сначала добавьте сотрудника</h2>");
  if (action === "Удалить") {
    if (confirm("Удалить «" + old[1] + "» и все вложенные задачи?"))
      window.pywebview.api
        .remove_task(old[0])
        .then((error) => (error ? alert(error) : refreshDatabase()));
    return;
  }
  const root = (t) => {
    while (t?.[3] != null) t = byId.get(t[3]);
    return t;
  };
  const fixed = old && projectLines[old[0]];
  const common = shared || commonTasks.has(old?.[0]);
  const initial = old ? byId.get(old[3]) : selected;
  let steps = [],
    norm = template;
  const f = editor(
    common ? "Общая задача линейки" : project ? "Новый проект" : adding ? "Новая задача" : "Изменить задачу",
    (project
      ? '<label>Шаблон проекта<select name="preset"></select></label><div id="composition"></div>'
      : adding
        ? '<label>Типовая задача<input name="query" type="search" placeholder="Поиск по №, названию или категории"></label><div id="norms" class="checklist"></div>'
        : "") +
      (shared || project || (old && old[3] == null)
        ? '<label>Линейка продукции<select name="line">' +
          lineOptions(fixed || (project || shared ? selectedLine : 0)) +
          "</select></label>"
        : "") +
      '<label>Название<input name="title" required></label><div class="fields"><label>Исполнитель<select name="owner"></select></label><label>Цвет задачи<input type="color" name="color"></label>' +
      (project
        ? ""
        : '<label>Проект<input name="find" placeholder="Поиск проекта"><select name="root"></select></label><label>Родительская задача<select name="parent"></select></label>') +
      '<label>Начало<input type="date" name="start" required></label><label>Окончание<input type="date" name="finish" required></label><label>Срок<input name="count" type="number" min="1" placeholder="По датам"></label><label>Единица срока<select name="unit"><option>Рабочие дни</option><option>Рабочие недели</option></select></label><label>Часов за полную неделю<input name="hours" required></label></div><p id="estimate"></p>',
    save,
  );
  for (const [id, name] of employees) f.owner.add(new Option(name, id));
  if (fixed) f.line.disabled = true;
  if (fixed || shared) {
    for (const field of [f.find, f.parent]) field.closest("label").style.display = "none";
    if (shared) {
      f.line.options[0].remove();
      f.line.onchange = () => {
        const owner = lineSettings[f.line.value]?.[0];
        if (owner) f.owner.value = owner;
      };
      f.line.onchange();
    }
  }
  if (old || initial) f.owner.value = (old || initial)[2];
  f.title.value = old?.[1] ?? "";
  f.start.value = old?.[4] ?? isoDate(localDay());
  f.finish.value = old?.[5] ?? f.start.value;
  f.hours.value = old?.[6] ?? (project ? 0 : 20);
  f.color.value = taskColors[old?.[0]] ?? (project ? "#129b85" : "#2177df");
  function calculate() {
    const count = steps.length
      ? catalog
          .filter((t) => steps.includes(t.id))
          .reduce((s, t) => s + durationOf(t), 0)
      : Number(f.count.value) * (f.unit.selectedIndex ? 5 : 1);
    if (count && f.start.value) {
      const end = plannedEnd(Date.parse(f.start.value), count);
      f.finish.value =
        Number.isFinite(end) && end <= Date.UTC(9999, 11, 31)
          ? isoDate(end)
          : "";
    }
    const start = Date.parse(f.start.value),
      end = Date.parse(f.finish.value);
    let days = Math.floor((end - start) / day) + 1,
      work = Math.floor(days / 7) * 5;
    for (let i = 0; i < days % 7; i++)
      if (new Date(start + i * day).getUTCDay() % 6) work++;
    const hours = (work * Number(f.hours.value.replace(",", "."))) / 5;
    if (project) {
      let next = start;
      const lines = document.querySelectorAll("#composition .checklist label");
      lines.forEach((row, index) => {
        const t = catalog[index],
          meta = row.lastElementChild;
        meta.textContent = durationOf(t) + " дн. · " + num(t.total) + " ч";
        if (!row.firstChild.checked || !Number.isFinite(next)) return;
        const first = workday(next),
          last = plannedEnd(first, durationOf(t));
        if (last <= Date.UTC(9999, 11, 31))
          meta.textContent = ru(first) + " — " + ru(last);
        next = last + day;
      });
    }
    $("#estimate").textContent = steps.length
      ? "Этапы выполняются последовательно по будням."
      : days > 0 && Number.isFinite(hours)
        ? "План · " +
          work +
          " раб. дн. · " +
          num(hours) +
          " ч" +
          (norm
            ? "　Норматив · " +
              durationOf(norm) +
              " дн. · " +
              num(norm.total) +
              " ч"
            : "")
        : "Проверьте даты и часы";
  }
  f.start.oninput =
    f.count.oninput =
    f.unit.onchange =
    f.hours.oninput =
      calculate;
  f.finish.oninput = () => {
    f.count.value = "";
    calculate();
  };
  if (project) {
    f.preset.add(new Option("Без шаблона", ""));
    for (const p of projectLibrary) f.preset.add(new Option(p.name, p.id));
    f.preset.onchange = () => {
      const p = projectLibrary.find((p) => p.id === +f.preset.value);
      for (const k of ["finish", "count", "hours", "unit"]) f[k].disabled = !!p;
      if (p)
        checklist($("#composition"), p.ids, (ids) => {
          steps = ids;
          calculate();
        });
      else {
        $("#composition").replaceChildren();
        steps = [];
        calculate();
      }
    };
    if (preset) {
      f.preset.value = preset.id;
      f.preset.onchange();
    }
  } else {
    const allowed = (t) => {
      while (t) {
        if (t === old) return false;
        t = byId.get(t[3]);
      }
      return true;
    };
    function parents(id) {
      const r = +f.root.value;
      f.parent.replaceChildren();
      f.parent.add(
        new Option(r ? "Непосредственно в проекте" : "Без родителя", r || ""),
      );
      for (const t of tasks)
        if (t[3] != null && root(t)[0] === r && allowed(t))
          f.parent.add(new Option(t[1], t[0]));
      if (id) f.parent.value = id;
      suggest();
    }
    function suggest() {
      const p = +f.parent.value;
      if (!adding || !p) return;
      const last = tasks.findLast((t) => t[3] === p);
      const start = last
        ? workday(Date.parse(last[5]) + day)
        : Date.parse(byId.get(p)[4]);
      const span =
        Math.max(0, Date.parse(f.finish.value) - Date.parse(f.start.value)) ||
        0;
      f.start.value = isoDate(start);
      f.finish.value = isoDate(start + span);
      calculate();
    }
    function projects(id) {
      f.root.replaceChildren(new Option("Без проекта", ""));
      for (const t of tasks)
        if (
          t[3] == null &&
          allowed(t) &&
          t[1].toLowerCase().includes(f.find.value.toLowerCase())
        )
          f.root.add(new Option(t[1], t[0]));
      if (id) f.root.value = root(byId.get(id))[0];
      else if (f.find.value && f.root.length > 1) f.root.selectedIndex = 1;
      parents(id);
    }
    f.find.oninput = () => projects();
    f.root.onchange = () => parents();
    f.parent.onchange = suggest;
    projects(initial?.[0]);
    if (adding) {
      function select(t) {
        norm = t;
        if (t) {
          f.title.value = t.name;
          f.color.value = t.color;
          f.count.value = t.count;
          f.unit.value = t.unit;
          f.hours.value = t.hours;
        }
        calculate();
        render();
      }
      function render() {
        const list = $("#norms");
        list.replaceChildren();
        for (const t of [null, ...catalog]) {
          if (
            t &&
            ![t.id, t.name, t.category]
              .join(" ")
              .toLowerCase()
              .includes(f.query.value.trim().toLowerCase())
          )
            continue;
          const b = document.createElement("button");
          b.type = "button";
          b.textContent = t
            ? t.id + " · " + t.name + " — " + durationOf(t) + " дн."
            : "Без норматива";
          b.classList.toggle("on", norm === t);
          b.onclick = () => select(t);
          list.append(b);
        }
      }
      f.query.oninput = render;
      select(template);
    }
  }
  calculate();
  async function save() {
    const api = window.pywebview.api,
      a = f.start.value,
      b = f.finish.value,
      e = +f.owner.value;
    if (project && f.preset.value) {
      if (!steps.length) return "Выберите хотя бы один этап.";
      if (!b) return "Проверьте дату окончания.";
      const result = await api.create_project(
        f.title.value,
        e,
        a,
        steps,
        catalog,
        f.color.value,
        +f.line.value || null,
      );
      if (!result.error) {
        foldedLines.clear();
        selectedLine = 0;
        page = 3;
        closed = [];
        filter = -1;
        anchorDate = Date.parse(a);
        sel = rows.length;
      }
      return result.error;
    }
    if (f.find?.value && !f.root.value)
      return "Проект не найден. Уточните поиск или очистите его.";
    if (b < a) return "Окончание раньше начала.";
    const parent = project || fixed || shared ? null : +f.parent.value || null;
    const children = old ? tasks.filter((t) => t[3] === old[0]) : [];
    const shift = !!(
      children.length &&
      a !== old[4] &&
      confirm("Сдвинуть все вложенные задачи на столько же календарных дней?")
    );
    const delta = shift ? Date.parse(a) - Date.parse(old[4]) : 0;
    if (
      old &&
      old[3] &&
      parent !== old[3] &&
      tasks.filter((t) => t[3] === old[3]).length === 1 &&
      !confirm(
        "У прежнего родителя не останется подзадач. Его часы снова войдут в загрузку. Продолжить?",
      )
    )
      return false;
    const warnings = [];
    const lineId = +f.line?.value || projectLines[root(byId.get(parent))?.[0]];
    if (lineId && (common || commonTasks.has(root(byId.get(parent))?.[0]))) {
      const plan = linePlan(lineId);
      if ((plan.manual && a < plan.manual) || (plan.projects.length && b > plan.last)) {
        if (!confirm("Задача выходит за сроки линейки. Сохранить с отклонением?")) return false;
      }
    }
    if (common && !lineId) return "Выберите линейку.";
    if (parent && (a < byId.get(parent)[4] || b > byId.get(parent)[5]))
      warnings.push(f.title.value);
    for (const child of children)
      if (
        Date.parse(child[4]) + delta < Date.parse(a) ||
        Date.parse(child[5]) + delta > Date.parse(b)
      )
        warnings.push(child[1]);
    if (
      warnings.length &&
      !confirm(
        "Выход за сроки родителя — " +
          warnings.join(", ") +
          ". Сохранить с отклонением?",
      )
    )
      return false;
    return api.save_task(
      old?.[0] ?? null,
      f.title.value,
      e,
      parent,
      a,
      b,
      f.hours.value,
      norm?.id ?? null,
      {
        expected: tasks,
        line: +f.line?.value || null,
        common,
        shift,
        color: f.color.value,
        template: norm,
      },
    );
  }
}

let productLibrary = [],
  projectLines = {},
  selectedLine = 0;
function lineOptions(value, empty = "Без линейки") {
  return (
    '<option value="0">' +
    empty +
    "</option>" +
    productLibrary
      .map(
        ([id, name]) =>
          '<option value="' +
          id +
          '" ' +
          (id === value ? "selected" : "") +
          ">" +
          escapeText(name) +
          "</option>",
      )
      .join("")
  );
}
function manageLines() {
  const f = editor(
    "Линейки продукции",
    '<label>Линейка<select name="key">' +
      lineOptions(0, "+ Новая линейка") +
      '</select></label><label>Название<input name="title" maxlength="100" required></label><label>Ответственный<select name="leader"><option value="">Не назначен</option></select></label><label>Начало вручную (пусто — автоматически)<input type="date" name="manual"></label><button name="removeLine" type="button" hidden>Удалить линейку</button>',
    () => {
      const plan = linePlan(+f.key.value);
      if (plan.last && f.manual.value > plan.last) return "Начало позже окончания линейки.";
      if (plan.shared.some(t => t[4] < f.manual.value) &&
          !confirm("Общие задачи начнутся раньше линейки. Сохранить?")) return false;
      return window.pywebview.api.save_line(+f.key.value || null, f.title.value,
        {owner: +f.leader.value || null, start: f.manual.value || null});
    },
  );
  for (const [id,name] of employees) f.leader.add(new Option(name,id));
  f.key.onchange = () => {
    const [owner,start] = lineSettings[f.key.value] || [];
    f.leader.value = owner || "";
    f.manual.value = start || "";
    f.title.value =
      productLibrary.find(([id]) => id === +f.key.value)?.[1] || "";
    f.removeLine.hidden = !+f.key.value;
  };
  f.removeLine.onclick = async () => {
    if (!confirm("Удалить выбранную линейку?")) return;
    const error = await window.pywebview.api.save_line(+f.key.value, null);
    if (error) modal.querySelector("[role=status]").textContent = error;
    else {
      await refreshDatabase();
      modal.close();
    }
  };
}
