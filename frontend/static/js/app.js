import { api, errText, setOnUnauthorized, state } from "./api.js";
import {
  openAssignSubjectsDialog,
  openAvailabilityDialog,
  openCourseSlotsDialog,
  renderListPage,
} from "./crud.js";
import { renderAllocationPage } from "./pages/allocation.js";
import { renderAvailabilityPage } from "./pages/availability.js";
import { renderDashboard } from "./pages/dashboard.js";
import { renderMyGridPage } from "./pages/mygrid.js";
import { renderReportsPage } from "./pages/reports.js";
import { NAV_BY_ROLE, buildResources } from "./resources.js";
import { $, BRAND_LOGO_SVG, ROLES, esc, initPasswordToggles, renderPasswordInput, toast } from "./ui.js";

let resources;

function resetLoginForm() {
  const emailEl = $("#em");
  const pwEl = $("#pw");
  const errEl = $("#lerr");
  if (emailEl) emailEl.value = "";
  if (pwEl) {
    pwEl.value = "";
    pwEl.type = "password";
  }
  const toggleBtn = document.querySelector('#login .pw-toggle');
  if (toggleBtn) {
    toggleBtn.setAttribute("aria-pressed", "false");
    toggleBtn.setAttribute("aria-label", "Mostrar senha");
    const icon = toggleBtn.querySelector("i");
    if (icon) icon.className = "fa-regular fa-eye";
  }
  if (errEl) errEl.textContent = "";
}

function logout() {
  api("auth/logout/", "POST").catch(() => {});
  sessionStorage.removeItem("t");
  state.token = null;
  state.user = null;
  $("#main").innerHTML = "";
  resetLoginForm();
  boot();
}

setOnUnauthorized(logout);

async function navigate(key) {
  document.querySelectorAll("#nav button").forEach((btn) => {
    if (btn.dataset.k === key) {
      btn.setAttribute("aria-current", "page");
    } else {
      btn.removeAttribute("aria-current");
    }
  });

  $("#main").innerHTML = '<p class="mut">Carregando…</p>';
  try {
    if (key === "dash") await renderDashboard();
    else if (key === "avail") await renderAvailabilityPage();
    else if (key === "alloc") await renderAllocationPage();
    else if (key === "reports") await renderReportsPage();
    else if (key === "mygrid") await renderMyGridPage();
    else await renderListPage(key, resources);
  } catch (e) {
    $("#main").innerHTML = `<p class="err">${esc(errText(e))}</p>`;
  }
}

resources = buildResources({
  onShowAvailability: (prof, done) =>
    openAvailabilityDialog(prof, done || (() => navigate("users"))),
  onAssignSubjects: (prof, done) =>
    openAssignSubjectsDialog(prof, done || (() => navigate("users"))),
  onEditCourseSlots: (course, done) =>
    openCourseSlotsDialog(course, done || (() => navigate("courses"))),
});

function openPasswordDialog() {
  const dlg = $("#dlg");
  dlg.innerHTML = `
    <form method="dialog" id="fm">
      <h3>Alterar senha</h3>
      <label for="p0">Senha atual</label>
      ${renderPasswordInput("p0", { required: true, autocomplete: "current-password" })}
      <label for="p1">Nova senha</label>
      ${renderPasswordInput("p1", { required: true, autocomplete: "new-password" })}
      <div class="err" id="ferr" role="alert"></div>
      <div class="row">
        <button type="button" id="cx">Cancelar</button>
        <button class="pri">Salvar senha</button>
      </div>
    </form>
  `;
  dlg.showModal();
  $("#cx").onclick = () => dlg.close();
  $("#fm").onsubmit = async (e) => {
    e.preventDefault();
    try {
      await api("auth/password/", "POST", {
        current: $("#p0").value,
        new: $("#p1").value,
      });
      dlg.close();
      toast("Senha alterada.");
    } catch (er) {
      $("#ferr").textContent = errText(er);
    }
  };
}

async function boot() {
  if (state.token && !state.user) {
    try {
      state.user = await api("auth/me/");
    } catch {
      state.token = null;
    }
  }

  $("#login").hidden = Boolean(state.user);
  $("#app").hidden = !state.user;
  if (!state.user) return;

  $("#who").textContent = `${state.user.name} · ${ROLES[state.user.role]}`;
  $("#nav").innerHTML =
    `<b><span class="mark" aria-hidden="true">${BRAND_LOGO_SVG}</span>Grade Acadêmica</b>` +
    NAV_BY_ROLE[state.user.role]
      .map(([k, label]) =>
        k === "sec"
          ? `<div class="nav-sec">${label}</div>`
          : `<button data-k="${k}">${label}</button>`
      )
      .join("");

  navigate("dash");
}

$("#nav").onclick = (e) => {
  const btn = e.target.closest("button");
  if (btn) navigate(btn.dataset.k);
};

$("#out").onclick = logout;
$("#pwbtn").onclick = openPasswordDialog;

$("#go").onclick = async () => {
  $("#lerr").textContent = "";
  $("#go").disabled = true;
  try {
    const data = await api("auth/login/", "POST", {
      email: $("#em").value,
      password: $("#pw").value,
    });
    state.token = data.token;
    state.user = data.user;
    sessionStorage.setItem("t", data.token);
    resetLoginForm();
    boot();
  } catch (e) {
    $("#lerr").textContent = errText(e);
  } finally {
    $("#go").disabled = false;
  }
};

$("#pw").onkeydown = (e) => {
  if (e.key === "Enter") $("#go").click();
};

$("#dlg").addEventListener("close", () => {
  $("#dlg").style.width = "";
});

initPasswordToggles();
boot();
