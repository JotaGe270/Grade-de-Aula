import { api, errText } from "../api.js";
import {
  $,
  ALGORITHMS,
  STATUS_META,
  esc,
  fmtDateTime,
  renderScheduleGrid,
  toast,
} from "../ui.js";

async function loadReadiness() {
  const [courses, slots, subs, profs, versions] = await Promise.all([
    api("courses/"),
    api("slots/"),
    api("subjects/"),
    api("professors/"),
    api("schedules/"),
  ]);

  const activeCourses = courses.filter((x) => x.is_active);
  const activeSlots = slots.filter((x) => x.is_active);
  const activeSubs = subs.filter((x) => x.is_active);
  const activeProfs = profs.filter((x) => x.is_active);

  const avail = {};
  for (const prof of activeProfs) {
    avail[prof.id] = new Set(prof.availability_slots || []);
  }

  return {
    courses: activeCourses,
    slots: activeSlots,
    subs: activeSubs,
    profs: activeProfs,
    avail,
    versions,
  };
}

function buildCourseChecks(data, courseId) {
  const isAll = courseId === "ALL";
  const courseSubs = !isAll && courseId ? data.subs.filter((s) => s.course === courseId) : data.subs;
  const noAvail = data.profs.filter((p) => !data.avail[p.id]?.size);
  const previewNames = (list) =>
    list
      .slice(0, 3)
      .map((x) => x.full_name)
      .join(", ") + (list.length > 3 ? "…" : "");

  const checks = [
    [
      data.courses.length ? "ok" : "err",
      `${data.courses.length} curso(s) sob coordenação`,
      data.courses.length ? "" : "Cadastre um curso em Meus cursos.",
    ],
    [
      data.slots.length ? "ok" : "err",
      `${data.slots.length} horário(s) ativo(s)`,
      data.slots.length ? "" : "O gestor precisa cadastrar horários.",
    ],
    [
      courseSubs.length ? "ok" : "err",
      isAll
        ? `${courseSubs.length} disciplina(s) no total`
        : `${courseSubs.length} disciplina(s) no curso`,
      courseSubs.length ? "" : "Cadastre disciplinas neste curso.",
    ],
    [
      data.profs.length ? "ok" : "err",
      `${data.profs.length} docente(s) ativo(s)`,
      data.profs.length ? "" : "O gestor precisa cadastrar professores.",
    ],
    [
      noAvail.length ? "warn" : "ok",
      noAvail.length
        ? `${noAvail.length} docente(s) sem disponibilidade`
        : "Todos os docentes marcaram disponibilidade",
      noAvail.length ? previewNames(noAvail) : "",
    ],
  ];

  return {
    checks,
    blocked: checks.some((c) => c[0] === "err"),
  };
}

