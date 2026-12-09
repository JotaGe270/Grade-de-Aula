# Guia de Inicialização (`minicia.md`) — Grade Acadêmica

Este documento lista todas as dependências, variáveis de ambiente e comandos necessários para configurar, popular, testar e executar o sistema **Grade Acadêmica** (API Django REST + Front-end integrado + Motor Híbrido SA & Busca Tabu).

---

## 1. Pré-requisitos do Sistema

- **Python**: `3.10+` (recomendado `3.12+`)
- **Banco de Dados**: `SQLite 3` (já incluído nativamente no Python; o arquivo `db.sqlite3` é criado automaticamente na raiz do projeto)
- **Front-end**: HTML5 / CSS3 / JavaScript Vanilla servidos diretamente pelo Django (não requer Node.js ou `npm`)

---

## 2. Dependências Python (`requirements.txt`)

As bibliotecas necessárias para rodar o projeto estão listadas no arquivo `requirements.txt`:

| Pacote | Versão Mínima | Finalidade |
| :--- | :--- | :--- |
| `Django` | `>= 5.0` | Framework web principal, ORM, autenticação e servidor de arquivos estáticos |
| `djangorestframework` | `>= 3.15` | Construção da API REST e autenticação via Token (`rest_framework.authtoken`) |

> **Dependências transitivas instaladas automaticamente pelo `pip`:** `asgiref` e `sqlparse`.

---

## 3. Passo a Passo: Instalação e Execução Rápida

### 3.1. Criar e ativar o ambiente virtual

**No macOS / Linux:**
```bash
python3 -m venv .venv
source .venv/bin/activate
```

**No Windows (PowerShell):**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 3.2. Instalar as dependências

Com o ambiente virtual ativado:
```bash
pip install -r requirements.txt
```
*(Ou, caso utilize o gerenciador `uv`: `uv pip install -r requirements.txt`)*

### 3.3. Executar as migrações do banco de dados

Cria/atualiza as tabelas necessárias no arquivo `db.sqlite3` (migrações `0001` a `0009`, incluindo período/semestre, slots permitidos e limite de horas semanais por curso/turma, apelidos de professores/disciplinas e regras de aulas unidas mín/máx) e popula as contas nativas em bancos novos:
```bash
python manage.py migrate
```

### 3.4. Restaurar / sincronizar os dados nativos manualmente

Se você atualizou um `db.sqlite3` já existente (por exemplo, após um `git pull` que trouxe novas migrações, limites semanais de cursos ou o cenário `EDS`) ou deseja restaurar o estado inicial das **32 contas nativas** (1 gestor, 3 coordenadores — `SI`/`CC`, `ES` e `EDS` — e 28 professores, removendo contas extras e propostas antigas):
```bash
python manage.py seed_demo
```
> Para ressincronizar contas, cursos, disciplinas, horários e disponibilidades **sem apagar propostas de grade já salvas**:
> ```bash
> python manage.py seed_demo --preserve-schedules
> ```
> Caso `DJANGO_DEBUG=0` esteja definido e mesmo assim deseje forçar a restauração:
> ```bash
> python manage.py seed_demo --force
> ```

### 3.5. Iniciar o servidor de desenvolvimento

```bash
python manage.py runserver
```
> **Nota:** Ao subir com `runserver`, o sistema verifica na inicialização (`CoreConfig.ready()`) se o banco está vazio (`not User.objects.exists()`); se estiver, executa as migrações (se necessário) e popula automaticamente as 32 contas nativas e os 9 cursos/turmas sem sobrescrever contas criadas manualmente em bancos já existentes.

O sistema estará disponível no navegador em:
- **URL:** `http://127.0.0.1:8000/`

Para rodar em outra porta (ex.: `8080`):
```bash
python manage.py runserver 8080
```

---

## 4. Credenciais Nativas de Acesso

Todas as **32 contas nativas** do sistema utilizam a senha padrão:
- **Senha:** `Demo@12345`

