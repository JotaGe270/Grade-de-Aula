import { api, errText, state } from "./api.js";
import {
  $,
  actLabel,
  bindAvailabilityGrid,
  esc,
  fmtDuration,
  fmtTime,
  renderAvailabilityGrid,
  renderPasswordInput,
  timeToMins,
  toast,
} from "./ui.js";

const PAGE_SIZE = 10;

export async function openAvailabilityDialog(professor, onSaved) {
  const [slots, availability] = await Promise.all([
    api("slots/"),
    api(`professors/${professor.id}/availability/`),
  ]);
  const dlg = $("#dlg");
  const activeSlots = slots.filter((s) => s.is_active);
  const selected = new Set(availability.slots);
  const canEdit = ["manager", "coordinator"].includes(state.user.role);

  const calcHours = () =>
    fmtDuration(
      activeSlots
        .filter((s) => selected.has(s.id))
        .reduce((acc, s) => acc + (timeToMins(s.end) - timeToMins(s.start)), 0)
    );

  dlg.innerHTML = `
    <h3>Disponibilidade — ${esc(professor.full_name)}</h3>
    ${canEdit ? '<p class="mut">Clique ou arraste nos horários para ajustar a disponibilidade deste docente.</p>' : ""}
    <div class="leg">
      <span class="swatch on">Disponível</span>
      <span class="swatch">Indisponível</span>
      <strong id="dlg-hrs" class="num"></strong>
    </div>
    ${activeSlots.length ? `<div id="dlg-g">${renderAvailabilityGrid(activeSlots, selected, canEdit)}</div>` : '<div class="empty">Sem horários configurados.</div>'}
    <div class="err" id="ferr" role="alert"></div>
    <div class="row">
      <button type="button" id="cx">${canEdit ? "Cancelar" : "Fechar"}</button>
      ${canEdit && activeSlots.length ? '<button type="button" class="pri" id="sv">Salvar disponibilidade</button>' : ""}
    </div>
  `;
  dlg.style.width = "min(820px, 96vw)";
  dlg.showModal();
  const updateHours = () => {
    $("#dlg-hrs").textContent = `${calcHours()} marcadas (${selected.size} horários)`;
  };
  updateHours();
  if (canEdit && activeSlots.length) {
    bindAvailabilityGrid($("#dlg-g"), selected, updateHours);
  }
  $("#cx").onclick = () => dlg.close();
  if ($("#sv")) {
    $("#sv").onclick = async () => {
      $("#sv").disabled = true;
      $("#ferr").textContent = "";
      try {
        await api(`professors/${professor.id}/availability/`, "PUT", { slots: [...selected] });
        dlg.close();
        toast("Disponibilidade atualizada.");
        if (onSaved) onSaved();
      } catch (er) {
        $("#ferr").textContent = errText(er);
        $("#sv").disabled = false;
      }
    };
  }
}

