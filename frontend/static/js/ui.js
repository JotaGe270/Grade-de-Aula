export const $ = (selector) => document.querySelector(selector);

export const esc = (value) =>
  String(value ?? "").replace(
    /[&<>"']/g,
    (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch])
  );

export const DAYS = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado"];

export const ROLES = {
  manager: "Gestor",
  coordinator: "Coordenador",
  professor: "Professor",
};

export const STATUS_META = {
  draft: ["Rascunho", "off"],
  published: ["Publicada", "ok"],
  archived: ["Arquivada", "off"],
};

export const ALGORITHMS = {
  hybrid: "Híbrido (SA + Busca Tabu)",
  sa: "Simulated Annealing",
  tabu: "Busca Tabu (Tabu Search)",
};

export const fmtTime = (timeStr) => String(timeStr || "").slice(0, 5);

export const timeToMins = (timeStr) =>
  Number(timeStr.slice(0, 2)) * 60 + Number(timeStr.slice(3, 5));

export const fmtDuration = (minutes) => {
  const hours = Math.floor(minutes / 60);
  const rem = minutes % 60;
  if (rem) {
    return hours ? `${hours}h ${rem}min` : `${rem}min`;
  }
  return `${hours} h`;
};

export const fmtDateTime = (iso) =>
  new Date(iso).toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" });

export const actLabel = (isActive) => (isActive ? "Ativo" : "Inativo");

export const BRAND_LOGO_SVG = `
  <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
    <rect x="3" y="4" width="18" height="17" rx="3"></rect>
    <line x1="8" y1="2.5" x2="8" y2="6"></line>
    <line x1="16" y1="2.5" x2="16" y2="6"></line>
    <line x1="3" y1="9.5" x2="21" y2="9.5"></line>
    <rect x="6.5" y="12.5" width="3.5" height="2.5" rx="0.6" fill="currentColor" stroke="none"></rect>
    <rect x="12" y="12.5" width="5.5" height="2.5" rx="0.6" fill="currentColor" opacity="0.55" stroke="none"></rect>
    <rect x="6.5" y="16.5" width="5.5" height="2.5" rx="0.6" fill="currentColor" opacity="0.55" stroke="none"></rect>
    <rect x="14" y="16.5" width="3.5" height="2.5" rx="0.6" fill="currentColor" stroke="none"></rect>
  </svg>
`;

export function renderPasswordInput(id, { required = false, autocomplete = "new-password" } = {}) {
  return `
    <div class="pw-wrap">
      <input id="${id}" type="password" ${required ? "required" : ""} autocomplete="${autocomplete}">
      <button type="button" class="pw-toggle" aria-label="Mostrar senha" aria-pressed="false" data-target="${id}">
        <i class="fa-regular fa-eye" aria-hidden="true"></i>
      </button>
    </div>
  `;
}

export function initPasswordToggles() {
  document.addEventListener("click", (e) => {
    const btn = e.target.closest(".pw-toggle");
    if (!btn) return;
    const input = document.getElementById(btn.dataset.target);
    if (!input) return;
    const show = input.type === "password";
    input.type = show ? "text" : "password";
    btn.setAttribute("aria-pressed", String(show));
    btn.setAttribute("aria-label", show ? "Ocultar senha" : "Mostrar senha");
    const icon = btn.querySelector("i");
    if (icon) {
      icon.className = show ? "fa-regular fa-eye-slash" : "fa-regular fa-eye";
    }
  });
}

function courseHue(name) {
  let hash = 0;
  for (const ch of String(name || "")) {
    hash = (hash * 37 + ch.charCodeAt(0)) % 360;
  }
  return hash;
}

export function courseBlockStyle(courseName) {
  const hue = courseHue(courseName);
  return `background:hsl(${hue},28%,95%);border-color:hsl(${hue},34%,44%)`;
}

export function toast(message, isError = false) {
  const el = $("#toast");
  el.textContent = message;
  el.className = isError ? "bad" : "";
  el.style.display = "block";
  clearTimeout(el._timer);
  el._timer = setTimeout(() => {
    el.style.display = "none";
  }, 3500);
}