export async function renderAllocationPage() {
  const data = await loadReadiness();
  let versions = data.versions || [];
  let courseId = data.courses.length > 1 ? "ALL" : data.courses[0]?.id || null;
  let versionId = null;
  let activeTab = "grid";
  let courseGridFilter = "";
  let profFilter = "";
  let algorithm = "hybrid";

  const render = () => {
    const isAll = courseId === "ALL";
    const currentCourse = isAll ? null : data.courses.find((c) => c.id === courseId);
    const currentCourseLabel = isAll
      ? "Todos os meus cursos"
      : currentCourse
      ? currentCourse.display_name || currentCourse.name
      : "";
    const courseVersions = versions.filter((x) =>
      isAll
        ? !x.course
        : courseId
        ? x.course === courseId || (!x.course && (x.scope === currentCourseLabel || x.scope === currentCourse?.name))
        : true
    );
    const current = courseVersions.find((x) => x.id === versionId) || courseVersions[0] || null;
    if (current) versionId = current.id;

    const { checks, blocked } = buildCourseChecks(data, courseId);
    const allocatedCount = current ? current.alloc.length : 0;
    const pct = current && current.total ? Math.round((100 * allocatedCount) / current.total) : 0;
    const metrics = current?.metrics || {};
    const consecViolations =
      (metrics.consecutive_min_violations ?? 0) + (metrics.consecutive_max_violations ?? 0);
    const courseOptionsInGrid = current
      ? [...new Set(current.alloc.map((a) => a.course))].sort()
      : [];
    const profOptions = current
      ? [...new Set(current.alloc.map((a) => `p:${a.professor}`))].sort().map((x) => [x, `Docente: ${x.slice(2)}`])
      : [];
    const visibleAlloc = current
      ? current.alloc.filter(
          (a) =>
            (!courseGridFilter || a.course === courseGridFilter) &&
            (!profFilter || a.professor === profFilter.slice(2))
        )
      : [];

    $("#main").innerHTML = `
      <div class="page-head">
        <h2>Alocação de aulas</h2>
        <p class="page-subtitle">
          Motor híbrido (Simulated Annealing + Busca Tabu) respeitando disponibilidade docente, slots da turma, aulas unidas (mín/máx), carga máxima e grades já publicadas.
        </p>
      </div>

      <div class="bar toolbar">
        <select id="crs" class="select-auto select-strong" aria-label="Escolher escopo para gerar a grade">
          ${data.courses.length > 1
            ? `<option value="ALL" ${isAll ? "selected" : ""}>Todos os meus cursos (otimização conjunta)</option>`
            : ""}
          ${data.courses.length
            ? data.courses
                .map(
                  (c) =>
                    `<option value="${c.id}" ${c.id === courseId ? "selected" : ""}>Curso: ${esc(c.display_name || c.name)} (${esc(c.code)})</option>`
                )
                .join("")
            : '<option value="">Nenhum curso cadastrado</option>'}
        </select>
        <select id="algo" class="select-auto" aria-label="Metodologia de otimização">
          ${Object.entries(ALGORITHMS)
            .map(
              ([k, label]) =>
                `<option value="${k}" ${k === algorithm ? "selected" : ""}>Metodologia: ${esc(label)}</option>`
            )
            .join("")}
        </select>
        <button class="pri" id="gen" ${blocked ? "disabled" : ""}>${isAll ? "Gerar grade conjunta" : "Gerar grade do curso"}</button>
      </div>

      <section class="readiness-bar" aria-label="Pré-requisitos da grade">
        <ul class="chk chk-inline">
          ${checks
            .map(
              ([kind, label, hint]) =>
                `<li class="${kind}">${esc(label)}${hint ? ` <span class="mut">— ${esc(hint)}</span>` : ""}</li>`
            )
            .join("")}
        </ul>
        ${blocked ? '<p class="err">Complete os itens com <i class="fa-solid fa-xmark" aria-hidden="true"></i> para gerar a grade.</p>' : ""}
      </section>

      ${current
        ? `<section class="proposal-section">
            <div class="bar proposal-head">
              <h3 class="section-title">${esc(current.course_name || current.scope)} — Proposta de ${fmtDateTime(current.createdAt)}</h3>
              <span class="tag">${esc(ALGORITHMS[current.algorithm] || ALGORITHMS.hybrid)}</span>
              <span class="tag ${STATUS_META[current.status][1]}">${STATUS_META[current.status][0]}</span>
              ${current.status === "draft"
                ? '<button class="pri" id="pub">Publicar grade</button><button class="dang" id="disc">Descartar</button>'
                : ""}
            </div>

            <div class="stat-strip stat-strip-compact">
              <div class="stat-item"><span class="stat-value num">${pct}%</span><span class="stat-label">aulas alocadas</span></div>
              <div class="stat-item"><span class="stat-value num">${allocatedCount}/${current.total}</span><span class="stat-label">aulas</span></div>
              <div class="stat-item"><span class="stat-value num">${current.pending.length}</span><span class="stat-label">pendências</span></div>
              <div class="stat-item"><span class="stat-value num">${metrics.hard_conflicts ?? 0}</span><span class="stat-label">conflitos</span></div>
            </div>

            ${metrics.algorithm
              ? `<p class="mut meta-note num">
                  ${esc(metrics.algorithm_label || ALGORITHMS[current.algorithm])} · ${metrics.elapsed_ms ?? 0} ms · Melhorias SA: ${metrics.sa_improvements ?? 0} · Refinamentos Tabu: ${metrics.ts_improvements ?? 0} · Custo suave: ${metrics.soft_cost ?? 0} · Violações unidas (mín/máx): ${consecViolations}
                </p>`
              : ""}

            <div class="tabs" role="tablist">
              ${[
                ["grid", "Grade semanal"],
                ["pend", `Pendências (${current.pending.length})`],
                ["hist", `Histórico (${courseVersions.length})`],
              ]
                .map(
                  ([k, label]) =>
                    `<button role="tab" data-t="${k}" aria-selected="${activeTab === k}">${label}</button>`
                )
                .join("")}
            </div>

            ${activeTab === "grid"
              ? `<div class="bar">
                  ${courseOptionsInGrid.length > 1
                    ? `<select id="cflt-grid" class="select-auto" aria-label="Filtrar grade por turma">
                        <option value="">Horário geral (todas as turmas)</option>
                        ${courseOptionsInGrid
                          .map((name) => `<option value="${esc(name)}" ${name === courseGridFilter ? "selected" : ""}>Turma: ${esc(name)}</option>`)
                          .join("")}
                      </select>`
                    : ""}
                  <select id="flt" class="select-auto" aria-label="Filtrar grade por docente">
                    <option value="">Todos os docentes</option>
                    ${profOptions
                      .map(([k, label]) => `<option value="${esc(k)}" ${k === profFilter ? "selected" : ""}>${esc(label)}</option>`)
                      .join("")}
                  </select>
                </div>
                ${visibleAlloc.length
                  ? renderScheduleGrid(visibleAlloc, current.slots, { showCourse: courseOptionsInGrid.length > 1 && !courseGridFilter })
                  : '<div class="empty">Nenhuma aula alocada para o filtro selecionado.</div>'}`
              : activeTab === "pend"
              ? current.pending.length
                ? `<div class="tw">
                    <table>
                      <thead>
                        <tr>
                          <th>Disciplina</th>
                          <th>Docente responsável</th>
                          <th>Faltando</th>
                          <th>Motivo do bloqueio</th>
                          <th>Possível solução</th>
                        </tr>
                      </thead>
                      <tbody>
                        ${current.pending
                          .map(
                            (p) => `
                          <tr>
                            <td><b>${esc(p.subject)}</b><br><small class="mut">${esc(p.course)}</small></td>
                            <td><b>${esc(p.professor || "—")}</b></td>
                            <td class="num">${p.missing}</td>
                            <td class="wrap-cell">${esc(p.reason)}</td>
                            <td class="wrap-cell suggestion-cell">${esc(p.suggestion || "—")}</td>
                          </tr>`
                          )
                          .join("")}
                      </tbody>
                    </table>
                  </div>`
                : '<div class="empty">Nenhuma pendência. Todas as aulas foram alocadas.</div>'
              : `<div class="tw">
                  <table>
                    <thead>
                      <tr><th>Gerada em</th><th>Escopo</th><th>Metodologia</th><th>Alocação</th><th>Status</th><th></th></tr>
                    </thead>
                    <tbody>
                      ${courseVersions
                        .map(
                          (x) => `
                        <tr>
                          <td class="num">${fmtDateTime(x.createdAt)}</td>
                          <td>${esc(x.course_name || x.scope)}</td>
                          <td>${esc(ALGORITHMS[x.algorithm] || "Híbrido")}</td>
                          <td class="num">${x.alloc.length}/${x.total}</td>
                          <td><span class="tag ${STATUS_META[x.status][1]}">${STATUS_META[x.status][0]}</span></td>
                          <td class="act"><button data-v="${x.id}">Ver</button></td>
                        </tr>`
                        )
                        .join("")}
                    </tbody>
                  </table>
                </div>`}
          </section>`
        : `<div class="empty">Nenhuma proposta gerada para ${currentCourseLabel ? `<b>${esc(currentCourseLabel)}</b>` : "este escopo"} ainda. Clique em “${isAll ? "Gerar grade conjunta" : "Gerar grade do curso"}”.</div>`}
    `;

    if ($("#crs")) {
      $("#crs").onchange = (e) => {
        courseId = e.target.value === "ALL" ? "ALL" : Number(e.target.value);
        versionId = null;
        courseGridFilter = "";
        profFilter = "";
        render();
      };
    }
    if ($("#algo")) {
      $("#algo").onchange = (e) => {
        algorithm = e.target.value;
      };
    }

    $("#gen").onclick = async () => {
      $("#gen").disabled = true;
      $("#gen").textContent = "Otimizando grade…";
      try {
        const created = await api("schedules/generate/", "POST", {
          course_id: isAll ? null : courseId,
          algorithm,
        });
        versions = await api("schedules/");
        versionId = created.id;
        activeTab = "grid";
        courseGridFilter = "";
        profFilter = "";
        toast(`Proposta gerada para ${currentCourseLabel || "o escopo"}: ${created.alloc.length} de ${created.total} aulas.`);
        render();
      } catch (er) {
        toast(errText(er), true);
        $("#gen").disabled = false;
        $("#gen").textContent = isAll ? "Gerar grade conjunta" : "Gerar grade do curso";
      }
    };

    if (current && current.status === "draft") {
      $("#pub").onclick = async () => {
        if (
          !confirm(
            `Publicar esta grade de ${current.course_name || current.scope}? Ela passa a valer para os docentes e arquiva propostas publicadas anteriores do mesmo escopo.`
          )
        ) {
          return;
        }
        try {
          await api(`schedules/${current.id}/publish/`, "POST");
          versions = await api("schedules/");
          toast("Grade publicada.");
          render();
        } catch (er) {
          toast(errText(er), true);
        }
      };

      $("#disc").onclick = async () => {
        if (!confirm("Descartar este rascunho?")) return;
        try {
          await api(`schedules/${current.id}/`, "DELETE");
          versions = await api("schedules/");
          versionId = null;
          toast("Rascunho descartado.");
          render();
        } catch (er) {
          toast(errText(er), true);
        }
      };
    }

    document.querySelectorAll(".tabs button").forEach((btn) => {
      btn.onclick = () => {
        activeTab = btn.dataset.t;
        render();
      };
    });

    if ($("#cflt-grid")) {
      $("#cflt-grid").onchange = (e) => {
        courseGridFilter = e.target.value;
        render();
      };
    }
    if ($("#flt")) {
      $("#flt").onchange = (e) => {
        profFilter = e.target.value;
        render();
      };
    }

    document.querySelectorAll("[data-v]").forEach((btn) => {
      btn.onclick = () => {
        versionId = Number(btn.dataset.v);
        activeTab = "grid";
        courseGridFilter = "";
        profFilter = "";
        render();
      };
    });
  };

  render();
}