| Perfil | E-mail de Login | Nome | Descrição |
| :--- | :--- | :--- | :--- |
| **Gestor (1)** | `gestor@demo.com` | Gestor Demo | Cadastra coordenadores, professores e horários (`slots`); visualiza **Relatórios** |
| **Coordenadora (4 turmas)** | `coord@demo.com` | Coordenadora Demo | Coordena `SI` (`SI` com limite de 24h semanais, `SI-2` com 20h — 1º e 2º Semestres) e `CC` (`CC`, `CC-2` — 1º e 2º Semestres, 20h semanais); também possui perfil docente (`COORD-001`) |
| **Coordenador (2 turmas)** | `coord2@demo.com` | Roberto Almeida | Coordena `ES` (`ES`, `ES-2` — 1º e 2º Semestres, limite de 20h semanais) |
| **Coordenador EDS (3 turmas)** | `coord3@demo.com` | Coordenador EDS | Coordena o cenário de teste de Heurísticas/Metaheurísticas `EDS` (`EDS-2`, `EDS-4`, `EDS-6` — 2º, 4º e 6º Semestres, limite de 20h semanais, slots permitidos de segunda a sexta e aulas unidas mín/máx) |
| **Professores base (18)** | `prof1@demo.com` até `prof18@demo.com` | Carlos Silva .. Thiago Moreira (`DOC-001` a `DOC-018`) | Consultam a grade publicada e gerenciam sua disponibilidade semanal (`prof1`–`prof8` atuam em `SI`/`CC`; `prof9`–`prof18` atuam em `ES`) |
| **Professores EDS (10)** | `eds.joao@demo.com`, `eds.maria@demo.com`, `eds.ina@demo.com`, `eds.diana@demo.com`, `eds.ana@demo.com`, `eds.sebastiao@demo.com`, `eds.mara@demo.com`, `eds.carolina@demo.com`, `eds.lucas@demo.com`, `eds.antonio@demo.com` | João (`Jão`), Maria, Iná, Diana, Ana, Sebastião (`Tião`), Mara, Carolina (`Carol`), Lucas, Antônio João (`Antônio`) (`DOC-EDS-01` a `DOC-EDS-10`) | Docentes do cenário de teste `EDS` (2º, 4º e 6º Semestres, carga máx. 20h e disponibilidades específicas) |

### Criar um usuário Gestor manualmente (sem `seed_demo`)

Caso queira iniciar o banco limpo e criar apenas o gestor real:
```bash
python manage.py shell -c 'from core.models import User; User.objects.create_user(username="admin@instituicao.edu", email="admin@instituicao.edu", first_name="Gestor", password="SuaSenhaSegura123", role="manager")'
```

---

## 5. Outros Comandos Úteis do Sistema

| Comando | Descrição |
| :--- | :--- |
| `python manage.py test` | Executa a suíte modular de testes em `core/tests/` (46 testes: API, permissões, limite semanal de cursos, serviços, motor de otimização/classificação por cores e regressões) |
| `python manage.py seed_demo` | Restaura as 32 contas nativas, 9 turmas, disciplinas, slots e disponibilidades (limpando extras e propostas) |
| `python manage.py seed_demo --preserve-schedules` | Ressincroniza os dados nativos preservando as propostas de grade já salvas |
| `python manage.py makemigrations` | Gera novas migrações caso os modelos em `core/models.py` sejam alterados |
| `python manage.py migrate` | Aplica as migrações pendentes no banco de dados |
| `python manage.py flush` | Limpa todos os dados do banco `db.sqlite3` mantendo a estrutura de tabelas |
| `python manage.py shell` | Abre o console interativo do Django com os modelos carregados |

---

## 6. Variáveis de Ambiente (Produção)

Por padrão, o sistema roda em modo de desenvolvimento (`DJANGO_DEBUG=1`). Para execução em produção, defina as seguintes variáveis de ambiente antes de iniciar o servidor:

```bash
export DJANGO_DEBUG=0
export DJANGO_SECRET_KEY="sua-chave-secreta-forte-aqui"
export ALLOWED_HOSTS="seudominio.com,127.0.0.1,localhost"
```