export function renderAvailabilityGrid(slots, selectedIds, editable) {
  const days = [...new Set(slots.map((s) => s.weekday))].sort((a, b) => a - b);
  const times = [...new Set(slots.map((s) => `${fmtTime(s.start)}–${fmtTime(s.end)}`))].sort();
  const byKey = {};
  slots.forEach((s) => {
    byKey[`${s.weekday}|${fmtTime(s.start)}–${fmtTime(s.end)}`] = s.id;
  });

  const head = days.map((d) => `<th class="col-center">${DAYS[d]}</th>`).join("");
  const body = times
    .map((timeLabel) => {
      const cells = days
        .map((d) => {
          const slotId = byKey[`${d}|${timeLabel}`];
          if (!slotId) return "<td></td>";
          const pressed = selectedIds.has(slotId);
          return `<td><button class="cell" data-s="${slotId}" aria-pressed="${pressed}" aria-label="${DAYS[d]} ${timeLabel}" ${editable ? "" : "disabled"}>${pressed ? "Disponível" : "—"}</button></td>`;
        })
        .join("");
      return `<tr><td class="num">${timeLabel}</td>${cells}</tr>`;
    })
    .join("");

  return `<div class="tw"><table class="grid"><thead><tr><th>Horário</th>${head}</tr></thead><tbody>${body}</tbody></table></div>`;
}

let activePointerCleanup = null;

export function bindAvailabilityGrid(root, selectedIds, onChange) {
  if (activePointerCleanup) {
    activePointerCleanup();
    activePointerCleanup = null;
  }

  let dragMode = null;
  const applyCell = (btn) => {
    const id = Number(btn.dataset.s);
    if (dragMode) {
      selectedIds.add(id);
    } else {
      selectedIds.delete(id);
    }
    btn.setAttribute("aria-pressed", String(dragMode));
    btn.textContent = dragMode ? "Disponível" : "—";
    onChange();
  };

  root.onpointerdown = (e) => {
    const btn = e.target.closest(".cell");
    if (!btn || btn.disabled) return;
    e.preventDefault();
    dragMode = !selectedIds.has(Number(btn.dataset.s));
    applyCell(btn);
  };

  root.onpointerover = (e) => {
    if (dragMode === null || e.buttons !== 1) return;
    const btn = e.target.closest(".cell");
    if (btn && !btn.disabled && selectedIds.has(Number(btn.dataset.s)) !== dragMode) {
      applyCell(btn);
    }
  };

  const handlePointerUp = () => {
    dragMode = null;
  };
  window.addEventListener("pointerup", handlePointerUp);
  activePointerCleanup = () => window.removeEventListener("pointerup", handlePointerUp);

  root.onkeydown = (e) => {
    if ((e.key === "Enter" || e.key === " ") && e.target.classList.contains("cell")) {
      e.preventDefault();
      dragMode = !selectedIds.has(Number(e.target.dataset.s));
      applyCell(e.target);
      dragMode = null;
    }
  };
}

export function renderConstraintLegend(allocations = []) {
  const counts = { ok: 0, soft: 0, hard: 0, missing: 0 };
  for (const a of allocations) {
    const lvl = a.constraintLevel || "ok";
    if (lvl in counts) counts[lvl] += 1;
    else counts.ok += 1;
  }
  return `
    <div class="leg no-print" aria-label="Legenda de restrições da grade">
      <span class="swatch swatch-ok">Normal (${counts.ok})</span>
      <span class="swatch swatch-soft">Restrição fraca — Amarelo (${counts.soft})</span>
      <span class="swatch swatch-hard">Restrição forte — Vermelho (${counts.hard})</span>
      <span class="swatch swatch-missing">Faltando professor (${counts.missing})</span>
    </div>
  `;
}

