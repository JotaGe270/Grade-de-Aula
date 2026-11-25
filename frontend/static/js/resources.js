import { DAYS, ROLES, fmtTime } from "./ui.js";

export const asProfessor = (row) => ({
  ...row,
  id: row.professor_id,
  full_name: row.full_name || row.first_name,
  subjects: row.subjects || [],
});

export function buildResources({ onShowAvailability, onAssignSubjects }) {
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
        ["Disponibilidade", (r) => onShowAvailability(asProfessor(r)), ["manager"], (r) => !!r.professor_id],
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
        ["name", "Nome"],
        ["coordinator_name", "Coordenador"],
      ],
      fields: [
        { k: "name", l: "Nome", req: true },
        { k: "code", l: "Código", req: true },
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
        ["lesson_minutes", "Min/aula"],
      ],
      fields: [
        { k: "name", l: "Nome", req: true },
        { k: "code", l: "Código", req: true },
        { k: "course", l: "Curso", t: "select", src: "courses", lab: (c) => c.name, req: true },
        { k: "student_count", l: "Número de alunos previstos", t: "number", req: true, def: 30 },
        { k: "weekly_lessons", l: "Aulas por semana", t: "number", req: true, def: 1 },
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
        ["Disponibilidade", (p) => onShowAvailability(p), ["manager"]],
        ["Atribuir disciplinas", (p) => onAssignSubjects(p), ["coordinator"]],
      ],
      fields: [
        { k: "full_name", l: "Nome completo", req: true },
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
    ["users", "Usuários"],
    ["slots", "Horários"],
  ],
  coordinator: [
    ["sec", "Coordenação"],
    ["dash", "Início"],
    ["alloc", "Alocação"],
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
