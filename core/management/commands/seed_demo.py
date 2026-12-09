from datetime import time
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from core.models import *

DEMO_PASSWORD = "Demo@12345"  # senha padrão das contas nativas

EDS_PROF_EMAILS = (
    "eds.joao@demo.com",
    "eds.maria@demo.com",
    "eds.ina@demo.com",
    "eds.diana@demo.com",
    "eds.ana@demo.com",
    "eds.sebastiao@demo.com",
    "eds.mara@demo.com",
    "eds.carolina@demo.com",
    "eds.lucas@demo.com",
    "eds.antonio@demo.com",
)

NATIVE_EMAILS = (
    "gestor@demo.com",
    "coord@demo.com",
    "coord2@demo.com",
    "coord3@demo.com",
    *(f"prof{i}@demo.com" for i in range(1, 19)),
    *EDS_PROF_EMAILS,
)


def seed_native_data(preserve_schedules=False):
    # Remove quaisquer outras contas que não sejam as 32 contas nativas
    # (1 gestor, 3 coordenadores, 18 professores base + 10 professores do cenário EDS)
    User.objects.exclude(email__in=NATIVE_EMAILS).delete()
    Professor.objects.exclude(user__email__in=NATIVE_EMAILS).delete()

    def mk(email, name, role):
        u, created = User.objects.update_or_create(
            email=email,
            defaults=dict(username=email, first_name=name, role=role, is_active=True),
        )
        if created or not preserve_schedules or not u.has_usable_password():
            u.set_password(DEMO_PASSWORD)
            u.save()
        return u

    # 1 Conta de Gestor
    mk("gestor@demo.com", "Gestor Demo", "manager")

    # 3 Contas de Coordenador:
    # - coord@demo.com: SI (1º e 2º Semestre) e CC (1º e 2º Semestre)
    # - coord2@demo.com: ES (1º e 2º Semestre)
    # - coord3@demo.com: EDS (2º, 4º e 6º Semestre — cenário de teste de Heurísticas/Metaheurísticas)
    coord = mk("coord@demo.com", "Coordenadora Demo", "coordinator")
    coord2 = mk("coord2@demo.com", "Roberto Almeida", "coordinator")
    coord3 = mk("coord3@demo.com", "Coordenador EDS", "coordinator")

    # Coordenadora 1 também pode dar aulas (possui perfil Professor)
    coord_prof, _ = Professor.objects.update_or_create(
        user=coord,
        defaults=dict(institutional_id="COORD-001", max_weekly_hours=10, is_active=True),
    )

    # 18 Contas de Professor (prof1@demo.com .. prof18@demo.com)
    prof_specs = [
        ("prof1@demo.com", "Carlos Silva", 12),
        ("prof2@demo.com", "Ana Lima", 12),
        ("prof3@demo.com", "Bruno Costa", 12),
        ("prof4@demo.com", "Carla Souza", 12),
        ("prof5@demo.com", "Diego Martins", 12),
        ("prof6@demo.com", "Eduardo Rocha", 10),
        ("prof7@demo.com", "Fernanda Alves", 2),
        ("prof8@demo.com", "Gabriel Mendes", 12),
        ("prof9@demo.com", "Helena Castro", 12),
        ("prof10@demo.com", "Igor Ribeiro", 12),
        ("prof11@demo.com", "Juliana Freitas", 12),
        ("prof12@demo.com", "Lucas Barbosa", 12),
        ("prof13@demo.com", "Mariana Teixeira", 12),
        ("prof14@demo.com", "Nicolas Cardoso", 12),
        ("prof15@demo.com", "Olivia Nascimento", 12),
        ("prof16@demo.com", "Paulo Henrique", 12),
        ("prof17@demo.com", "Renata Gomes", 12),
        ("prof18@demo.com", "Thiago Moreira", 12),
    ]
    profs = []
    for idx, (email, name, max_h) in enumerate(prof_specs, start=1):
        u = mk(email, name, "professor")
        p, _ = Professor.objects.update_or_create(
            user=u,
            defaults=dict(institutional_id=f"DOC-{idx:03d}", max_weekly_hours=max_h, is_active=True),
        )
        profs.append(p)

    # Coordenadora 1 (coord@demo.com) responsável por SI e CC (1º e 2º Semestre)
    c_si, _ = Course.objects.update_or_create(
        code="SI",
        defaults=dict(name="Sistemas de Informação", period=1, coordinator=coord, max_weekly_hours=24, is_active=True),
    )
    Course.objects.update_or_create(
        code="SI-2",
        defaults=dict(name="Sistemas de Informação", period=2, coordinator=coord, max_weekly_hours=20, is_active=True),
    )
    c_cc, _ = Course.objects.update_or_create(
        code="CC",
        defaults=dict(name="Ciência da Computação", period=1, coordinator=coord, max_weekly_hours=20, is_active=True),
    )
    Course.objects.update_or_create(
        code="CC-2",
        defaults=dict(name="Ciência da Computação", period=2, coordinator=coord, max_weekly_hours=20, is_active=True),
    )

    # Coordenador 2 (coord2@demo.com) responsável por ES (1º e 2º Semestre)
    c_es, _ = Course.objects.update_or_create(
        code="ES",
        defaults=dict(name="Engenharia de Software", period=1, coordinator=coord2, max_weekly_hours=20, is_active=True),
    )
    Course.objects.update_or_create(
        code="ES-2",
        defaults=dict(name="Engenharia de Software", period=2, coordinator=coord2, max_weekly_hours=20, is_active=True),
    )

    si_subjects_spec = [
        ("BD1", "Banco de Dados", 2, [0, 2]),
        ("ES1", "Engenharia de Software", 2, [1, 3]),
        ("AED", "Algoritmos e Estruturas de Dados", 2, [0, 2]),
        ("RED", "Redes de Computadores", 2, [1, 3]),
        ("SO1", "Sistemas Operacionais", 2, [2, 4]),
        ("IA1", "Inteligência Artificial", 2, [0, 4]),
        ("WEB", "Desenvolvimento Web", 2, [1, 4]),
        ("SEG", "Segurança da Informação", 2, [2, 3]),
        ("ARQ", "Arquitetura de Computadores", 2, [0, 1]),
        ("MAT", "Matemática Discreta", 2, [3, 4]),
        ("TCC", "Trabalho de Conclusão de Curso", 2, [5]),
        ("EMP", "Empreendedorismo e Inovação", 2, [5]),
    ]

    cc_subjects_spec = [
        ("CC-BDA", "Banco de Dados Avançado", 2, [1, 2, 3]),
        ("CC-RAV", "Redes de Alta Velocidade", 2, [2, 3, 4, 5]),
        ("CC-TC", "Teoria da Computação", 2, [1, 3]),
        ("CC-LOG", "Lógica para Computação", 2, [3, 4, 5]),
        ("CC-GPS", "Gestão de Projetos de Software", 2, [4, 5]),
        ("CC-CMP", "Compiladores", 2, [0]),
        ("CC-CAL", "Cálculo Numérico", 2, [0]),
        ("CC-CG", "Computação Gráfica", 2, [2, 3]),
        ("CC-PIM", "Processamento de Imagens", 2, [2, 3]),
    ]

    es_subjects_spec = [
        ("ES-REQ", "Engenharia de Requisitos", 2, [0, 2]),
        ("ES-ARQ", "Arquitetura de Software", 2, [1, 3]),
        ("ES-PAD", "Padrões de Projeto", 2, [0, 3]),
        ("ES-TST", "Testes e Qualidade de Software", 2, [1, 4]),
        ("ES-DEV", "DevOps e Integração Contínua", 2, [2, 4]),
        ("ES-AGE", "Metodologias Ágeis", 2, [0, 4]),
        ("ES-MIC", "Microsserviços e Sistemas Distribuídos", 2, [1, 2]),
        ("ES-MOB", "Desenvolvimento Mobile", 2, [2, 3]),
        ("ES-CLD", "Computação em Nuvem", 2, [3, 4]),
        ("ES-IHC", "Interação Humano-Computador", 2, [4, 5]),
    ]

    subj_map = {}
    for course_obj, spec_list, std_cnt in (
        (c_si, si_subjects_spec, 35),
        (c_cc, cc_subjects_spec, 30),
        (c_es, es_subjects_spec, 35),
    ):
        for code, name, lessons, pref_days in spec_list:
            s, _ = Subject.objects.update_or_create(
                code=code,
                defaults=dict(
                    name=name,
                    course=course_obj,
                    weekly_lessons=lessons,
                    lesson_minutes=60,
                    student_count=std_cnt,
                    preferred_days=pref_days,
                    is_active=True,
                ),
            )
            subj_map[code] = s

    # Coordenadora 1 leciona CC-GPS (Gestão de Projetos de Software)
    coord_prof.subjects.set([subj_map["CC-GPS"]])

    prof_subjects = [
        ["BD1", "TCC", "CC-BDA"],          # Prof 1 (Carlos Silva - SI e CC)
        ["ES1", "WEB", "BD1"],             # Prof 2 (Ana Lima - SI)
        ["RED", "SO1", "ARQ", "CC-RAV"],   # Prof 3 (Bruno Costa - SI e CC)
        ["IA1", "SEG", "AED"],             # Prof 4 (Carla Souza - SI)
        ["ARQ", "MAT", "EMP"],             # Prof 5 (Diego Martins - SI)
        ["CC-CMP", "CC-CAL"],              # Prof 6 (Eduardo Rocha - CC: gargalo de horário único)
        ["CC-CG", "CC-PIM"],               # Prof 7 (Fernanda Alves - CC: gargalo de carga máxima 2h)
        ["CC-TC", "CC-LOG"],               # Prof 8 (Gabriel Mendes - CC)
        ["ES-REQ", "ES-IHC"],              # Prof 9 (Helena Castro - ES)
        ["ES-ARQ", "ES-PAD"],              # Prof 10 (Igor Ribeiro - ES)
        ["ES-TST"],                        # Prof 11 (Juliana Freitas - ES)
        ["ES-DEV"],                        # Prof 12 (Lucas Barbosa - ES)
        ["ES-AGE"],                        # Prof 13 (Mariana Teixeira - ES)
        ["ES-MIC"],                        # Prof 14 (Nicolas Cardoso - ES)
        ["ES-MOB"],                        # Prof 15 (Olivia Nascimento - ES)
        ["ES-CLD"],                        # Prof 16 (Paulo Henrique - ES)
        ["ES-TST", "ES-AGE"],              # Prof 17 (Renata Gomes - ES)
        ["ES-DEV", "ES-CLD"],              # Prof 18 (Thiago Moreira - ES)
    ]
    for prof, codes in zip(profs, prof_subjects):
        prof.subjects.set([subj_map[c_code] for c_code in codes])

    # 60 min (1 hora exata por aula): 08:00–09:00, 09:00–10:00, 10:00–11:00, 11:00–12:00
    if not preserve_schedules:
        Slot.objects.all().delete()
    times = (
        (time(8, 0), time(9, 0)),
        (time(9, 0), time(10, 0)),
        (time(10, 0), time(11, 0)),
        (time(11, 0), time(12, 0)),
    )
    days = [
        [Slot.objects.update_or_create(weekday=d, start=a, end=b, defaults=dict(is_active=True))[0] for a, b in times]
        for d in range(6)
    ]

    all_profs = profs + [coord_prof]
    Availability.objects.filter(professor__in=all_profs).delete()

    common_base = {(d, t) for d in range(4) for t in (0, 1, 2)}
    prof_patterns = [
        common_base | {(0, 3), (2, 3), (4, 0), (4, 1), (5, 0), (5, 1)},  # Prof 1
        common_base | {(1, 3), (3, 3), (4, 0), (4, 2), (5, 0), (5, 1)},  # Prof 2
        common_base | {(0, 3), (1, 3), (4, 1), (4, 2), (4, 3), (5, 2), (5, 3)},  # Prof 3
        common_base | {(2, 3), (3, 3), (4, 0), (4, 1), (4, 3), (5, 0), (5, 1)},  # Prof 4
        common_base | {(0, 3), (3, 3), (4, 1), (4, 2), (4, 3), (5, 2), (5, 3)},  # Prof 5
        {(0, 0), (0, 1), (5, 0), (5, 1)},                                          # Prof 6 (Eduardo)
        {(2, 0), (2, 1), (2, 2), (3, 0), (3, 1), (3, 2)},                          # Prof 7 (Fernanda)
        {(0, 0), (0, 1), (1, 0), (1, 1), (1, 2), (1, 3), (2, 0), (2, 1), (3, 2), (3, 3), (4, 0), (4, 1), (4, 2), (4, 3), (5, 0), (5, 1)},  # Prof 8 (Gabriel)
        common_base | {(0, 3), (2, 3), (4, 0), (4, 1), (5, 0), (5, 1)},            # Prof 9 (Helena)
        common_base | {(1, 3), (3, 3), (4, 2), (4, 3)},                            # Prof 10 (Igor)
        common_base | {(1, 3), (4, 0), (4, 1), (4, 2)},                            # Prof 11 (Juliana)
        common_base | {(2, 3), (4, 1), (4, 2), (4, 3)},                            # Prof 12 (Lucas)
        common_base | {(0, 3), (4, 0), (4, 1), (4, 2)},                            # Prof 13 (Mariana)
        common_base | {(1, 3), (2, 3), (3, 3)},                                    # Prof 14 (Nicolas)
        common_base | {(2, 3), (3, 3), (4, 0), (4, 1)},                            # Prof 15 (Olivia)
        common_base | {(3, 3), (4, 0), (4, 1), (4, 2), (4, 3)},                    # Prof 16 (Paulo)
        common_base | {(1, 3), (4, 0), (4, 1), (5, 0), (5, 1)},                    # Prof 17 (Renata)
        common_base | {(2, 3), (3, 3), (4, 2), (4, 3), (5, 2), (5, 3)},            # Prof 18 (Thiago)
        {(5, 0), (5, 1)},                                                          # Coordenadora 1
    ]

    avail_objs = []
    for prof, coords in zip(all_profs, prof_patterns):
        for d, t in sorted(coords):
            avail_objs.append(Availability(professor=prof, slot=days[d][t]))

    Availability.objects.bulk_create(avail_objs)

    # ---- Cenário de Teste de Heurísticas e Metaheurísticas (EDS — 2º, 4º e 6º períodos) ----
    weekday_slots = [days[d][t] for d in range(5) for t in range(4)]

    c_eds2, _ = Course.objects.update_or_create(
        code="EDS-2",
        defaults=dict(name="EDS", period=2, coordinator=coord3, max_weekly_hours=20, is_active=True),
    )
    c_eds4, _ = Course.objects.update_or_create(
        code="EDS-4",
        defaults=dict(name="EDS", period=4, coordinator=coord3, max_weekly_hours=20, is_active=True),
    )
    c_eds6, _ = Course.objects.update_or_create(
        code="EDS-6",
        defaults=dict(name="EDS", period=6, coordinator=coord3, max_weekly_hours=20, is_active=True),
    )
    for c_eds in (c_eds2, c_eds4, c_eds6):
        c_eds.allowed_slots.set(weekday_slots)

    eds_prof_specs = [
        ("joao", "eds.joao@demo.com", "João", "Jão", {(d, t) for d in (0, 1, 2) for t in range(4)}),
        ("maria", "eds.maria@demo.com", "Maria", "Maria", {(1, t) for t in range(4)}),
        ("ina", "eds.ina@demo.com", "Iná", "Iná", {(2, t) for t in range(4)}),
        ("diana", "eds.diana@demo.com", "Diana", "Diana", {(3, t) for t in range(4)}),
        ("ana", "eds.ana@demo.com", "Ana", "Ana", {(4, t) for t in range(4)}),
        ("sebastiao", "eds.sebastiao@demo.com", "Sebastião", "Tião", {(4, t) for t in range(4)}),
        ("mara", "eds.mara@demo.com", "Mara", "Mara", {(d, t) for d in range(5) for t in range(4)}),
        ("carolina", "eds.carolina@demo.com", "Carolina", "Carol", {(d, t) for d in range(5) for t in range(4)}),
        ("lucas", "eds.lucas@demo.com", "Lucas", "Lucas", {(d, t) for d in range(5) for t in range(4)}),
        ("antonio", "eds.antonio@demo.com", "Antônio João", "Antônio", {(d, t) for d in range(5) for t in range(4)}),
    ]
    eds_profs = {}
    for idx, (key, email, name, nick, _) in enumerate(eds_prof_specs, start=1):
        u = mk(email, name, "professor")
        p, _ = Professor.objects.update_or_create(
            user=u,
            defaults=dict(
                nickname=nick,
                institutional_id=f"DOC-EDS-{idx:02d}",
                max_weekly_hours=20,
                is_active=True,
            ),
        )
        eds_profs[key] = p

    eds_alloc_specs = [
        # Segundo período de EDS (20 aulas)
        (c_eds2, "EDS2-ALG", "Álgebra Linear", "Algebra", "joao", 4, 2, 4),
        (c_eds2, "EDS2-APMA", "Atividades Práticas MA", "AptaMA", "maria", 4, 2, 4),
        (c_eds2, "EDS2-FIS", "Física Experimental", "Física", "ina", 4, 2, 4),
        (c_eds2, "EDS2-ING", "Inglês", "Inglês", "diana", 4, 2, 4),
        (c_eds2, "EDS2-LPI", "Linguagem de Programação I", "LPI", "ana", 2, 2, 2),
        (c_eds2, "EDS2-PE", "Probabilidade e Estatística", "PE", "sebastiao", 2, 2, 2),
        # Quarto período de EDS (20 aulas)
        (c_eds4, "EDS4-APDH", "Atividades Práticas DH", "AptaDH", "mara", 4, 2, 4),
        (c_eds4, "EDS4-CAED", "Complexidade de Algoritmos", "CAED", "carolina", 4, 2, 4),
        (c_eds4, "EDS4-DSWEB", "Desenvolvimento de Software - WEB", "DSWeb", "lucas", 4, 2, 4),
        (c_eds4, "EDS4-ENGREQ", "Engenharia de Requisitos", "EngReq", "antonio", 4, 2, 2),
        (c_eds4, "EDS4-GBD", "Gerenciamento de Banco de Dados", "GBD", "lucas", 2, 2, 2),
        (c_eds4, "EDS4-SO", "Sistemas Operacionais", "SO", "carolina", 2, 2, 4),
        # Sexto período de EDS (20 aulas)
        (c_eds6, "EDS6-MICRO", "Arquitetura de Microsserviços", "Micro", "lucas", 4, 2, 4),
        (c_eds6, "EDS6-EPF", "Elaboração de Projeto Final", "EPF", "carolina", 4, 2, 4),
        (c_eds6, "EDS6-GP", "Gerenciamento de Projetos", "GP", "mara", 2, 2, 2),
        (c_eds6, "EDS6-LPD", "Laboratório de Programação e Desenvolvimento", "LPD", "antonio", 4, 2, 4),
        (c_eds6, "EDS6-DEVOPS", "Melhores Práticas de DevOps", "DevOps", "mara", 2, 2, 2),
        (c_eds6, "EDS6-TMS", "Teste e Manutenção de Software", "TMS", "carolina", 2, 2, 2),
        (c_eds6, "EDS6-ALG", "Álgebra Linear", "Algebra", "mara", 2, 2, 2),
    ]
    eds_subjects_by_prof = {key: [] for key in eds_profs}
    for course_obj, code, name, nick, prof_key, lessons, min_c, max_c in eds_alloc_specs:
        s, _ = Subject.objects.update_or_create(
            code=code,
            defaults=dict(
                name=name,
                nickname=nick,
                course=course_obj,
                weekly_lessons=lessons,
                min_consecutive=min_c,
                max_consecutive=max_c,
                lesson_minutes=60,
                student_count=35,
                preferred_days=[],
                is_active=True,
            ),
        )
        eds_subjects_by_prof[prof_key].append(s)

    for prof_key, subjs in eds_subjects_by_prof.items():
        eds_profs[prof_key].subjects.set(subjs)

    Availability.objects.filter(professor__in=eds_profs.values()).delete()
    eds_avail_objs = []
    for key, _, _, _, coords in eds_prof_specs:
        prof = eds_profs[key]
        for d, t in sorted(coords):
            eds_avail_objs.append(Availability(professor=prof, slot=days[d][t]))
    Availability.objects.bulk_create(eds_avail_objs)

    if not preserve_schedules:
        ScheduleProposal.objects.all().delete()


class Command(BaseCommand):
    help = (
        "Garante os dados nativos do sistema: 1 gestor, 3 coordenadores (SI+CC, ES e EDS 2º/4º/6º) "
        "e 28 professores (18 base + 10 cenário EDS) com horários e disponibilidades."
    )

    def add_arguments(self, p):
        p.add_argument("--force", action="store_true")
        p.add_argument("--preserve-schedules", action="store_true")

    def handle(self, *a, **o):
        if not settings.DEBUG and not o["force"]:
            raise CommandError("Recusado fora de desenvolvimento.")

        seed_native_data(preserve_schedules=bool(o.get("preserve_schedules")))

        self.stdout.write(
            f"OK. Contas nativas prontas: 1 gestor, 3 coordenadores (SI+CC, ES e EDS) e 28 professores (18 base + 10 EDS).\n"
            f"Logins: gestor@demo.com / coord@demo.com / coord2@demo.com / coord3@demo.com / prof1..18@demo.com / eds.*@demo.com — senha {DEMO_PASSWORD}"
        )