export function renderScheduleGrid(allocations, slots, options = {}) {
  const { showCourse = false, showProfessor = true } = options;
  const days = DAYS.map((_, i) => i);
  const times = [...new Set(slots.map((s) => `${fmtTime(s.start)}–${fmtTime(s.end)}`))].sort();

  const head = days.map((d) => `<th class="col-center">${DAYS[d]}</th>`).join("");
  const body = times
    .map((timeLabel) => {
      const cells = days
        .map((d) => {
          const blocks = allocations
            .filter((a) => a.weekday === d && `${fmtTime(a.start)}–${fmtTime(a.end)}` === timeLabel)
            .map((a) => {
              const level = a.constraintLevel || "ok";
              const violations = Array.isArray(a.violations) ? a.violations : [];
              const courseLine = showCourse
                ? `<span class="blk-course">${esc(a.course)}</span>`
                : "";
              const profLine =
                level === "missing"
                  ? ""
                  : showProfessor
                  ? `<small>${esc(a.professor)}</small>`
                  : "";
              const badge =
                level === "missing"
                  ? '<span class="blk-badge blk-badge-missing"><i class="fa-solid fa-user-xmark" aria-hidden="true"></i> Faltando professor</span>'
                  : "";
              const reasonLine =
                level !== "ok" && violations.length
                  ? `<span class="blk-reason">${esc(violations[0])}</span>`
                  : "";
              const cls = level === "ok" ? "blk" : `blk blk-${level}`;
              const styleAttr = level === "ok" ? `style="${courseBlockStyle(a.course)}"` : "";
              const titleParts = [
                `${a.course} — ${a.subject} (${a.professor})`,
                ...(violations.length ? [`Alertas: ${violations.join(" ")}`] : []),
              ];
              return `<div class="${cls}" ${styleAttr} title="${esc(titleParts.join(" | "))}">${courseLine}<b>${esc(a.subject)}</b>${profLine}${badge}${reasonLine}</div>`;
            })
            .join("");
          return `<td>${blocks}</td>`;
        })
        .join("");
      return `<tr><td class="num">${timeLabel}</td>${cells}</tr>`;
    })
    .join("");

  return `<div class="tw"><table class="grid ag"><thead><tr><th>Horário</th>${head}</tr></thead><tbody>${body}</tbody></table></div>`;
}

export function groupAllocationsByCourse(allocations) {
  const map = new Map();
  for (const item of allocations || []) {
    const key = item.course || "Sem curso";
    if (!map.has(key)) map.set(key, []);
    map.get(key).push(item);
  }
  return [...map.entries()]
    .sort((a, b) => a[0].localeCompare(b[0], "pt-BR"))
    .map(([course, items]) => ({ course, allocations: items }));
}

export function usedSlotsForAllocations(allocations, slots) {
  if (!allocations?.length) return slots || [];
  const usedTimes = new Set(
    allocations.map((a) => `${fmtTime(a.start)}–${fmtTime(a.end)}`)
  );
  const used = (slots || []).filter((sl) =>
    usedTimes.has(`${fmtTime(sl.start)}–${fmtTime(sl.end)}`)
  );
  return used.length ? used : slots || [];
}

export function renderCourseScheduleGroups(allocations, slots, options = {}) {
  const { showPrintButton = true, showProfessor = true } = options;
  const groups = groupAllocationsByCourse(allocations);

  return `
    <div class="course-schedule-blocks">
      ${groups
        .map(({ course, allocations: courseAlloc }) => {
          const totalMins = courseAlloc.reduce(
            (acc, a) => acc + Math.max(0, timeToMins(a.end) - timeToMins(a.start)),
            0
          );
          const profCount = new Set(
            courseAlloc.filter((a) => a.professorId != null).map((a) => a.professor)
          ).size;
          const softCount = courseAlloc.filter((a) => a.constraintLevel === "soft").length;
          const hardCount = courseAlloc.filter((a) => a.constraintLevel === "hard").length;
          const missingCount = courseAlloc.filter((a) => a.constraintLevel === "missing").length;
          const alertBadges = [
            softCount ? `<span class="tag warn">${softCount} fraca(s)</span>` : "",
            hardCount ? `<span class="tag bad">${hardCount} forte(s)</span>` : "",
            missingCount ? `<span class="tag bad">${missingCount} sem professor</span>` : "",
          ].join("");
          const gridSlots = usedSlotsForAllocations(courseAlloc, slots);
          return `
            <article class="course-schedule-block" data-course-group="${esc(course)}">
              <div class="course-grid-head">
                <div class="course-grid-title-wrap">
                  <h3 class="section-title course-grid-title">${esc(course)}</h3>
                  <span class="meta-summary num">${courseAlloc.length} aula(s) · ${fmtDuration(totalMins)} · ${profCount} docente(s)</span>
                  ${alertBadges}
                </div>
                ${showPrintButton
                  ? `<button type="button" class="tonal btn-sm course-print-btn no-print" data-print-course="${esc(course)}">
                      <i class="fa-solid fa-print" aria-hidden="true"></i> Imprimir / PDF
                    </button>`
                  : ""}
              </div>
              ${renderScheduleGrid(courseAlloc, gridSlots, { showCourse: false, showProfessor })}
            </article>
          `;
        })
        .join("")}
    </div>
  `;
}

let activePrintCleanup = null;

