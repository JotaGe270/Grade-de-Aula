import { api } from "../api.js";
import {
  $,
  ALGORITHMS,
  STATUS_META,
  bindCoursePrintButtons,
  bindPrintControl,
  esc,
  fmtDateTime,
  fmtDuration,
  printCourseBlock,
  printDocument,
  renderConstraintLegend,
  renderCourseScheduleGroups,
  renderPrintControl,
  renderScheduleGrid,
  timeToMins,
  usedSlotsForAllocations,
} from "../ui.js";

function collectSourceData(sourceKey, versions, activeSlots) {
  if (sourceKey === "published") {
    const published = versions.filter((v) => v.status === "published");
    const alloc = published.flatMap((v) => v.alloc || []);
    const slotMap = new Map();
    for (const sl of activeSlots) slotMap.set(sl.id, sl);
    for (const v of published) {
      for (const sl of v.slots || []) {
        if (!slotMap.has(sl.id)) slotMap.set(sl.id, sl);
      }
    }
    return {
      label: `Grades publicadas (${published.length})`,
      alloc,
      slots: [...slotMap.values()],
      emptyReason: "Nenhuma grade publicada ainda. Gere e publique uma grade na aba Alocação ou selecione um rascunho acima.",
    };
  }
  const prop = versions.find((v) => String(v.id) === String(sourceKey));
  if (!prop) {
    return {
      label: "Nenhuma proposta",
      alloc: [],
      slots: activeSlots,
      emptyReason: "Nenhuma proposta disponível.",
    };
  }
  return {
    label: `${prop.course_name || prop.scope} (${fmtDateTime(prop.createdAt)})`,
    alloc: prop.alloc || [],
    slots: prop.slots?.length ? prop.slots : activeSlots,
    emptyReason: "Esta proposta não possui aulas alocadas.",
  };
}

function summarizeAlloc(alloc) {
  const totalMins = alloc.reduce(
    (acc, a) => acc + Math.max(0, timeToMins(a.end) - timeToMins(a.start)),
    0
  );
  const courses = new Set(alloc.map((a) => a.course));
  const profs = new Set(alloc.filter((a) => a.professorId != null).map((a) => a.professor));
  return {
    lessons: alloc.length,
    duration: fmtDuration(totalMins),
    coursesCount: courses.size,
    profsCount: profs.size,
  };
}

