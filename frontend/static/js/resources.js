import { DAYS, ROLES, fmtDuration, fmtTime } from "./ui.js";

export const asProfessor = (row) => ({
  ...row,
  id: row.professor_id,
  full_name: row.full_name || row.first_name,
  subjects: row.subjects || [],
});

export function buildResources({ onShowAvailability, onAssignSubjects, onEditCourseSlots }) {
  return {
    users: {
      title: "Usuários",
      path: "users",
      writeRoles: ["manager"],
      cols: [
        ["first_name", "Nome"],
        ["email", "E-mail"],
        ["role", "Perfil", (v) => ROLES[v]],
      ],
      extra: [
        ["Disponibilidade", (r, done) => onShowAvailability(asProfessor(r), done), ["manager", "coordinator"], (r) => !!r.professor_id],
        ["Atribuir disciplinas", (r, done) => onAssignSubjects(asProfessor(r), done), ["coordinator"], (r) => !!r.professor_id],
      ],
      fields: [
        { k: "first_name", l: "Nome", req: true },
        { k: "email", l: "E-mail", t: "email", req: true },
        { k: "role", l: "Perfil", t: "select", o: [["coordinator", "Coordenador"], ["manager", "Gestor"]] },
        { k: "password", l: "Senha", t: "password", pw: true },
      ],
    },
    courses: {
      title: "Cursos",
      path: "courses",
      writeRoles: ["coordinator"],
      cols: [
        ["code", "Código"],
        ["display_name", "Curso"],
        ["period", "Período", (v) => (v ? `${v}º Semestre` : "—")],
        ["max_weekly_hours", "Carga semanal", (v, r) => `${fmtDuration(r.used_weekly_minutes || 0)} / ${v || 20} h`],
        ["allowed_slots_count", "Slots", (v) => (v ? `${v} definidos` : "Todos")],
        ["coordinator_name", "Coordenador"],
      ],
      extra: [
        ["Slots da turma", (c, done) => onEditCourseSlots(c, done), ["coordinator", "manager"]],
      ],
      fields: [
        { k: "name", l: "Nome do curso", req: true, ph: "Ex.: Sistemas de Informação" },
        { k: "period", l: "Período (semestre)", t: "number", req: true, def: 1 },
        { k: "code", l: "Código", req: true, ph: "Ex.: SI-1" },
        { k: "max_weekly_hours", l: "Limite de horas semanais (h)", t: "number", req: true, def: 20 },
        { k: "description", l: "Descrição", t: "textarea" },
        {
          k: "coordinator",
          l: "Coordenador responsável",
          t: "select",
          src: "users",
          filter: (u) => u.role === "coordinator",
          lab: (u) => u.first_name,
          only: ["manager"],
          nullable: true,
        },
      ],
    },
    subjects: {
      title: "Disciplinas",
      path: "subjects",
      writeRoles: ["coordinator"],
      cols: [
        ["code", "Código"],
        ["name", "Nome"],
        ["course_name", "Curso"],
        ["student_count", "Alunos"],
        ["weekly_lessons", "Aulas/sem"],
        ["min_consecutive", "Unidas (mín–máx)", (v, r) => `${v || 1}–${r.max_consecutive || "livre"}`],
        ["lesson_minutes", "Min/aula"],
      ],
      fields: [
        { k: "name", l: "Nome", req: true },
        { k: "nickname", l: "Apelido (opcional)", ph: "Ex.: EngReq" },
        { k: "code", l: "Código", req: true },
        {
          k: "course",
          l: "Curso",
          t: "select",
          src: "courses",
          lab: (c) => `${c.display_name || c.name} (${fmtDuration(c.used_weekly_minutes || 0)} / ${c.max_weekly_hours} h)`,
          req: true,
        },
        { k: "student_count", l: "Número de alunos previstos", t: "number", req: true, def: 30 },
        { k: "weekly_lessons", l: "Aulas por semana", t: "number", req: true, def: 2 },
        { k: "min_consecutive", l: "Mínimo de aulas unidas", t: "number", req: true, def: 1 },
        { k: "max_consecutive", l: "Máximo de aulas unidas (opcional)", t: "number", nullable: true, ph: "Em branco = sem limite" },
        { k: "lesson_minutes", l: "Duração da aula (min)", t: "number", req: true, def: 60 },
        { k: "preferred_days", l: "Dias preferidos (opcional)", t: "multi", o: DAYS.map((d, i) => [i, d]) },
      ],
    },
    professors: {
      title: "Professores",
      path: "professors",
      writeRoles: ["manager"],
      cols: [
        ["full_name", "Nome"],
        ["email", "E-mail"],
        ["max_weekly_hours", "Carga máx. (h)"],
        ["availability_count", "Horários disponíveis"],
      ],
      extra: [
        ["Disponibilidade", (p, done) => onShowAvailability(p, done), ["manager", "coordinator"]],
        ["Atribuir disciplinas", (p, done) => onAssignSubjects(p, done), ["coordinator"]],
      ],
      fields: [
        { k: "full_name", l: "Nome completo", req: true },
        { k: "nickname", l: "Apelido (opcional)", ph: "Ex.: Carol" },
        { k: "email", l: "E-mail", t: "email", req: true },
        { k: "password", l: "Senha inicial", t: "password", pw: true },
        { k: "institutional_id", l: "Identificador institucional" },
        { k: "max_weekly_hours", l: "Carga horária semanal máxima (h)", t: "number", req: true, def: 20 },
        { k: "subjects", l: "Disciplinas habilitadas", t: "multi", src: "subjects", lab: (s) => `${s.name} (${s.code})` },
      ],
    },
    slots: {
      title: "Horários (slots)",
      path: "slots",
      writeRoles: ["manager"],
      nosearch: true,
      cols: [
        ["weekday", "Dia", (v) => DAYS[v]],
        ["start", "Início", fmtTime],
        ["end", "Fim", fmtTime],
      ],
      fields: [
        { k: "weekday", l: "Dia da semana", t: "select", o: DAYS.map((d, i) => [i, d]), req: true },
        { k: "start", l: "Início", t: "time", req: true },
        { k: "end", l: "Fim", t: "time", req: true },
      ],
    },
    mysubjects: {
      title: "Minhas disciplinas",
      path: "subjects",
      writeRoles: [],
      mine: true,
      cols: [
        ["code", "Código"],
        ["name", "Nome"],
        ["course_name", "Curso"],
        ["student_count", "Alunos"],
        ["weekly_lessons", "Aulas/sem"],
        ["lesson_minutes", "Min/aula"],
      ],
      fields: [],
    },
  };
}

export const NAV_BY_ROLE = {
  manager: [
    ["dash", "Início"],
    ["reports", "Relatórios"],
    ["users", "Usuários"],
    ["slots", "Horários"],
  ],
  coordinator: [
    ["sec", "Coordenação"],
    ["dash", "Início"],
    ["alloc", "Alocação"],
    ["reports", "Relatórios"],
    ["courses", "Meus cursos"],
    ["subjects", "Disciplinas"],
    ["users", "Usuários"],
    ["sec", "Área do Professor"],
    ["avail", "Meu perfil"],
    ["mygrid", "Minha grade"],
    ["mysubjects", "Minhas disciplinas"],
  ],
  professor: [
    ["dash", "Início"],
    ["avail", "Meu perfil"],
    ["mygrid", "Minha grade"],
    ["subjects", "Minhas disciplinas"],
  ],
};
