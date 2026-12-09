# Grade Acadêmica — API + Front-end + Motor Híbrido (SA + Busca Tabu)
## Rodar
    pip install -r requirements.txt
    python manage.py migrate          # cria as tabelas e popula as contas nativas em banco novo
    python manage.py runserver        # abre http://127.0.0.1:8000/

Logins nativos (**32 contas**, senha padrão: `Demo@12345`):
- **1 Gestor:** `gestor@demo.com`
- **3 Coordenadores:** `coord@demo.com` (`SI` e `CC` — 1º e 2º semestres), `coord2@demo.com` (`ES` — 1º e 2º semestres) e `coord3@demo.com` (cenário de teste `EDS` — 2º, 4º e 6º semestres)
- **28 Professores:** `prof1@demo.com` até `prof18@demo.com` (base) + 10 docentes do cenário EDS (`eds.joao@demo.com`, `eds.maria@demo.com`, `eds.ina@demo.com`, `eds.diana@demo.com`, `eds.ana@demo.com`, `eds.sebastiao@demo.com`, `eds.mara@demo.com`, `eds.carolina@demo.com`, `eds.lucas@demo.com`, `eds.antonio@demo.com`)

Para restaurar ou sincronizar os dados nativos a qualquer momento: `python manage.py seed_demo` (use `--preserve-schedules` para manter grades já geradas).
Para criar o gestor real: `python manage.py shell` → `User.objects.create_user(username=e, email=e, password=..., role="manager")`
Para o passo a passo completo de ambiente e inicialização, consulte [minicia.md](minicia.md).

## Testes
    python manage.py test

## Produção
`DJANGO_DEBUG=0`, `DJANGO_SECRET_KEY` e `ALLOWED_HOSTS` obrigatórios (Postgres/HTTPS a configurar).

## Estrutura
- `config/` — Django (`settings.py`, `urls.py`)
- `core/` — API REST (`models.py`, `serializers.py`, `views.py`, `pagination.py`, `apps.py`, `migrations/` `0001`–`0009`, `management/commands/seed_demo.py`)
- `core/services/` — Regras de negócio (`schedule_service.py`, `professor_service.py`, `time_utils.py`)
- `core/solver/` — Motor Híbrido de Otimização (`HybridTimetableSolver`: `engine.py`, `constraints.py`, `evaluator.py`, `neighborhood.py`, `diagnostics.py`)
- `core/tests/` — Suíte automatizada (`test_api.py`, `test_services.py`, `test_solver_schedules.py`, `test_regressions.py`, `helpers.py`)
- `frontend/index.html` e `frontend/static/css/app.css` — Interface institucional responsiva
- `frontend/static/js/` — Núcleo modular (`app.js`, `api.js`, `crud.js`, `resources.js`, `ui.js`) e páginas em `pages/` (`dashboard.js`, `allocation.js`, `reports.js`, `availability.js`, `mygrid.js`)

## Decisões
- Desativar = `PATCH {is_active: false}`; excluir = `DELETE` (definitivo). Curso com disciplinas não pode ser excluído (`409`).
- Tela de **Alocação** integrada ao backend (`/api/schedules/generate/`, `/api/schedules/<id>/publish/`), permitindo gerar propostas por curso/turma ou para todos os cursos do coordenador usando **busca híbrida fixa (Simulated Annealing + Busca Tabu)** na interface (a API mantém suporte ao parâmetro `algorithm` com padrão `hybrid`, além de `sa` e `tabu`). A grade semanal exibe sempre **Segunda a Sábado**, separada por turma, com preenchimento total em estágios e alertas visuais por cor (`constraintLevel`): normal, **amarelo** (restrição fraca/preferência), **vermelho** (restrição forte negociável como disponibilidade ou carga máxima, **nunca** com choque físico simultâneo) e **Faltando professor** (apenas em impossibilidade física simultânea ou ausência de docente atribuído), além de impressão/PDF geral ou por turma.
- Tela de **Relatórios** (Gestor e Coordenador) com visão das grades publicadas ou de qualquer proposta, separada em grades gerais por curso/período, por turma e por professor (sempre Segunda a Sábado, com legenda de restrições e impressão/PDF de todas as grades ou por turma separadamente).
- Gestor cadastra coordenadores, professores (com apelido opcional) e horários (`slots`). Coordenador cadastra cursos/turmas (com período/semestre, **limite de horas semanais** `max_weekly_hours` — padrão 20h — e slots permitidos em `/api/courses/<id>/slots/`), disciplinas (com apelido opcional e mínimo/máximo de aulas unidas) e salas; tanto a interface quanto a API bloqueiam cadastro, edição, transferência ou reativação de disciplinas acima do limite semanal da turma (e impedem reduzir o limite abaixo da carga ativa já cadastrada). Coordenador e gestor também podem consultar/editar a disponibilidade de docentes (`/api/professors/<id>/availability/`) e o coordenador atribui disciplinas dos seus cursos (`/api/professors/<id>/subjects/`).
- A sala é volátil: a mesma turma pode mudar de sala de um dia para o outro, então nenhum perfil aloca sala na grade.
- "Restrições" = conflitos físicos de curso/professor (inclusive sobreposições e horários ocupados em grades publicadas de outros cursos — nunca relaxados e bloqueados com `409` na publicação) + limite semanal do curso (`Course.max_weekly_hours`) + slots permitidos por turma (`Course.allowed_slots`) + disponibilidade semanal (`Availability`) e carga máxima do professor (relaxáveis apenas no estágio de preenchimento forçado, destacados em vermelho) + aulas unidas mín/máx (`min_consecutive` / `max_consecutive`) + preferências suaves (dias preferidos, habilitação na disciplina, aulas geminadas/distribuição semanal, redução de janelas e balanceamento de carga, destacadas em amarelo quando flexibilizadas).
- Token DRF; permissões por perfil no servidor (`core/views.py`: `RolePerm` / `MgrOrCoord`).