export async function openCourseSlotsDialog(course, onSaved) {
  const [slots, currentSlots] = await Promise.all([
    api("slots/"),
    api(`courses/${course.id}/slots/`),
  ]);
  const dlg = $("#dlg");
  const activeSlots = slots.filter((s) => s.is_active);
  const selected = new Set(currentSlots.slots);

  const renderGridHtml = () =>
    activeSlots.length
      ? renderAvailabilityGrid(activeSlots, selected, true)
      : '<div class="empty">Sem horários ativos cadastrados.</div>';

  dlg.innerHTML = `
    <h3>Horários permitidos da turma — ${esc(course.display_name || course.name)}</h3>
    <p class="mut">
      Selecione os slots em que esta turma pode ter aula. Se nenhum horário ficar marcado, a turma aceita todos os horários ativos.
    </p>
    <div class="bar" style="margin-bottom:8px">
      <button type="button" id="mk-week">Marcar Seg–Sex</button>
      <button type="button" id="mk-all">Marcar todos</button>
      <button type="button" id="mk-clear">Limpar (usar todos)</button>
      <strong id="dlg-cnt" class="num mut" style="margin-left:auto"></strong>
    </div>
    <div id="dlg-g">${renderGridHtml()}</div>
    <div class="err" id="ferr" role="alert"></div>
    <div class="row">
      <button type="button" id="cx">Cancelar</button>
      ${activeSlots.length ? '<button type="button" class="pri" id="sv">Salvar horários da turma</button>' : ""}
    </div>
  `;
  dlg.style.width = "min(820px, 96vw)";
  dlg.showModal();

  const updateCount = () => {
    $("#dlg-cnt").textContent = selected.size
      ? `${selected.size} horário(s) permitido(s)`
      : "Usando todos os horários ativos";
  };
  const rebind = () => {
    $("#dlg-g").innerHTML = renderGridHtml();
    if (activeSlots.length) {
      bindAvailabilityGrid($("#dlg-g"), selected, updateCount);
    }
    updateCount();
  };
  rebind();

  $("#mk-week").onclick = () => {
    selected.clear();
    activeSlots.filter((s) => s.weekday >= 0 && s.weekday <= 4).forEach((s) => selected.add(s.id));
    rebind();
  };
  $("#mk-all").onclick = () => {
    activeSlots.forEach((s) => selected.add(s.id));
    rebind();
  };
  $("#mk-clear").onclick = () => {
    selected.clear();
    rebind();
  };
  $("#cx").onclick = () => dlg.close();
  if ($("#sv")) {
    $("#sv").onclick = async () => {
      $("#sv").disabled = true;
      $("#ferr").textContent = "";
      try {
        await api(`courses/${course.id}/slots/`, "PUT", { slots: [...selected] });
        dlg.close();
        toast("Horários da turma salvos.");
        if (onSaved) onSaved();
      } catch (er) {
        $("#ferr").textContent = errText(er);
        $("#sv").disabled = false;
      }
    };
  }
}

export async function openAssignSubjectsDialog(professor, onSaved) {
  const [slots, availability, subjects] = await Promise.all([
    api("slots/"),
    api(`professors/${professor.id}/availability/`),
    api("subjects/"),
  ]);
  const dlg = $("#dlg");
  const activeSubjects = subjects.filter((s) => s.is_active);
  const activeSlots = slots.filter((s) => s.is_active);

  dlg.innerHTML = `
    <form method="dialog" id="fm">
      <h3>Atribuir disciplinas — ${esc(professor.full_name)}</h3>
      <p class="mut">Disponibilidade informada pelo docente:</p>
      ${activeSlots.length && availability.slots.length
        ? renderAvailabilityGrid(activeSlots, new Set(availability.slots), false)
        : '<div class="empty">O docente ainda não marcou horários.</div>'}
      <label class="field-heading">Disciplinas dos seus cursos</label>
      ${activeSubjects.length
        ? activeSubjects
            .map(
              (s) => `
          <label class="check-item">
            <input type="checkbox" value="${s.id}" ${professor.subjects.includes(s.id) ? "checked" : ""}>
            <span>${esc(s.name)} <span class="mut">(${esc(s.code)} · ${esc(s.course_name)} · ${s.weekly_lessons} aulas/sem)</span></span>
          </label>`
            )
            .join("")
        : '<div class="empty">Você ainda não tem disciplinas cadastradas.</div>'}
      <div class="err" id="ferr" role="alert"></div>
      <div class="row">
        <button type="button" id="cx">Cancelar</button>
        <button class="pri" id="sv">Salvar atribuição</button>
      </div>
    </form>
  `;
  dlg.style.width = "min(820px, 96vw)";
  dlg.showModal();
  $("#cx").onclick = () => dlg.close();

  $("#fm").onsubmit = async (e) => {
    e.preventDefault();
    const ids = [...dlg.querySelectorAll("input[type=checkbox]:checked")].map((x) => Number(x.value));
    try {
      await api(`professors/${professor.id}/subjects/`, "PUT", { subjects: ids });
      dlg.close();
      toast("Disciplinas atribuídas.");
      if (onSaved) onSaved();
    } catch (er) {
      $("#ferr").textContent = errText(er);
    }
  };
}

