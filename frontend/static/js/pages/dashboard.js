import { api, state } from "../api.js";
import { $, esc } from "../ui.js";

const ROLE_GUIDANCE = {
  manager: "Cadastre coordenadores, professores e os horários em que as aulas podem acontecer.",
  coordinator:
    "Você pode coordenar um ou mais cursos, cadastrar disciplinas, informar sua disponibilidade docente e gerar a grade por curso na tela de Alocação.",
  professor:
    "Marque seus horários disponíveis em “Meu perfil”; o coordenador atribui as disciplinas com base neles.",
};

export async function renderDashboard() {
  const data = await api("dashboard/");
  $("#main").innerHTML = `
    <div class="page-head">
      <h2>Olá, ${esc(state.user.name)}</h2>
      <p class="page-subtitle">${ROLE_GUIDANCE[state.user.role] || ""}</p>
    </div>
    <section class="stat-strip" aria-label="Resumo">
      ${data.cards
        .map(
          (item) => `
        <div class="stat-item">
          <span class="stat-value num">${esc(item.value)}</span>
          <span class="stat-label">${esc(item.label)}</span>
        </div>`
        )
        .join("")}
    </section>
  `;
}