export async function renderReportsPage() {
  const [versions, slots, profs] = await Promise.all([
    api("schedules/"),
    api("slots/"),
    api("professors/"),
  ]);

  const activeSlots = slots.filter((s) => s.is_active);
  const profById = new Map(profs.map((p) => [p.id, p]));
  const hasPublished = versions.some((v) => v.status === "published");

  let sourceKey = hasPublished ? "published" : versions[0] ? String(versions[0].id) : "published";
  let reportTab = "general"; // general | course | professor
  let selectedCourse = "";
  let selectedProf = "";

  const render = () => {
    const src = collectSourceData(sourceKey, versions, activeSlots);
    const alloc = src.alloc;
    const courseNames = [...new Set(alloc.map((a) => a.course))].sort((a, b) =>
      a.localeCompare(b, "pt-BR")
    );
    const profEntries = [
      ...new Map(
        alloc.filter((a) => a.professorId != null).map((a) => [a.professorId, a.professor])
      ).entries(),
    ].sort((a, b) => a[1].localeCompare(b[1], "pt-BR"));

    if (!selectedCourse || !courseNames.includes(selectedCourse)) {
      selectedCourse = courseNames[0] || "";
    }
    if (!selectedProf || !profEntries.some(([id]) => String(id) === String(selectedProf))) {
      selectedProf = profEntries[0] ? String(profEntries[0][0]) : "";
    }

    const summary = summarizeAlloc(alloc);
    const selectedProfLabel =
      profEntries.find(([id]) => String(id) === String(selectedProf))?.[1] || "Docente";

    let reportBody = "";
    if (!alloc.length) {
      reportBody = `<div class="empty">${esc(src.emptyReason)}</div>`;
    } else if (reportTab === "general") {
      reportBody = `
        <div class="stat-strip stat-strip-compact">
          <div class="stat-item"><span class="stat-value num">${summary.lessons}</span><span class="stat-label">aulas alocadas</span></div>
          <div class="stat-item"><span class="stat-value num">${summary.coursesCount}</span><span class="stat-label">turmas / cursos</span></div>
          <div class="stat-item"><span class="stat-value num">${summary.profsCount}</span><span class="stat-label">professores</span></div>
          <div class="stat-item"><span class="stat-value num">${summary.duration}</span><span class="stat-label">carga horária total</span></div>
        </div>
        ${renderConstraintLegend(alloc)}
        ${renderCourseScheduleGroups(alloc, src.slots, { showPrintButton: true })}
      `;
    } else if (reportTab === "course") {
      const courseAlloc = alloc.filter((a) => a.course === selectedCourse);
      const cSummary = summarizeAlloc(courseAlloc);
      const usedSlots = usedSlotsForAllocations(courseAlloc, src.slots);
      const subjectBreakdown = Object.values(
        courseAlloc.reduce((acc, a) => {
          const k = `${a.subjectId}|${a.professorId}`;
          if (!acc[k]) {
            acc[k] = { subject: a.subject, code: a.code, professor: a.professor, count: 0 };
          }
          acc[k].count += 1;
          return acc;
        }, {})
      ).sort((a, b) => a.subject.localeCompare(b.subject, "pt-BR"));

      reportBody = `
        <div class="bar no-print">
          <select id="rep-course" class="select-auto select-strong" aria-label="Selecionar turma">
            ${courseNames
              .map((name) => `<option value="${esc(name)}" ${name === selectedCourse ? "selected" : ""}>Turma: ${esc(name)}</option>`)
              .join("")}
          </select>
          <span class="meta-summary num">${cSummary.lessons} aula(s) · ${cSummary.duration} · ${cSummary.profsCount} docente(s)</span>
        </div>
        <h3 class="section-title print-heading">${esc(selectedCourse)}</h3>
        ${renderConstraintLegend(courseAlloc)}
        ${renderScheduleGrid(courseAlloc, usedSlots, { showCourse: false })}
        <div class="tw" style="margin-top:16px">
          <table>
            <thead><tr><th>Código</th><th>Disciplina</th><th>Professor</th><th class="col-center">Aulas/sem</th></tr></thead>
            <tbody>
              ${subjectBreakdown
                .map(
                  (row) => `<tr>
                    <td class="num">${esc(row.code)}</td>
                    <td><b>${esc(row.subject)}</b></td>
                    <td>${esc(row.professor)}</td>
                    <td class="col-center num">${row.count}</td>
                  </tr>`
                )
                .join("")}
            </tbody>
          </table>
        </div>
      `;
    } else {
      const pid = Number(selectedProf);
      const profAlloc = alloc.filter((a) => a.professorId === pid);
      const pSummary = summarizeAlloc(profAlloc);
      const profMeta = profById.get(pid);
      const usedSlots = usedSlotsForAllocations(profAlloc, src.slots);

      reportBody = `
        <div class="bar no-print">
          <select id="rep-prof" class="select-auto select-strong" aria-label="Selecionar professor">
            ${profEntries
              .map(
                ([id, name]) =>
                  `<option value="${id}" ${String(id) === String(selectedProf) ? "selected" : ""}>Professor: ${esc(name)}</option>`
              )
              .join("")}
          </select>
          <span class="meta-summary num">
            ${pSummary.lessons} aula(s) · ${pSummary.duration}${profMeta ? ` / ${profMeta.max_weekly_hours} h máx.` : ""} · ${pSummary.coursesCount} turma(s)
          </span>
        </div>
        <h3 class="section-title print-heading">Horário por Professor — ${esc(selectedProfLabel)}</h3>
        ${renderScheduleGrid(profAlloc, usedSlots, { showCourse: true, showProfessor: false })}
      `;
    }

    const printMenuCourses = reportTab === "general" ? courseNames : [];

    $("#main").innerHTML = `
      <div class="page-head">
        <h2>Relatórios de Horários</h2>
        <p class="page-subtitle">
          Consulte as grades separadas por curso e período, o detalhamento por turma e o horário individual por professor.
        </p>
      </div>

      <div class="bar toolbar no-print">
        <select id="rep-src" class="select-auto select-strong" aria-label="Fonte dos dados do relatório">
          <option value="published" ${sourceKey === "published" ? "selected" : ""}>Grades publicadas (consolidado)</option>
          ${versions
            .map(
              (v) =>
                `<option value="${v.id}" ${String(v.id) === String(sourceKey) ? "selected" : ""}>Proposta: ${esc(v.course_name || v.scope)} · ${fmtDateTime(v.createdAt)} (${STATUS_META[v.status][0]} · ${ALGORITHMS[v.algorithm] || v.algorithm})</option>`
            )
            .join("")}
        </select>
        ${renderPrintControl("rep-print", printMenuCourses, { disabled: !alloc.length })}
      </div>

      <div class="tabs no-print" role="tablist">
        ${[
          ["general", "Horário geral"],
          ["course", "Horário por turma"],
          ["professor", "Horário por professor"],
        ]
          .map(
            ([k, label]) =>
              `<button role="tab" data-rt="${k}" aria-selected="${reportTab === k}">${label}</button>`
          )
          .join("")}
      </div>

      <section class="report-content">
        ${reportBody}
      </section>
    `;

    $("#rep-src").onchange = (e) => {
      sourceKey = e.target.value;
      selectedCourse = "";
      selectedProf = "";
      render();
    };

    const mainEl = $("#main");
    bindCoursePrintButtons(mainEl);
    bindPrintControl(mainEl, "rep-print", {
      onPrintAll: () => {
        if (reportTab === "course") {
          printDocument({ title: `Grade - ${selectedCourse}` });
        } else if (reportTab === "professor") {
          printDocument({ title: `Grade - ${selectedProfLabel}` });
        } else if (courseNames.length === 1) {
          printCourseBlock(mainEl, courseNames[0]);
        } else {
          printDocument({ title: `Grades - ${src.label}` });
        }
      },
      onPrintCourse: (courseName) => printCourseBlock(mainEl, courseName),
    });

    document.querySelectorAll("[data-rt]").forEach((btn) => {
      btn.onclick = () => {
        reportTab = btn.dataset.rt;
        render();
      };
    });

    if ($("#rep-course")) {
      $("#rep-course").onchange = (e) => {
        selectedCourse = e.target.value;
        render();
      };
    }

    if ($("#rep-prof")) {
      $("#rep-prof").onchange = (e) => {
        selectedProf = e.target.value;
        render();
      };
    }
  };

  render();
}
