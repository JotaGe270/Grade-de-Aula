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

export function renderScheduleGrid(allocations, slots, options = {}) {
  const { showCourse = false, showProfessor = true } = options;
  const days = [...new Set(slots.map((s) => s.weekday))].sort((a, b) => a - b);
  const times = [...new Set(slots.map((s) => `${fmtTime(s.start)}–${fmtTime(s.end)}`))].sort();

  const head = days.map((d) => `<th class="col-center">${DAYS[d]}</th>`).join("");
  const body = times
    .map((timeLabel) => {
      const cells = days
        .map((d) => {
          const blocks = allocations
            .filter((a) => a.weekday === d && `${fmtTime(a.start)}–${fmtTime(a.end)}` === timeLabel)
            .map((a) => {
              const courseLine = showCourse
                ? `<span class="blk-course">${esc(a.course)}</span>`
                : "";
              const profLine = showProfessor
                ? `<small>${esc(a.professor)}</small>`
                : "";
              return `<div class="blk" style="${courseBlockStyle(a.course)}" title="${esc(a.course)} — ${esc(a.subject)} (${esc(a.professor)})">${courseLine}<b>${esc(a.subject)}</b>${profLine}</div>`;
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
