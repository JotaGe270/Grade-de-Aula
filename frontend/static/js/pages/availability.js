import { api, errText, state } from "../api.js";
import {
  $,
  ROLES,
  bindAvailabilityGrid,
  esc,
  fmtDuration,
  renderAvailabilityGrid,
  timeToMins,
  toast,
} from "../ui.js";

export async function renderAvailabilityPage() {
  const [allSlots, myAvailability, myProfList] = await Promise.all([
    api("slots/"),
    api("availability/me/"),
    api("professors/?me=1"),
  ]);

  const slots = allSlots.filter((s) => s.is_active);
  const selected = new Set(myAvailability.slots);
  const me = myProfList[0];

  const calcHours = () =>
    fmtDuration(
      slots
        .filter((s) => selected.has(s.id))
        .reduce((acc, s) => acc + (timeToMins(s.end) - timeToMins(s.start)), 0)
    );

  const pageTitle =
    state.user.role === "coordinator" ? "Minha disponibilidade docente" : "Meu perfil";

  $("#main").innerHTML = `
    <div class="page-head">
      <h2>${pageTitle}</h2>
    </div>
    ${me
      ? `<section class="flat-section profile-section">
          <div class="form-grid">
            <div>
              <label for="pn">Nome completo</label>
              <input id="pn" value="${esc(me.full_name)}">
            </div>
            <div>
              <label for="pi">Identificador institucional</label>
              <input id="pi" value="${esc(me.institutional_id)}">
            </div>
          </div>
          <div class="profile-footer">
            <span class="mut">${esc(me.email)} · Carga semanal máxima: <strong class="num">${me.max_weekly_hours} h</strong> (definida pelo gestor)</span>
            <button id="psave">Salvar dados</button>
          </div>
          <div class="err" id="perr" role="alert"></div>
        </section>`
      : ""}
    <section class="flat-section">
      <div class="bar">
        <h3 class="section-title">Horários em que posso lecionar</h3>
        <button class="pri" id="save">Salvar disponibilidade</button>
      </div>
      <p class="mut">
        Clique ou arraste para marcar. A disponibilidade vale para qualquer disciplina; você pode marcar mais horas do que sua carga máxima — a alocação respeita o limite.
      </p>
      <div class="leg">
        <span class="swatch on">Disponível</span>
        <span class="swatch">Indisponível</span>
        <strong id="hrs" class="num"></strong>
      </div>
      ${slots.length ? `<div id="g">${renderAvailabilityGrid(slots, selected, true)}</div>` : '<div class="empty">O gestor ainda não configurou horários.</div>'}
    </section>
  `;

  const updateHours = () => {
    $("#hrs").textContent = `${calcHours()} marcadas`;
  };
  updateHours();

  if (slots.length) {
    bindAvailabilityGrid($("#g"), selected, updateHours);
  }

  $("#save").onclick = async () => {
    try {
      await api("availability/me/", "PUT", { slots: [...selected] });
      toast("Disponibilidade salva.");
    } catch (e) {
      toast(errText(e), true);
    }
  };

  if (me) {
    $("#psave").onclick = async () => {
      $("#perr").textContent = "";
      try {
        const updated = await api("profile/me/", "PATCH", {
          full_name: $("#pn").value,
          institutional_id: $("#pi").value,
        });
        state.user.name = updated.full_name;
        $("#who").textContent = `${state.user.name} · ${ROLES[state.user.role]}`;
        toast("Dados salvos.");
      } catch (e) {
        $("#perr").textContent = errText(e);
      }
    };
  }
}
