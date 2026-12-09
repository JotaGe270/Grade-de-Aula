from datetime import time
from rest_framework.test import APITestCase
from core.models import *


from .helpers import mkuser


class BugRegressionTests(APITestCase):
    """Suite de regressão cobrindo explicitamente os 9 bugs corrigidos (BUG-01 a BUG-09) e choque temporal."""

    def setUp(self):
        self.mgr = mkuser("mgr_bug@x.com", "manager", "Gestor")
        self.co1 = mkuser("co1_bug@x.com", "coordinator", "Coord 1")
        self.co2 = mkuser("co2_bug@x.com", "coordinator", "Coord 2")
        self.c1 = Course.objects.create(name="Curso 1", code="C1", coordinator=self.co1)
        self.c2 = Course.objects.create(name="Curso 2", code="C2", coordinator=self.co2)

        self.slot0 = Slot.objects.create(weekday=0, start=time(8, 0), end=time(9, 0))
        self.slot1 = Slot.objects.create(weekday=0, start=time(9, 0), end=time(10, 0))

        self.pu = mkuser("prof_bug@x.com", "professor", "Prof Bug")
        self.prof = Professor.objects.create(user=self.pu, max_weekly_hours=10)
        Availability.objects.create(professor=self.prof, slot=self.slot0)
        Availability.objects.create(professor=self.prof, slot=self.slot1)

        self.s1 = Subject.objects.create(name="Matéria 1", code="M1", course=self.c1, weekly_lessons=1, lesson_minutes=60)
        self.s2 = Subject.objects.create(name="Matéria 2", code="M2", course=self.c2, weekly_lessons=1, lesson_minutes=60)
        self.prof.subjects.add(self.s1, self.s2)

    def as_(self, u):
        self.client.force_authenticate(u)

    def test_bug01_invalid_seed_validation(self):
        from core.solver import HybridTimetableSolver

        self.as_(self.co1)
        for bad_seed in ([1, 2], {"a": 1}, True, False):
            r = self.client.post(
                "/api/schedules/generate/",
                {"algorithm": "hybrid", "course_id": self.c1.id, "seed": bad_seed},
                format="json",
            )
            self.assertEqual(r.status_code, 400, f"Seed {bad_seed!r} deveria retornar 400")
            self.assertEqual(r.data, {"seed": "Seed inválido."})

        with self.assertRaises(ValueError):
            HybridTimetableSolver([], [], [], seed=[1, 2])
        with self.assertRaises(ValueError):
            HybridTimetableSolver([], [], [], seed={"a": 1})
        with self.assertRaises(ValueError):
            HybridTimetableSolver([], [], [], seed=True)

    def test_bug02_coordinator_idor_isolation_on_schedules(self):
        self.as_(self.co1)
        r_draft = self.client.post(
            "/api/schedules/generate/",
            {"algorithm": "hybrid", "course_id": self.c1.id, "seed": 1},
            format="json",
        )
        self.assertEqual(r_draft.status_code, 201)
        draft_id = r_draft.data["id"]

        # co2 tenta publicar ou deletar rascunho de curso de co1 -> bloqueado (403 ou 404)
        self.as_(self.co2)
        self.assertIn(self.client.post(f"/api/schedules/{draft_id}/publish/").status_code, (403, 404))
        self.assertIn(self.client.delete(f"/api/schedules/{draft_id}/").status_code, (403, 404))
        self.assertEqual(ScheduleProposal.objects.get(pk=draft_id).status, "draft")

        # Mesmo após co1 publicar a proposta (ficando visível na listagem), co2 não pode deletar nem republicar
        self.as_(self.co1)
        self.assertEqual(self.client.post(f"/api/schedules/{draft_id}/publish/").status_code, 200)

        self.as_(self.co2)
        self.assertIn(self.client.post(f"/api/schedules/{draft_id}/publish/").status_code, (403, 404))
        self.assertIn(self.client.delete(f"/api/schedules/{draft_id}/").status_code, (403, 404))
        self.assertTrue(ScheduleProposal.objects.filter(pk=draft_id, status="published").exists())

    def test_bug03_direct_schedule_write_blocked_and_serializer_readonly(self):
        from core.serializers import ScheduleProposalSerializer

        self.as_(self.co1)
        r = self.client.post(
            "/api/schedules/generate/",
            {"algorithm": "hybrid", "course_id": self.c1.id, "seed": 1},
            format="json",
        )
        self.assertEqual(r.status_code, 201)
        pid = r.data["id"]

        # Tentativas de escrita direta nos endpoints padrões do ModelViewSet devem retornar 405
        self.assertEqual(
            self.client.post("/api/schedules/", {"status": "published", "alloc": []}, format="json").status_code,
            405,
        )
        self.assertEqual(
            self.client.put(f"/api/schedules/{pid}/", {"status": "published", "alloc": []}, format="json").status_code,
            405,
        )
        self.assertEqual(
            self.client.patch(f"/api/schedules/{pid}/", {"status": "published"}, format="json").status_code,
            405,
        )

        # ScheduleProposalSerializer deve ignorar injeção de campos sensíveis (read_only_fields)
        prop = ScheduleProposal.objects.get(pk=pid)
        orig_alloc = list(prop.alloc)
        orig_metrics = dict(prop.metrics)
        ser = ScheduleProposalSerializer(
            instance=prop,
            data={
                "status": "published",
                "total": 999,
                "alloc": [{"professorId": 999, "slotId": 999}],
                "pending": [{"hack": True}],
                "metrics": {"hard_conflicts": 999},
                "scope": "Hack",
                "algorithm": "hack",
            },
            partial=True,
        )
        self.assertTrue(ser.is_valid(), ser.errors)
        ser.save()
        prop.refresh_from_db()
        self.assertEqual(prop.status, "draft")
        self.assertEqual(prop.total, 1)
        self.assertEqual(prop.alloc, orig_alloc)
        self.assertEqual(prop.metrics, orig_metrics)

    def test_bug04_publish_toctou_conflict_and_overload_detection(self):
        # 1) Conflito de mesmo horário (TOCTOU): restringe disponibilidade ao slot0
        Availability.objects.filter(professor=self.prof, slot=self.slot1).delete()

        self.as_(self.co1)
        r1 = self.client.post("/api/schedules/generate/", {"course_id": self.c1.id, "seed": 1}, format="json")
        self.assertEqual(r1.status_code, 201)

        self.as_(self.co2)
        r2 = self.client.post("/api/schedules/generate/", {"course_id": self.c2.id, "seed": 1}, format="json")
        self.assertEqual(r2.status_code, 201)

        # Ambos os rascunhos alocaram self.prof no self.slot0 antes de qualquer publicação
        self.assertEqual(r1.data["alloc"][0]["slotId"], self.slot0.id)
        self.assertEqual(r2.data["alloc"][0]["slotId"], self.slot0.id)

        # Publica o primeiro (200 OK); o segundo deve falhar com 409 Conflict
        self.as_(self.co1)
        self.assertEqual(self.client.post(f"/api/schedules/{r1.data['id']}/publish/").status_code, 200)

        self.as_(self.co2)
        pub2 = self.client.post(f"/api/schedules/{r2.data['id']}/publish/")
        self.assertEqual(pub2.status_code, 409)
        self.assertIn("Conflito de horário", pub2.data["detail"])

        # 2) Estouro de max_weekly_hours entre grades concorrentes em slots distintos
        ScheduleProposal.objects.all().delete()
        self.prof.max_weekly_hours = 1  # 60 min no total
        self.prof.save(update_fields=["max_weekly_hours"])

        # Gera rascunho de c1 no slot0
        Availability.objects.filter(professor=self.prof).delete()
        Availability.objects.create(professor=self.prof, slot=self.slot0)
        self.as_(self.co1)
        d1 = self.client.post("/api/schedules/generate/", {"course_id": self.c1.id, "seed": 1}, format="json")
        self.assertEqual(d1.status_code, 201)

        # Gera rascunho de c2 no slot1 (ainda sem c1 publicada)
        Availability.objects.filter(professor=self.prof).delete()
        Availability.objects.create(professor=self.prof, slot=self.slot1)
        self.as_(self.co2)
        d2 = self.client.post("/api/schedules/generate/", {"course_id": self.c2.id, "seed": 1}, format="json")
        self.assertEqual(d2.status_code, 201)

        # Publica d1 (60 min) -> 200 OK; publicar d2 (+60 min = 120 min > 60 min) -> 409 Conflict
        self.as_(self.co1)
        self.assertEqual(self.client.post(f"/api/schedules/{d1.data['id']}/publish/").status_code, 200)

        self.as_(self.co2)
        pub_overload = self.client.post(f"/api/schedules/{d2.data['id']}/publish/")
        self.assertEqual(pub_overload.status_code, 409)
        self.assertIn("Sobrecarga de carga horária", pub_overload.data["detail"])

    def test_bug05_generate_without_course_id_respects_published_schedules(self):
        # Força c1 a alocar slot0 e publica
        Availability.objects.filter(professor=self.prof, slot=self.slot1).delete()
        self.as_(self.co1)
        r1 = self.client.post("/api/schedules/generate/", {"course_id": self.c1.id, "seed": 1}, format="json")
        self.assertEqual(r1.status_code, 201)
        self.assertEqual(self.client.post(f"/api/schedules/{r1.data['id']}/publish/").status_code, 200)
        self.assertEqual(r1.data["alloc"][0]["slotId"], self.slot0.id)

        # Libera slot1 também na disponibilidade do professor
        Availability.objects.create(professor=self.prof, slot=self.slot1)

        # co2 gera a grade SEM passar course_id: deve respeitar que slot0 já está ocupado em c1
        self.as_(self.co2)
        r2 = self.client.post("/api/schedules/generate/", {"algorithm": "hybrid", "seed": 1}, format="json")
        self.assertEqual(r2.status_code, 201)
        self.assertEqual(len(r2.data["alloc"]), 1)
        self.assertEqual(r2.data["alloc"][0]["slotId"], self.slot1.id)
        self.assertNotEqual(r2.data["alloc"][0]["slotId"], self.slot0.id)

    def test_bug06_subject_without_professor_not_allocated_to_random_professor(self):
        # Remove todos os vínculos de professores da disciplina s1, mantendo self.prof ativo e disponível
        self.prof.subjects.clear()

        self.as_(self.co1)
        r = self.client.post("/api/schedules/generate/", {"course_id": self.c1.id, "seed": 1}, format="json")
        self.assertEqual(r.status_code, 201)
        # Slot preenchido na grade com aviso explícito de falta de professor (NUNCA alocado a professor aleatório)
        self.assertEqual(len(r.data["alloc"]), 1)
        self.assertIsNone(r.data["alloc"][0]["professorId"])
        self.assertEqual(r.data["alloc"][0]["professor"], "Faltando professor")
        self.assertEqual(r.data["alloc"][0]["constraintLevel"], "missing")
        self.assertEqual(len(r.data["pending"]), 1)
        self.assertEqual(r.data["pending"][0]["level"], "missing")
        self.assertEqual(r.data["pending"][0]["professor"], "Sem professor atribuído")
        self.assertIn("Sem professor atribuído", r.data["pending"][0]["professor"])

    def test_bug07_overlapping_slots_rejected_and_solver_prevents_temporal_clash(self):
        from core.solver import HybridTimetableSolver

        self.as_(self.mgr)
        # 08:30–09:30 sobrepõe 08:00–09:00 (self.slot0) na segunda-feira (weekday=0)
        r_overlap = self.client.post(
            "/api/slots/",
            {"weekday": 0, "start": "08:30", "end": "09:30"},
            format="json",
        )
        self.assertEqual(r_overlap.status_code, 400)

        # Atualizar o próprio slot0 para 08:00–08:50 deve funcionar sem falso positivo
        r_patch = self.client.patch(
            f"/api/slots/{self.slot0.id}/",
            {"end": "08:50"},
            format="json",
        )
        self.assertEqual(r_patch.status_code, 200)

        # Solver trata slots sobrepostos no mesmo dia como conflitantes
        slots_data = [
            {"id": 1, "weekday": 0, "start": "08:00:00", "end": "09:00:00", "duration_mins": 60},
            {"id": 2, "weekday": 0, "start": "08:30:00", "end": "09:30:00", "duration_mins": 60},
        ]
        subjects_data = [
            {
                "id": 10, "name": "Subj A", "code": "SA", "course_id": 1, "course_name": "C1",
                "weekly_lessons": 2, "preferred_days": [0], "qualified_prof_ids": [1],
            }
        ]
        profs_data = [
            {"id": 1, "full_name": "Prof 1", "max_weekly_mins": 240, "available_slot_ids": {1, 2}}
        ]
        solver = HybridTimetableSolver(slots_data, subjects_data, profs_data, mode="hybrid", seed=1)
        res = solver.solve()
        # Como os 2 slots se sobrepõem no mesmo dia, apenas 1 aula pode ser alocada
        self.assertEqual(len(res["alloc"]), 1)
        self.assertEqual(len(res["pending"]), 1)
        # E se um estado forçar ambos os slots sobrepostos, evaluate_detailed acusa conflito
        eval_conflict = solver.evaluate_detailed([(1, 1), (1, 2)])
        self.assertGreater(eval_conflict["course_conflicts"], 0)
        self.assertGreater(eval_conflict["prof_conflicts"], 0)

    def test_bug08_get_professors_me_has_no_write_side_effect_and_profile_me_works_for_coordinator(self):
        self.assertFalse(Professor.objects.filter(user=self.co1).exists())

        # GET /api/professors/?me=1 não deve criar registro Professor colateralmente
        self.as_(self.co1)
        r_get = self.client.get("/api/professors/?me=1")
        self.assertEqual(r_get.status_code, 200)
        self.assertEqual(r_get.data, [])
        self.assertFalse(Professor.objects.filter(user=self.co1).exists())

        # PATCH /api/profile/me/ deve funcionar diretamente para o coordenador ativo (200 OK)
        r_patch = self.client.patch(
            "/api/profile/me/",
            {"full_name": "Coordenador Docente", "institutional_id": "COORD-99"},
            format="json",
        )
        self.assertEqual(r_patch.status_code, 200)
        self.co1.refresh_from_db()
        self.assertEqual(self.co1.first_name, "Coordenador Docente")
        prof_co1 = Professor.objects.get(user=self.co1)
        self.assertEqual(prof_co1.institutional_id, "COORD-99")

    def test_bug09_user_serializer_case_insensitive_duplicate_email(self):
        self.as_(self.mgr)
        # POST com e-mail já existente em caixa alta / com espaços deve retornar 400
        r_post = self.client.post(
            "/api/users/",
            {
                "first_name": "Outro Coord",
                "email": "  CO1_BUG@X.COM  ",
                "role": "coordinator",
                "password": "Senha@12345",
            },
            format="json",
        )
        self.assertEqual(r_post.status_code, 400)
        self.assertIn("email", r_post.data)

        # PATCH tentando renomear e-mail de co2 para o e-mail do gestor em caixa alta deve retornar 400
        r_patch = self.client.patch(
            f"/api/users/{self.co2.id}/",
            {"email": "  MGR_BUG@X.COM  "},
            format="json",
        )
        self.assertEqual(r_patch.status_code, 400)
        self.assertIn("email", r_patch.data)

    def test_native_accounts_seed_counts_and_courses(self):
        from django.core.management import call_command

        # Cria conta extra que não pertence às nativas para garantir que seja removida
        mkuser("extra_invalido@x.com", "professor", "Conta Antiga")

        call_command("seed_demo", force=True)

        self.assertFalse(User.objects.filter(email="extra_invalido@x.com").exists())
        self.assertEqual(User.objects.count(), 32)

        # 1 conta de gestor, 3 de coordenador e 28 de professor (18 base + 10 cenário EDS)
        self.assertEqual(User.objects.filter(role="manager", is_active=True).count(), 1)
        self.assertEqual(User.objects.filter(role="coordinator", is_active=True).count(), 3)
        self.assertEqual(User.objects.filter(role="professor", is_active=True).count(), 28)
        self.assertEqual(Professor.objects.filter(is_active=True, user__role="professor").count(), 28)

        mgr = User.objects.get(email="gestor@demo.com")
        coord1 = User.objects.get(email="coord@demo.com")
        coord2 = User.objects.get(email="coord2@demo.com")
        coord3 = User.objects.get(email="coord3@demo.com")

        # Coordenadora 1 com 4 cursos (SI e CC — 1º e 2º Semestre),
        # Coordenador 2 com 2 cursos (ES — 1º e 2º Semestre),
        # Coordenador 3 com 3 turmas (EDS — 2º, 4º e 6º Semestre)
        self.assertEqual(Course.objects.filter(coordinator=coord1, is_active=True).count(), 4)
        self.assertEqual(Course.objects.filter(coordinator=coord2, is_active=True).count(), 2)
        self.assertEqual(Course.objects.filter(coordinator=coord3, is_active=True).count(), 3)
        self.assertEqual(
            list(Course.objects.filter(coordinator__in=[coord1, coord2]).order_by("code").values_list("code", "name", "period")),
            [
                ("CC", "Ciência da Computação", 1),
                ("CC-2", "Ciência da Computação", 2),
                ("ES", "Engenharia de Software", 1),
                ("ES-2", "Engenharia de Software", 2),
                ("SI", "Sistemas de Informação", 1),
                ("SI-2", "Sistemas de Informação", 2),
            ],
        )

        # Dashboard do gestor reflete exatamente 3 coordenadores e 28 professores ativos
        self.as_(mgr)
        mgr_cards = {c["label"]: c["value"] for c in self.client.get("/api/dashboard/").data["cards"]}
        self.assertEqual(mgr_cards["Coordenadores"], 3)
        self.assertEqual(mgr_cards["Professores ativos"], 28)

        # Coordenador 2 gera e publica a grade de Engenharia de Software (ES) com 100% de alocação
        self.as_(coord2)
        c_es = Course.objects.get(code="ES")
        r_es = self.client.post("/api/schedules/generate/", {"algorithm": "hybrid", "course_id": c_es.id, "seed": 42}, format="json")
        self.assertEqual(r_es.status_code, 201, r_es.data)
        self.assertEqual(r_es.data["total"], 20)
        self.assertEqual(len(r_es.data["alloc"]), 20)
        self.assertEqual(len(r_es.data["pending"]), 0)
        self.assertEqual(r_es.data["metrics"]["hard_conflicts"], 0)


