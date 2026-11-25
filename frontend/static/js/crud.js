import { api, errText, state } from "./api.js";
import { $, actLabel, esc, fmtTime, renderAvailabilityGrid, renderPasswordInput, toast } from "./ui.js";

const PAGE_SIZE = 10;

export async function openAvailabilityDialog(professor) {
  const [slots, availability] = await Promise.all([
    api("slots/"),
    api(`professors/${professor.id}/availability/`),
  ]);
  const dlg = $("#dlg");
  const activeSlots = slots.filter((s) => s.is_active);
  dlg.innerHTML = `
    <h3>Disponibilidade — ${esc(professor.full_name)}</h3>
    ${activeSlots.length ? renderAvailabilityGrid(activeSlots, new Set(availability.slots), false) : '<div class="empty">Sem horários configurados.</div>'}
    <div class="row"><button id="cx">Fechar</button></div>
  `;
  dlg.style.width = "min(820px, 96vw)";
  dlg.showModal();
  $("#cx").onclick = () => dlg.close();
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
    return `<input id="${id}" type="${f.t || "text"}" value="${inputVal}" ${req} ${f.t === "number" ? 'min="1"' : ""}>`;
  };

  const dlg = $("#dlg");
  dlg.innerHTML = `
    <form method="dialog" id="fm">
      <h3>${record ? "Editar" : "Novo"} — ${resource.title}</h3>
      ${fields.map((f) => `<label for="f_${f.k}">${f.l}</label>${renderInput(f)}`).join("")}
      <div class="err" id="ferr" role="alert"></div>
      <div class="row">
        <button type="button" id="cx">Cancelar</button>
        <button class="pri" id="sv">Salvar</button>
      </div>
    </form>
  `;
  dlg.showModal();
  $("#cx").onclick = () => dlg.close();

  $("#fm").onsubmit = async (e) => {
    e.preventDefault();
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

  const courses =
    key === "subjects" ? (await api("courses/")).filter((c) => c.is_active !== false) : [];

  $("#main").innerHTML = `
    <div class="bar">
      <h2>${resource.title}</h2>
      ${key === "subjects"
        ? `<select id="cflt" class="select-auto" aria-label="Filtrar por curso">
            <option value="">Todos os cursos</option>
            ${courses.map((c) => `<option value="${c.id}">Curso: ${esc(c.name)} (${esc(c.code)})</option>`).join("")}
          </select>`
        : ""}
      ${resource.nosearch ? "" : '<input id="q" type="search" placeholder="Pesquisar…" aria-label="Pesquisar">'}
      ${canWrite ? '<button class="pri" id="new">+ Novo</button>' : ""}
    </div>
    <div class="tw" id="tbl"></div>
    <div class="bar pager" id="pager"></div>
  `;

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
  };

  const safeLoad = () => load().catch((e) => toast(errText(e), true));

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
            .map(([field, , fn]) => `<td>${esc(fn ? fn(row[field]) : row[field])}</td>`)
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
