import { api } from "../api.js";
import { $, fmtDuration, renderScheduleGrid, timeToMins } from "../ui.js";

export async function renderMyGridPage() {
  const [profs, versions, slots] = await Promise.all([
    api("professors/?me=1"),
    api("schedules/"),
    api("slots/"),
  ]);

  const me = profs[0];
  const publishedList = versions.filter((x) => x.status === "published");
  const myAllocations = me
    ? publishedList.flatMap((v) => v.alloc.filter((a) => a.professorId === me.id))
    : [];
  const totalMins = myAllocations.reduce(
    (sum, a) => sum + (timeToMins(a.end) - timeToMins(a.start)),
    0
  );
  const activeSlots = slots.filter((s) => s.is_active);

  const summary = myAllocations.length
    ? `<span class="meta-summary num">${myAllocations.length} aula(s) na semana · ${fmtDuration(totalMins)} alocadas</span>`
    : "";

  $("#main").innerHTML = `
    <div class="bar">
      <h2>Minha grade</h2>
      ${publishedList.length ? `<span class="tag">${publishedList.length} curso(s) publicado(s)</span>` : ""}
      ${summary}
    </div>
    ${!publishedList.length
      ? '<div class="empty">Nenhuma grade publicada ainda. Quando o coordenador publicar, suas aulas aparecem aqui.</div>'
      : !myAllocations.length
      ? '<div class="empty">Você não foi alocado em nenhuma aula nas grades publicadas.</div>'
      : renderScheduleGrid(myAllocations, activeSlots)}
  `;
}