export function printDocument({ targetEl = null, title = "" } = {}) {
  if (activePrintCleanup) activePrintCleanup();

  const prevTitle = document.title;
  if (title) document.title = title;
  if (targetEl) {
    document.body.classList.add("printing-single");
    targetEl.classList.add("print-target");
  }

  let cleaned = false;
  const cleanup = () => {
    if (cleaned) return;
    cleaned = true;
    document.title = prevTitle;
    document.body.classList.remove("printing-single");
    if (targetEl) targetEl.classList.remove("print-target");
    window.removeEventListener("afterprint", cleanup);
    window.removeEventListener("focus", onFocusCleanup);
    activePrintCleanup = null;
  };
  const onFocusCleanup = () => setTimeout(cleanup, 300);
  activePrintCleanup = cleanup;

  window.addEventListener("afterprint", cleanup);
  window.addEventListener("focus", onFocusCleanup);
  window.print();
}

export function bindCoursePrintButtons(root) {
  if (!root) return;
  root.querySelectorAll("[data-print-course]").forEach((btn) => {
    btn.onclick = () => {
      const courseName = btn.dataset.printCourse;
      printCourseBlock(root, courseName);
    };
  });
}

export function printCourseBlock(root, courseName) {
  if (!root || !courseName) return;
  const targetEl = [...root.querySelectorAll(".course-schedule-block")].find(
    (el) => el.dataset.courseGroup === courseName
  );
  if (targetEl) {
    printDocument({ targetEl, title: `Grade - ${courseName}` });
  }
}

export function renderPrintControl(id, courses = [], { disabled = false } = {}) {
  if (disabled || courses.length <= 1) {
    return `
      <button type="button" class="tonal no-print" id="${id}" ${disabled ? "disabled" : ""}>
        <i class="fa-solid fa-print" aria-hidden="true"></i> Imprimir / PDF
      </button>
    `;
  }
  return `
    <div class="print-dropdown no-print" data-print-wrap="${id}">
      <button type="button" class="tonal" id="${id}" aria-haspopup="menu" aria-expanded="false">
        <i class="fa-solid fa-print" aria-hidden="true"></i> Imprimir / PDF <i class="fa-solid fa-chevron-down print-caret" aria-hidden="true"></i>
      </button>
      <div class="print-menu" role="menu" hidden>
        <button type="button" role="menuitem" data-print-action="all">
          <i class="fa-solid fa-layer-group" aria-hidden="true"></i> Todas as grades (1 por página)
        </button>
        <div class="print-menu-sep" role="separator"></div>
        <div class="print-menu-label">Baixar separadamente</div>
        ${courses
          .map(
            (name) => `
          <button type="button" role="menuitem" data-print-menu-course="${esc(name)}">
            <i class="fa-regular fa-file-pdf" aria-hidden="true"></i> ${esc(name)}
          </button>`
          )
          .join("")}
      </div>
    </div>
  `;
}

let activePrintMenuCleanup = null;

export function bindPrintControl(root, id, { onPrintAll, onPrintCourse } = {}) {
  if (activePrintMenuCleanup) {
    activePrintMenuCleanup();
    activePrintMenuCleanup = null;
  }
  const btn = root?.querySelector(`#${id}`);
  if (!btn || btn.disabled) return;

  const wrap = root.querySelector(`[data-print-wrap="${id}"]`);
  if (!wrap) {
    btn.onclick = () => onPrintAll?.();
    return;
  }

  const menu = wrap.querySelector(".print-menu");
  const close = () => {
    if (!menu) return;
    menu.hidden = true;
    btn.setAttribute("aria-expanded", "false");
  };

  btn.onclick = (e) => {
    e.stopPropagation();
    const opening = menu.hidden;
    menu.hidden = !opening;
    btn.setAttribute("aria-expanded", String(opening));
  };

  menu.querySelector('[data-print-action="all"]').onclick = () => {
    close();
    onPrintAll?.();
  };

  menu.querySelectorAll("[data-print-menu-course]").forEach((item) => {
    item.onclick = () => {
      const courseName = item.dataset.printMenuCourse;
      close();
      onPrintCourse?.(courseName);
    };
  });

  const handleDocClick = (e) => {
    if (!wrap.contains(e.target)) close();
  };
  const handleKeyDown = (e) => {
    if (e.key === "Escape") close();
  };
  document.addEventListener("click", handleDocClick);
  document.addEventListener("keydown", handleKeyDown);
  activePrintMenuCleanup = () => {
    document.removeEventListener("click", handleDocClick);
    document.removeEventListener("keydown", handleKeyDown);
  };
}