export async function openResourceForm(resource, record, onSaved) {
  const fields = resource.fields
    .filter((f) => !f.only || f.only.includes(state.user.role))
    .map((f) => ({ ...f }));

  if (resource.path === "users" && !record) {
    const roleField = fields.find((f) => f.k === "role");
    if (roleField) {
      roleField.o = [
        ["coordinator", "Coordenador"],
        ["professor", "Professor"],
      ];
    }
  }

  const sources = {};
  for (const field of fields) {
    if (field.src && !sources[field.src]) {
      sources[field.src] = (await api(`${field.src}/`)).filter((x) => x.is_active !== false);
    }
  }

  const getValue = (f) => (record ? record[f.k] : f.def);
  const renderInput = (f) => {
    const id = `f_${f.k}`;
    const value = getValue(f);
    const req = f.req && !(f.pw && record) ? "required" : "";
    if (f.t === "textarea") {
      return `<textarea id="${id}" rows="3">${esc(value)}</textarea>`;
    }
    if (f.t === "select" || f.t === "multi") {
      const options =
        f.o ||
        (sources[f.src] || [])
          .filter(f.filter || (() => true))
          .map((x) => [x.id, f.lab(x)]);
      const selected = [].concat(value ?? []).map(String);
      const placeholder = f.nullable || (f.t === "select" && !f.o) ? '<option value="">— selecione —</option>' : "";
      return `
        <select id="${id}" ${f.t === "multi" ? 'multiple size="5"' : ""} ${req}>
          ${placeholder}
          ${options.map(([k, label]) => `<option value="${esc(k)}" ${selected.includes(String(k)) ? "selected" : ""}>${esc(label)}</option>`).join("")}
        </select>
        ${f.t === "multi" ? '<small class="mut">Ctrl/Cmd para marcar vários.</small>' : ""}
      `;
    }
    if (f.pw) {
      return renderPasswordInput(id, { required: Boolean(req), autocomplete: "new-password" });
    }
    const inputVal = esc(f.t === "time" && value ? fmtTime(value) : value);
    const placeholder = f.ph ? `placeholder="${esc(f.ph)}"` : "";
    return `<input id="${id}" type="${f.t || "text"}" value="${inputVal}" ${placeholder} ${req} ${f.t === "number" ? 'min="1" step="1"' : ""}>`;
  };

  const dlg = $("#dlg");
  dlg.innerHTML = `
    <form method="dialog" id="fm">
      <h3>${record ? "Editar" : "Novo"} — ${resource.title}</h3>
      ${fields.map((f) => `<label for="f_${f.k}">${f.l}</label>${renderInput(f)}`).join("")}
      ${resource.path === "subjects" ? '<p class="mut num" id="subj-limit-info" style="margin:8px 0 0"></p>' : ""}
      <div class="err" id="ferr" role="alert"></div>
      <div class="row">
        <button type="button" id="cx">Cancelar</button>
        <button class="pri" id="sv">Salvar</button>
      </div>
    </form>
  `;
  dlg.showModal();
  $("#cx").onclick = () => dlg.close();

  const checkSubjectCourseLimit = () => {
    if (resource.path !== "subjects") return true;
    const courseEl = $("#f_course");
    const lessonsEl = $("#f_weekly_lessons");
    const minsEl = $("#f_lesson_minutes");
    const infoEl = $("#subj-limit-info");
    const errEl = $("#ferr");
    const svEl = $("#sv");
    const cid = Number(courseEl?.value);
    const course = (sources.courses || []).find((c) => c.id === cid);
    if (!course) {
      if (infoEl) infoEl.textContent = "";
      if (svEl) svEl.disabled = false;
      return true;
    }

    const limitMins = (course.max_weekly_hours || 0) * 60;
    const ownMins =
      record && record.is_active !== false && record.course === course.id
        ? (record.weekly_lessons || 0) * (record.lesson_minutes || 0)
        : 0;
    const usedExcludingSelf = Math.max(0, (course.used_weekly_minutes || 0) - ownMins);
    const remainingMins = Math.max(0, limitMins - usedExcludingSelf);
    const lessons = Math.max(0, Number(lessonsEl?.value) || 0);
    const lessonMins = Math.max(0, Number(minsEl?.value) || 0);
    const subjMins = lessons * lessonMins;
    const willBeActive = record ? record.is_active !== false : true;
    const exceeds = willBeActive && subjMins > remainingMins;

    if (infoEl) {
      infoEl.textContent = `Carga do curso: ${fmtDuration(usedExcludingSelf)} de ${course.max_weekly_hours} h usadas · Disponível: ${fmtDuration(remainingMins)} · Esta disciplina: ${fmtDuration(subjMins)}`;
    }
    if (exceeds) {
      errEl.textContent =
        remainingMins === 0
          ? `Limite semanal do curso ${course.display_name || course.name} atingido (${fmtDuration(usedExcludingSelf)} de ${course.max_weekly_hours} h). Não é possível adicionar mais disciplinas.`
          : `Limite semanal do curso ${course.display_name || course.name} excedido: esta disciplina soma ${fmtDuration(subjMins)}, mas restam apenas ${fmtDuration(remainingMins)} disponíveis.`;
      if (svEl) svEl.disabled = true;
      return false;
    }
    errEl.textContent = "";
    if (svEl) svEl.disabled = false;
    return true;
  };

  if (resource.path === "subjects") {
    $("#f_course")?.addEventListener("change", checkSubjectCourseLimit);
    $("#f_weekly_lessons")?.addEventListener("input", checkSubjectCourseLimit);
    $("#f_lesson_minutes")?.addEventListener("input", checkSubjectCourseLimit);
    checkSubjectCourseLimit();
  }

  $("#fm").onsubmit = async (e) => {
    e.preventDefault();
    if (!checkSubjectCourseLimit()) return;
    const body = {};
    for (const f of fields) {
      const el = $(`#f_${f.k}`);
      let value;
      if (f.t === "multi") {
        value = [...el.selectedOptions].map((opt) => Number(opt.value));
      } else {
        value = el.value;
        if (f.pw && !value && record) continue;
        if (f.t === "number" || (f.t === "select" && (f.src || typeof f.o?.[0]?.[0] === "number"))) {
          value = value === "" ? null : Number(value);
        } else if (value === "" && f.nullable) {
          value = null;
        }
      }
      body[f.k] = value;
    }

    $("#sv").disabled = true;
    try {
      if (!record && resource.path === "users" && body.role === "professor") {
        await api("professors/", "POST", {
          full_name: body.first_name,
          email: body.email,
          password: body.password,
          max_weekly_hours: 20,
        });
      } else {
        const endpoint = record ? `${resource.path}/${record.id}/` : `${resource.path}/`;
        await api(endpoint, record ? "PATCH" : "POST", body);
      }
      dlg.close();
      toast("Salvo.");
      onSaved();
    } catch (er) {
      $("#ferr").textContent = errText(er);
      $("#sv").disabled = false;
    }
  };
}

