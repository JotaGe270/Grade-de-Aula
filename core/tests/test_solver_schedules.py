from datetime import time
from rest_framework.test import APITestCase
from core.models import *


from .helpers import mkuser


class HybridSolverAndScheduleTests(APITestCase):
    def setUp(self):
        self.mgr = mkuser("mgr_s@x.com", "manager", "Gestor")
        self.co = mkuser("co_s@x.com", "coordinator", "Coordenador")
        self.course = Course.objects.create(name="Engenharia de Computação", code="EC", coordinator=self.co)

        # Create 10 slots across 5 days (2 per day, 60 min each)
        self.slots = []
        for day in range(5):
            self.slots.append(Slot.objects.create(weekday=day, start=time(8, 0), end=time(9, 0)))
            self.slots.append(Slot.objects.create(weekday=day, start=time(9, 0), end=time(10, 0)))

        # Create 3 professors
        self.p1_user = mkuser("p1@x.com", "professor", "Prof Alfa")
        self.p2_user = mkuser("p2@x.com", "professor", "Prof Beta")
        self.p3_user = mkuser("p3@x.com", "professor", "Prof Gama")
        self.p1 = Professor.objects.create(user=self.p1_user, max_weekly_hours=10)
        self.p2 = Professor.objects.create(user=self.p2_user, max_weekly_hours=10)
        self.p3 = Professor.objects.create(user=self.p3_user, max_weekly_hours=10)

    def as_(self, u):
        self.client.force_authenticate(u)

    def test_hybrid_sa_and_tabu_modes_via_api(self):
        s1 = Subject.objects.create(name="Algoritmos", code="ALG", course=self.course, weekly_lessons=3, preferred_days=[0, 2, 4])
        s2 = Subject.objects.create(name="Estrutura de Dados", code="ED", course=self.course, weekly_lessons=3, preferred_days=[1, 3])
        s3 = Subject.objects.create(name="Redes", code="RED", course=self.course, weekly_lessons=2)

        self.p1.subjects.add(s1)
        self.p2.subjects.add(s2)
        self.p3.subjects.add(s3)

        # Give availability to professors
        for sl in self.slots[:6]:
            Availability.objects.create(professor=self.p1, slot=sl)
        for sl in self.slots[2:8]:
            Availability.objects.create(professor=self.p2, slot=sl)
        for sl in self.slots[4:]:
            Availability.objects.create(professor=self.p3, slot=sl)

        self.as_(self.co)
        for algo in ("hybrid", "sa", "tabu"):
            r = self.client.post("/api/schedules/generate/", {"algorithm": algo, "seed": 42}, format="json")
            self.assertEqual(r.status_code, 201, r.data)
            data = r.data
            self.assertEqual(data["algorithm"], algo)
            self.assertEqual(data["total"], 8)
            self.assertEqual(len(data["alloc"]), 8)
            self.assertEqual(len(data["pending"]), 0)
            self.assertEqual(data["metrics"]["hard_conflicts"], 0)

            # Verify every allocated lesson respects professor availability and has no course/prof slot clash
            used_course_slots = set()
            used_prof_slots = set()
            for item in data["alloc"]:
                pid = item["professorId"]
                sid = item["slotId"]
                self.assertTrue(Availability.objects.filter(professor_id=pid, slot_id=sid).exists())
                self.assertNotIn((item["course"], sid), used_course_slots)
                self.assertNotIn((pid, sid), used_prof_slots)
                used_course_slots.add((item["course"], sid))
                used_prof_slots.add((pid, sid))

    def test_solver_escapes_local_minimum_and_optimizes_soft_constraints(self):
        from core.solver import HybridTimetableSolver

        # Scenario where initial placement with suboptimal soft constraints is refined by SA + Tabu Search
        slots_data = [
            {"id": i + 1, "weekday": i // 2, "start": f"0{8 + (i % 2)}:00:00", "end": f"0{9 + (i % 2)}:00:00", "duration_mins": 60}
            for i in range(8)
        ]
        subjects_data = [
            {"id": 1, "name": "Cálculo", "code": "CALC", "course_id": 1, "course_name": "EC", "weekly_lessons": 2, "preferred_days": [1, 3], "qualified_prof_ids": [1]},
            {"id": 2, "name": "Física", "code": "FIS", "course_id": 1, "course_name": "EC", "weekly_lessons": 2, "preferred_days": [0, 2], "qualified_prof_ids": [2]},
            {"id": 3, "name": "Química", "code": "QUI", "course_id": 1, "course_name": "EC", "weekly_lessons": 2, "preferred_days": [0, 1], "qualified_prof_ids": [1, 2]},
        ]
        profs_data = [
            {"id": 1, "full_name": "Prof 1", "max_weekly_mins": 240, "available_slot_ids": {1, 2, 3, 4, 5, 6, 7, 8}},
            {"id": 2, "full_name": "Prof 2", "max_weekly_mins": 240, "available_slot_ids": {1, 2, 3, 4, 5, 6, 7, 8}},
        ]

        solver = HybridTimetableSolver(slots_data, subjects_data, profs_data, mode="hybrid", seed=7)
        # Force an unoptimized starting state (all on wrong days, split professors, and unassigned)
        bad_initial = [(2, 1), (1, 2), (1, 3), (2, 4), None, None]
        bad_cost = solver.cost(bad_initial)

        sa_state, sa_cost, _ = solver.run_simulated_annealing(bad_initial, use_tabu_memory=True)
        ts_state, ts_cost, _ = solver.run_tabu_search(sa_state)

        self.assertLess(sa_cost, bad_cost)
        self.assertLessEqual(ts_cost, sa_cost)
        eval_res = solver.evaluate_detailed(ts_state)
        self.assertEqual(eval_res["unassigned"], 0)
        self.assertEqual(eval_res["course_conflicts"], 0)
        self.assertEqual(eval_res["prof_conflicts"], 0)

    def test_respects_max_weekly_hours_and_reports_pending_reason(self):
        # Professor has only 1h max_weekly_hours, but subject requires 3 lessons of 1h each
        self.p1.max_weekly_hours = 1
        self.p1.save()
        Availability.objects.create(professor=self.p1, slot=self.slots[0])
        Availability.objects.create(professor=self.p1, slot=self.slots[1])
        Availability.objects.create(professor=self.p1, slot=self.slots[2])

        ia = Subject.objects.create(name="IA", code="IA", course=self.course, weekly_lessons=3)
        self.p1.subjects.add(ia)

        self.as_(self.co)
        r = self.client.post("/api/schedules/generate/", {"algorithm": "hybrid", "seed": 1}, format="json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(len(r.data["alloc"]), 1)
        self.assertEqual(len(r.data["pending"]), 1)
        self.assertEqual(r.data["pending"][0]["missing"], 2)
        self.assertIn("Carga horária semanal máxima", r.data["pending"][0]["reason"])

    def test_publish_archives_previous_and_professor_views_published_grid(self):
        s1 = Subject.objects.create(name="BD", code="BD", course=self.course, weekly_lessons=2)
        self.p1.subjects.add(s1)
        Availability.objects.create(professor=self.p1, slot=self.slots[0])
        Availability.objects.create(professor=self.p1, slot=self.slots[2])

        self.as_(self.co)
        p1_res = self.client.post("/api/schedules/generate/", {"algorithm": "hybrid"}, format="json")
        p2_res = self.client.post("/api/schedules/generate/", {"algorithm": "tabu"}, format="json")
        id1, id2 = p1_res.data["id"], p2_res.data["id"]

        # Professor sees nothing before publication
        self.as_(self.p1_user)
        self.assertEqual(self.client.get("/api/schedules/").data, [])
        self.assertEqual(self.client.post("/api/schedules/generate/", {}).status_code, 403)

        # Coordinator publishes first proposal, then second proposal
        self.as_(self.co)
        self.assertEqual(self.client.post(f"/api/schedules/{id1}/publish/").data["status"], "published")
        self.assertEqual(self.client.post(f"/api/schedules/{id2}/publish/").data["status"], "published")

        # First proposal must now be archived
        self.assertEqual(ScheduleProposal.objects.get(pk=id1).status, "archived")
        self.assertEqual(ScheduleProposal.objects.get(pk=id2).status, "published")

        # Professor now sees only the published proposal
        self.as_(self.p1_user)
        prof_schedules = self.client.get("/api/schedules/").data
        self.assertEqual(len(prof_schedules), 1)
        self.assertEqual(prof_schedules[0]["id"], id2)
        self.assertEqual(len(prof_schedules[0]["alloc"]), 2)

    def test_five_professors_similar_availability_fills_full_grid(self):
        from django.core.management import call_command
        from collections import Counter

        Subject.objects.all().delete()
        Course.objects.all().delete()
        Professor.objects.all().delete()
        Slot.objects.all().delete()
        call_command("seed_demo", force=True)
        coord = User.objects.get(email="coord@demo.com")
        self.as_(coord)

        # 1. Testar curso SI isolado: 20/20 aulas alocadas (100% da grade cheia) e publicar
        c_si = Course.objects.get(code="SI")
        c_cc = Course.objects.get(code="CC")
        r_si = self.client.post("/api/schedules/generate/", {"algorithm": "hybrid", "course_id": c_si.id, "seed": 42}, format="json")
        self.assertEqual(r_si.status_code, 201, r_si.data)
        self.assertEqual(r_si.data["course"], c_si.id)
        self.assertEqual(r_si.data["total"], 24)
        self.assertEqual(len(r_si.data["alloc"]), 24)
        self.assertEqual(len(r_si.data["pending"]), 0)
        self.assertEqual(r_si.data["metrics"]["hard_conflicts"], 0)
        self.assertEqual(r_si.data["metrics"]["split_subject_days"], 0)
        self.assertEqual(r_si.data["metrics"]["non_consecutive_lessons"], 0)

        counts = Counter(a["professorId"] for a in r_si.data["alloc"])
        self.assertEqual(len(counts), 5)
        for pid, count in counts.items():
            self.assertGreaterEqual(count, 2)

        # Publicar grade de SI
        pub_si = self.client.post(f"/api/schedules/{r_si.data['id']}/publish/")
        self.assertEqual(pub_si.data["status"], "published")

        # 2. Gerar grade do curso CC (respeitando horários já ocupados pelos professores na grade publicada de SI
        # e alocando também a Coordenadora que dá aula em CC-GPS)
        r_cc = self.client.post("/api/schedules/generate/", {"algorithm": "hybrid", "course_id": c_cc.id, "seed": 42}, format="json")
        self.assertEqual(r_cc.status_code, 201, r_cc.data)
        self.assertEqual(r_cc.data["course"], c_cc.id)
        self.assertEqual(r_cc.data["total"], 18)
        self.assertEqual(len(r_cc.data["alloc"]), 14)
        self.assertEqual(len(r_cc.data["pending"]), 2)
        for p_item in r_cc.data["pending"]:
            self.assertTrue(p_item.get("professor"))
            self.assertTrue(p_item.get("suggestion"))
        self.assertEqual(r_cc.data["metrics"]["hard_conflicts"], 0)
        self.assertEqual(r_cc.data["metrics"]["split_subject_days"], 0)
        self.assertEqual(r_cc.data["metrics"]["non_consecutive_lessons"], 0)

        # Verificar que a Coordenadora também foi alocada como docente em CC
        coord_prof = Professor.objects.get(user=coord)
        coord_lessons = [a for a in r_cc.data["alloc"] if a["professorId"] == coord_prof.id]
        self.assertEqual(len(coord_lessons), 2)

        # Publicar grade de CC e garantir que a grade publicada de SI NÃO foi arquivada (ambos os cursos publicados!)
        pub_cc = self.client.post(f"/api/schedules/{r_cc.data['id']}/publish/")
        self.assertEqual(pub_cc.data["status"], "published")
        self.assertEqual(ScheduleProposal.objects.get(pk=r_si.data["id"]).status, "published")
        self.assertEqual(ScheduleProposal.objects.get(pk=r_cc.data["id"]).status, "published")

        # Verificar que nenhum professor tem choque de horário entre as grades publicadas de SI e CC
        si_prof_slots = {(a["professorId"], a["slotId"]) for a in r_si.data["alloc"]}
        cc_prof_slots = {(a["professorId"], a["slotId"]) for a in r_cc.data["alloc"]}
        self.assertEqual(len(si_prof_slots & cc_prof_slots), 0)

    def test_five_courses_two_classes_each_staggered_professor_a(self):
        """
        5 cursos diferentes x 2 turmas por curso = 10 grades horárias (120 aulas semanais).
        Professor A leciona em 4 grades escalonadas:
          - Metaheurística na Turma A do Curso X (X-A)
          - Metaheurística na Turma B do Curso X (X-B)
          - Banco de Dados na Turma B do Curso Y (Y-B)
          - Python na Turma A do Curso Z (Z-A)
        E os demais professores (B..J) também lecionam de forma escalonada entre os 5 cursos.
        Testa tanto a geração global simultânea quanto a geração/publicação sequencial turma a turma.
        """
        ScheduleProposal.objects.all().delete()
        Availability.objects.all().delete()
        Subject.objects.all().delete()
        Course.objects.all().delete()
        Professor.objects.all().delete()
        Slot.objects.all().delete()

        times = [
            (time(8, 0), time(9, 0)),
            (time(9, 0), time(10, 0)),
            (time(10, 0), time(11, 0)),
            (time(11, 0), time(12, 0)),
        ]
        slots_by_day = {}
        all_slots = []
        for d in range(5):
            slots_by_day[d] = []
            for s_t, e_t in times:
                sl = Slot.objects.create(weekday=d, start=s_t, end=e_t, is_active=True)
                slots_by_day[d].append(sl)
                all_slots.append(sl)

        course_defs = [
            ("X", "Ciência da Computação"),
            ("Y", "Sistemas de Informação"),
            ("Z", "Engenharia de Software"),
            ("W", "Ciência de Dados"),
            ("V", "Inteligência Artificial"),
        ]
        turmas = {}
        for c_code, c_name in course_defs:
            for t in ("A", "B"):
                k = f"{c_code}-{t}"
                turmas[k] = Course.objects.create(
                    code=k,
                    name=f"Curso {c_code} ({c_name}) - Turma {t}",
                    coordinator=self.co,
                    is_active=True,
                )

        profs = {}
        for p_code in ["A", "B", "C", "D", "E", "F", "G", "H", "I", "J"]:
            u = mkuser(f"prof_{p_code.lower()}_esc@x.com", "professor", f"Professor {p_code}")
            profs[p_code] = Professor.objects.create(
                user=u, institutional_id=f"DOC-{p_code}", max_weekly_hours=14, is_active=True
            )

        grid_spec = {
            "X-A": [
                ("X-A-MET", "Metaheurística", "A", [0, 1]),
                ("X-A-BD",  "Banco de Dados", "B", [0, 2]),
                ("X-A-PY",  "Python", "C", [1, 3]),
                ("X-A-IA",  "Inteligência Artificial", "D", [2, 4]),
                ("X-A-RED", "Redes de Computadores", "E", [3, 4]),
                ("X-A-ES",  "Engenharia de Software", "F", [0, 4]),
            ],
            "X-B": [
                ("X-B-MET", "Metaheurística", "A", [0, 1]),
                ("X-B-BD",  "Banco de Dados", "B", [1, 3]),
                ("X-B-PY",  "Python", "D", [0, 2]),
                ("X-B-IA",  "Inteligência Artificial", "E", [1, 4]),
                ("X-B-RED", "Redes de Computadores", "G", [2, 3]),
                ("X-B-ES",  "Engenharia de Software", "H", [3, 4]),
            ],
            "Y-A": [
                ("Y-A-BD",  "Banco de Dados", "B", [2, 4]),
                ("Y-A-MET", "Metaheurística", "C", [0, 2]),
                ("Y-A-SO",  "Sistemas Operacionais", "F", [1, 3]),
                ("Y-A-WEB", "Desenvolvimento Web", "G", [0, 4]),
                ("Y-A-SEG", "Segurança da Informação", "I", [1, 2]),
                ("Y-A-MAT", "Matemática Discreta", "J", [3, 4]),
            ],
            "Y-B": [
                ("Y-B-BD",  "Banco de Dados", "A", [1, 2]),
                ("Y-B-MET", "Metaheurística", "C", [2, 4]),
                ("Y-B-SO",  "Sistemas Operacionais", "F", [0, 2]),
                ("Y-B-WEB", "Desenvolvimento Web", "H", [1, 3]),
                ("Y-B-SEG", "Segurança da Informação", "I", [0, 3]),
                ("Y-B-MAT", "Matemática Discreta", "J", [2, 4]),
            ],
            "Z-A": [
                ("Z-A-PY",  "Python", "A", [2, 3]),
                ("Z-A-BD",  "Banco de Dados", "D", [1, 3]),
                ("Z-A-ES",  "Engenharia de Software", "E", [0, 2]),
                ("Z-A-ARQ", "Arquitetura de Software", "G", [1, 4]),
                ("Z-A-QA",  "Qualidade de Software", "H", [0, 2]),
                ("Z-A-DEV", "DevOps", "I", [3, 4]),
            ],
            "Z-B": [
                ("Z-B-PY",  "Python", "C", [1, 4]),
                ("Z-B-BD",  "Banco de Dados", "D", [3, 4]),
                ("Z-B-ES",  "Engenharia de Software", "F", [2, 4]),
                ("Z-B-ARQ", "Arquitetura de Software", "G", [0, 3]),
                ("Z-B-QA",  "Qualidade de Software", "I", [0, 4]),
                ("Z-B-DEV", "DevOps", "J", [1, 2]),
            ],
            "W-A": [
                ("W-A-EST", "Estatística", "B", [3, 4]),
                ("W-A-ML",  "Machine Learning", "E", [2, 3]),
                ("W-A-BIG", "Big Data", "F", [1, 4]),
                ("W-A-MIN", "Mineração de Dados", "H", [0, 4]),
                ("W-A-VIS", "Visualização de Dados", "I", [2, 3]),
                ("W-A-ETL", "Engenharia de Dados", "J", [0, 1]),
            ],
            "W-B": [
                ("W-B-EST", "Estatística", "C", [0, 3]),
                ("W-B-ML",  "Machine Learning", "D", [0, 4]),
                ("W-B-BIG", "Big Data", "G", [1, 2]),
                ("W-B-MIN", "Mineração de Dados", "H", [2, 3]),
                ("W-B-VIS", "Visualização de Dados", "I", [1, 4]),
                ("W-B-ETL", "Engenharia de Dados", "J", [0, 3]),
            ],
            "V-A": [
                ("V-A-DL",  "Deep Learning", "B", [0, 1]),
                ("V-A-NLP", "Processamento de Linguagem Natural", "D", [1, 2]),
                ("V-A-ROB", "Robótica", "E", [0, 3]),
                ("V-A-VC",  "Visão Computacional", "F", [0, 3]),
                ("V-A-AG",  "Agentes Autônomos", "G", [3, 4]),
                ("V-A-ET",  "Ética em IA", "J", [1, 4]),
            ],
            "V-B": [
                ("V-B-DL",  "Deep Learning", "B", [1, 4]),
                ("V-B-NLP", "Processamento de Linguagem Natural", "C", [1, 3]),
                ("V-B-ROB", "Robótica", "E", [1, 4]),
                ("V-B-VC",  "Visão Computacional", "F", [3, 4]),
                ("V-B-AG",  "Agentes Autônomos", "H", [0, 1]),
                ("V-B-ET",  "Ética em IA", "I", [1, 3]),
            ],
        }

        for t_key, items in grid_spec.items():
            c_obj = turmas[t_key]
            for s_code, s_name, p_code, pref in items:
                s = Subject.objects.create(
                    code=s_code, name=s_name, course=c_obj,
                    weekly_lessons=2, lesson_minutes=60, student_count=35,
                    preferred_days=pref, is_active=True
                )
                profs[p_code].subjects.add(s)

        prof_a_slots = [
            slots_by_day[0][0], slots_by_day[0][1],
            slots_by_day[0][2], slots_by_day[0][3],
            slots_by_day[1][0], slots_by_day[1][1],
            slots_by_day[2][2], slots_by_day[2][3],
        ]
        for sl in prof_a_slots:
            Availability.objects.create(professor=profs["A"], slot=sl)
        for p_code, p in profs.items():
            if p_code != "A":
                for sl in all_slots[:18]:
                    Availability.objects.create(professor=p, slot=sl)

        self.as_(self.co)

        # 1) Modo Global Simultâneo (todas as 10 turmas dos 5 cursos de uma só vez)
        r_global = self.client.post("/api/schedules/generate/", {"algorithm": "hybrid", "seed": 42}, format="json")
        self.assertEqual(r_global.status_code, 201)
        self.assertEqual(r_global.data["total"], 120)
        self.assertEqual(len(r_global.data["alloc"]), 120)
        self.assertEqual(len(r_global.data["pending"]), 0)
        self.assertEqual(r_global.data["metrics"]["hard_conflicts"], 0)
        self.assertEqual(r_global.data["metrics"]["non_consecutive_lessons"], 0)

        prof_a_allocs = [a for a in r_global.data["alloc"] if a["professorId"] == profs["A"].id]
        self.assertEqual(len(prof_a_allocs), 8)
        prof_a_courses = {a["courseId"] for a in prof_a_allocs}
        self.assertEqual(prof_a_courses, {turmas["X-A"].id, turmas["X-B"].id, turmas["Y-B"].id, turmas["Z-A"].id})
        self.assertEqual(len({a["slotId"] for a in prof_a_allocs}), 8)

        # 2) Modo Escalonado Sequencial (gerando e publicando cada uma das 10 turmas em sequência)
        ScheduleProposal.objects.all().delete()
        all_published_prof_slots = set()
        for t_key in grid_spec.keys():
            c_obj = turmas[t_key]
            r_c = self.client.post("/api/schedules/generate/", {"algorithm": "hybrid", "course_id": c_obj.id, "seed": 42}, format="json")
            self.assertEqual(r_c.status_code, 201)
            self.assertEqual(len(r_c.data["alloc"]), 12)
            self.assertEqual(len(r_c.data["pending"]), 0)
            pub_c = self.client.post(f"/api/schedules/{r_c.data['id']}/publish/")
            self.assertEqual(pub_c.data["status"], "published")
            for a in pub_c.data["alloc"]:
                pair = (a["professorId"], a["slotId"])
                self.assertNotIn(pair, all_published_prof_slots)
                all_published_prof_slots.add(pair)

        self.assertEqual(ScheduleProposal.objects.filter(status="published").count(), 10)

    def test_pdf2_eds_three_periods_joint_generation_and_min_max_consecutive(self):
        """
        Valida o cenário completo do PDF 2 (3 turmas de EDS — 2º, 4º e 6º períodos, 10 professores,
        19 alocações / 60 aulas, slots permitidos Seg–Sex, Min Unidas / Max Unidas).
        """
        from collections import defaultdict
        from django.core.management import call_command

        ScheduleProposal.objects.all().delete()
        Availability.objects.all().delete()
        Subject.objects.all().delete()
        Course.objects.all().delete()
        Professor.objects.all().delete()
        Slot.objects.all().delete()
        call_command("seed_demo", force=True)

        coord3 = User.objects.get(email="coord3@demo.com")
        self.as_(coord3)

        for algo in ("hybrid", "sa", "tabu"):
            r = self.client.post(
                "/api/schedules/generate/",
                {"algorithm": algo, "course_id": None, "seed": 42},
                format="json",
            )
            self.assertEqual(r.status_code, 201, r.data)
            data = r.data
            self.assertEqual(data["total"], 60)
            self.assertEqual(len(data["alloc"]), 60, f"[{algo}] pendências: {data['pending']}")
            self.assertEqual(len(data["pending"]), 0)
            self.assertEqual(data["metrics"]["hard_conflicts"], 0)
            self.assertEqual(data["metrics"]["consecutive_min_violations"], 0, f"[{algo}] min violations")
            self.assertEqual(data["metrics"]["consecutive_max_violations"], 0, f"[{algo}] max violations")

            # Nenhuma aula alocada no Sábado (weekday == 5), respeitando allowed_slots de EDS-2/4/6
            self.assertTrue(all(0 <= item["weekday"] <= 4 for item in data["alloc"]))

            # Sem conflito de professor ou de turma no mesmo slot, e 100% dentro da disponibilidade
            seen_prof_slot = set()
            seen_course_slot = set()
            by_subject_day = defaultdict(lambda: defaultdict(list))
            for item in data["alloc"]:
                pid, sid, cid = item["professorId"], item["slotId"], item["courseId"]
                self.assertTrue(Availability.objects.filter(professor_id=pid, slot_id=sid).exists())
                self.assertNotIn((pid, sid), seen_prof_slot)
                self.assertNotIn((cid, sid), seen_course_slot)
                seen_prof_slot.add((pid, sid))
                seen_course_slot.add((cid, sid))
                by_subject_day[item["code"]][item["weekday"]].append(item["start"])

            # Engenharia de Requisitos (EDS4-ENGREQ): 4 aulas com Min=2, Max=2 -> exatamente 2 dias de 2 aulas
            engreq_days = by_subject_day["EDS4-ENGREQ"]
            self.assertEqual(len(engreq_days), 2, f"[{algo}] EDS4-ENGREQ dias: {dict(engreq_days)}")
            self.assertTrue(all(len(v) == 2 for v in engreq_days.values()))

            # Publicar proposta conjunta (no último modo) deve funcionar sem conflito e arquivar propostas individuais antigas
            if algo == "hybrid":
                # Primeiro gera e publica uma proposta individual de EDS-2
                r_single = self.client.post(
                    "/api/schedules/generate/",
                    {"algorithm": "hybrid", "course_id": Course.objects.get(code="EDS-2").id, "seed": 42},
                    format="json",
                )
                self.assertEqual(self.client.post(f"/api/schedules/{r_single.data['id']}/publish/").status_code, 200)
                # Publicar a proposta conjunta deve arquivar a individual de EDS-2 sem conflito falso
                pub_all = self.client.post(f"/api/schedules/{data['id']}/publish/")
                self.assertEqual(pub_all.status_code, 200, pub_all.data)
                self.assertEqual(ScheduleProposal.objects.get(pk=r_single.data["id"]).status, "archived")
                self.assertEqual(ScheduleProposal.objects.get(pk=data["id"]).status, "published")