export async function renderListPage(key, resources) {
  const resource = resources[key];
  const canWrite = resource.writeRoles.includes(state.user.role);
  let page = 1;
  let rows = [];
  let total = 0;
  let searchTimer;

  let courses =
    key === "subjects" ? (await api("courses/")).filter((c) => c.is_active !== false) : [];

  const renderCourseFilterOptions = (selectedId = "") => `
    <option value="">Todos os cursos</option>
    ${courses
      .map(
        (c) =>
          `<option value="${c.id}" ${String(c.id) === String(selectedId) ? "selected" : ""}>Curso: ${esc(c.display_name || c.name)} (${esc(c.code)} · ${fmtDuration(c.used_weekly_minutes || 0)}/${c.max_weekly_hours}h)</option>`
      )
      .join("")}
  `;

  $("#main").innerHTML = `
    <div class="bar">
      <h2>${resource.title}</h2>
      ${key === "subjects"
        ? `<select id="cflt" class="select-auto" aria-label="Filtrar por curso">
            ${renderCourseFilterOptions()}
          </select>`
        : ""}
      ${resource.nosearch ? "" : '<input id="q" type="search" placeholder="Pesquisar…" aria-label="Pesquisar">'}
      ${canWrite ? '<button class="pri" id="new">+ Novo</button>' : ""}
    </div>
    ${key === "subjects" ? '<div id="c-limit-bar" class="mut num" style="margin-bottom:10px"></div>' : ""}
    <div class="tw" id="tbl"></div>
    <div class="bar pager" id="pager"></div>
  `;

  const updateCourseLimitBar = () => {
    if (key !== "subjects") return;
    const bar = $("#c-limit-bar");
    if (!bar) return;
    const cid = getCourseFilter();
    const course = courses.find((c) => String(c.id) === String(cid));
    if (!course) {
      bar.innerHTML = "";
      return;
    }
    const used = course.used_weekly_minutes || 0;
    const rem = course.remaining_weekly_minutes ?? Math.max(0, (course.max_weekly_hours || 0) * 60 - used);
    const full = rem <= 0;
    bar.innerHTML = `Carga semanal de <strong>${esc(course.display_name || course.name)}</strong>: ${fmtDuration(used)} / ${course.max_weekly_hours} h · ${
      full
        ? '<span class="tag off">Limite atingido</span>'
        : `<span>Restam ${fmtDuration(rem)}</span>`
    }`;
  };

  const refreshCoursesFilter = async () => {
    if (key !== "subjects") return;
    const selectedId = getCourseFilter();
    courses = (await api("courses/")).filter((c) => c.is_active !== false);
    const sel = $("#cflt");
    if (sel) sel.innerHTML = renderCourseFilterOptions(selectedId);
    updateCourseLimitBar();
  };

  const getQuery = () => (resource.nosearch ? "" : $("#q").value.trim());
  const getCourseFilter = () => (key === "subjects" ? $("#cflt").value : "");

  const load = async () => {
    const asProfessors = key === "users" && state.user.role !== "manager";
    const endpoint = asProfessors ? "professors" : resource.path;
    const params = new URLSearchParams({ page: String(page) });
    if (getQuery()) params.set("search", getQuery());
    if (getCourseFilter()) params.set("course", getCourseFilter());
    if (resource.mine) params.set("mine", "1");

    const data = await api(`${endpoint}/?${params.toString()}`);
    rows = asProfessors
      ? data.results.map((p) => ({
          ...p,
          first_name: p.full_name,
          role: p.user_role || "professor",
          professor_id: p.id,
        }))
      : data.results;
    total = data.count;
    const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
    if (page > totalPages) {
      page = totalPages;
      return load();
    }
    draw(totalPages);
    updateCourseLimitBar();
  };

  const safeLoad = () =>
    Promise.all([load(), refreshCoursesFilter()]).catch((e) => toast(errText(e), true));

  const draw = (totalPages) => {
    if (!rows.length) {
      const emptyMsg =
        getQuery() || getCourseFilter()
          ? "Nada encontrado para o filtro selecionado."
          : `Nada cadastrado ainda.${canWrite ? " Use “+ Novo” para começar." : ""}`;
      $("#tbl").innerHTML = `<div class="empty">${emptyMsg}</div>`;
    } else {
      const headers = resource.cols.map((col) => `<th>${col[1]}</th>`).join("");
      const body = rows
        .map((row) => {
          const cells = resource.cols
            .map(([field, , fn]) => `<td>${esc(fn ? fn(row[field], row) : row[field])}</td>`)
            .join("");
          const extras = (resource.extra || [])
            .map(([label, , allowedRoles, condition], index) => {
              const roleOk = !allowedRoles || allowedRoles.includes(state.user.role);
              const condOk = !condition || condition(row);
              return roleOk && condOk
                ? `<button data-x="${index}" data-id="${row.id}">${label}</button>`
                : "";
            })
            .join("");
          const writeButtons = canWrite
            ? `<button data-e="${row.id}">Editar</button>
               <button data-d="${row.id}">${row.is_active === false ? "Reativar" : "Desativar"}</button>
               <button class="dang" data-del="${row.id}">Excluir</button>`
            : "";
          return `
            <tr>
              ${cells}
              <td><span class="tag ${row.is_active === false ? "off" : "ok"}">${actLabel(row.is_active !== false)}</span></td>
              <td class="act">${extras}${writeButtons}</td>
            </tr>
          `;
        })
        .join("");
      $("#tbl").innerHTML = `<table><thead><tr>${headers}<th>Status</th><th></th></tr></thead><tbody>${body}</tbody></table>`;
    }

    $("#pager").innerHTML =
      total > PAGE_SIZE
        ? `<button data-p="-1" ${page <= 1 ? "disabled" : ""}>Anterior</button>
           <span class="mut num">Página ${page} de ${totalPages} · ${total} registros</span>
           <button data-p="1" ${page >= totalPages ? "disabled" : ""}>Próxima</button>`
        : total
        ? `<span class="mut num">${total} registro${total > 1 ? "s" : ""}</span>`
        : "";
  };

  $("#pager").onclick = (e) => {
    const btn = e.target.closest("button");
    if (btn) {
      page += Number(btn.dataset.p);
      safeLoad();
    }
  };

  if (!resource.nosearch) {
    $("#q").oninput = () => {
      clearTimeout(searchTimer);
      searchTimer = setTimeout(() => {
        page = 1;
        safeLoad();
      }, 250);
    };
  }
  if ($("#cflt")) {
    $("#cflt").onchange = () => {
      page = 1;
      safeLoad();
    };
  }
  if (canWrite) {
    $("#new").onclick = () => {
      const activeCourse = getCourseFilter();
      const formResource = activeCourse
        ? {
            ...resource,
            fields: resource.fields.map((f) =>
              f.k === "course" ? { ...f, def: Number(activeCourse) } : f
            ),
          }
        : resource;
      openResourceForm(formResource, null, safeLoad);
    };
  }

  $("#tbl").onclick = async (e) => {
    const btn = e.target.closest("button");
    if (!btn) return;

    const urlOf = (row) =>
      row.role === "professor" && resource.path === "users"
        ? `professors/${row.professor_id}/`
        : `${resource.path}/${row.id}/`;

    if (btn.dataset.e) {
      const row = rows.find((r) => String(r.id) === btn.dataset.e);
      if (row.role === "professor" && resource.path === "users") {
        const prof = await api(`professors/${row.professor_id}/`);
        openResourceForm({ ...resources.professors, title: "Usuários" }, prof, safeLoad);
      } else {
        openResourceForm(resource, row, safeLoad);
      }
      return;
    }

    if (btn.dataset.x) {
      const row = rows.find((r) => String(r.id) === btn.dataset.id);
      resource.extra[Number(btn.dataset.x)][1](row, safeLoad);
      return;
    }

    if (btn.dataset.d) {
      const row = rows.find((r) => String(r.id) === btn.dataset.d);
      const isActive = row.is_active !== false;
      const msg = isActive
        ? "Desativar este registro? Ele deixa de receber novas alocações, mas continua cadastrado."
        : "Reativar este registro?";
      if (!confirm(msg)) return;
      try {
        await api(urlOf(row), "PATCH", { is_active: !isActive });
        toast(isActive ? "Desativado." : "Reativado.");
        safeLoad();
      } catch (er) {
        toast(errText(er), true);
      }
      return;
    }

    if (btn.dataset.del) {
      const row = rows.find((r) => String(r.id) === btn.dataset.del);
      if (!confirm("Excluir definitivamente? Esta ação não pode ser desfeita.")) return;
      try {
        await api(urlOf(row), "DELETE");
        toast("Excluído.");
        safeLoad();
      } catch (er) {
        toast(errText(er), true);
      }
    }
  };

  await load();
}
