from datetime import time
from rest_framework.test import APITestCase
from core.models import *


from .helpers import mkuser


class ApiTests(APITestCase):
    def setUp(self):
        self.mgr, self.co, self.co2 = mkuser("m@x.com", "manager"), mkuser("c@x.com", "coordinator"), mkuser("c2@x.com", "coordinator")
        self.pu = mkuser("p@x.com", "professor"); self.prof = Professor.objects.create(user=self.pu)
        self.slot = Slot.objects.create(weekday=0, start=time(8), end=time(9))
    def as_(self, u): self.client.force_authenticate(u)

    def test_login_and_wrong_password(self):
        self.assertEqual(self.client.post("/api/auth/login/", {"email": "m@x.com", "password": "Senha@12345"}).status_code, 200)
        self.assertEqual(self.client.post("/api/auth/login/", {"email": "m@x.com", "password": "no"}).status_code, 400)
    def test_requires_auth(self): self.assertEqual(self.client.get("/api/courses/").status_code, 401)
    def test_professor_cannot_write_or_read_admin(self):
        self.as_(self.pu)
        self.assertEqual(self.client.post("/api/courses/", {"name": "A", "code": "A"}).status_code, 403)
        self.assertEqual(self.client.get("/api/users/").status_code, 403)
        self.assertEqual(self.client.post("/api/rooms/", {"name": "S", "capacity": 5}).status_code, 403)
    def test_coordinator_writes_rooms_not_slots(self):
        self.as_(self.co)
        self.assertEqual(self.client.post("/api/rooms/", {"name": "S", "capacity": 5}).status_code, 201)
        self.assertEqual(self.client.post("/api/slots/", {"weekday": 1, "start": "08:00", "end": "09:00"}).status_code, 403)
        self.as_(self.mgr)
        self.assertEqual(self.client.post("/api/rooms/", {"name": "S2", "capacity": 5}).status_code, 403)
        self.assertEqual(self.client.post("/api/subjects/", {"name": "D", "code": "D", "course": 1}).status_code, 403)
    def test_coordinator_scope(self):
        self.as_(self.co); r = self.client.post("/api/courses/", {"name": "SI", "code": "SI"}); self.assertEqual(r.status_code, 201)
        cid = r.data["id"]
        self.as_(self.co2); self.assertEqual(self.client.get("/api/courses/").data, [])
        r = self.client.post("/api/subjects/", {"name": "D", "code": "D", "course": cid, "weekly_lessons": 2, "lesson_minutes": 50})
        self.assertEqual(r.status_code, 400)
    def test_subject_crud_and_duplicate_code(self):
        self.as_(self.co); cid = self.client.post("/api/courses/", {"name": "SI", "code": "SI"}).data["id"]
        d = {"name": "BD", "code": "BD", "course": cid, "weekly_lessons": 2, "lesson_minutes": 50}
        self.assertEqual(self.client.post("/api/subjects/", d).status_code, 201)
        self.assertEqual(self.client.post("/api/subjects/", d).status_code, 400)
    def test_professor_created_by_manager_only(self):
        d = {"full_name": "Ana", "email": "ana@x.com", "password": "Senha@12345", "max_weekly_hours": 12}
        self.as_(self.co); self.assertEqual(self.client.post("/api/professors/", d).status_code, 403)
        self.as_(self.mgr); r = self.client.post("/api/professors/", d); self.assertEqual(r.status_code, 201, r.data)
        listed = {u["email"]: u for u in self.client.get("/api/users/").data}
        self.assertEqual((listed["ana@x.com"]["role"], listed["ana@x.com"]["professor_id"]), ("professor", r.data["id"]))
        self.assertEqual(self.client.post("/api/professors/", {**d, "full_name": "B"}).status_code, 400)  # e-mail duplicado
        self.assertEqual(self.client.post("/api/professors/", {**d, "email": "b@x.com", "password": "12345678"}).status_code, 201)  # sem restrição de senha
    def test_coordinator_assigns_only_own_subjects(self):
        c1 = Course.objects.create(name="A", code="A", coordinator=self.co); c2 = Course.objects.create(name="B", code="B", coordinator=self.co2)
        s1 = Subject.objects.create(name="S1", code="S1", course=c1); s2 = Subject.objects.create(name="S2", code="S2", course=c2)
        self.prof.subjects.add(s2); url = f"/api/professors/{self.prof.id}/subjects/"
        ids = lambda: set(self.prof.subjects.values_list("id", flat=True))
        self.as_(self.co)
        self.assertEqual(self.client.put(url, {"subjects": [s1.id]}).status_code, 200); self.assertEqual(ids(), {s1.id, s2.id})
        self.assertEqual(self.client.put(url, {"subjects": [s2.id]}).status_code, 400)  # curso de outro coordenador
        self.client.put(url, {"subjects": []}); self.assertEqual(ids(), {s2.id})  # vínculo alheio preservado
        self.as_(self.pu); self.assertEqual(self.client.put(url, {"subjects": [s1.id]}).status_code, 403)
    def test_availability_independent_of_subjects(self):
        self.assertEqual(self.prof.subjects.count(), 0); self.as_(self.pu)
        self.assertEqual(self.client.put("/api/availability/me/", {"slots": [self.slot.id]}).status_code, 200)
        self.as_(self.co)  # coordenador enxerga a disponibilidade para decidir a atribuição
        self.assertEqual(self.client.get(f"/api/professors/{self.prof.id}/availability/").data["slots"], [self.slot.id])
    def test_availability_save_reload_and_validation(self):
        self.as_(self.pu)
        self.assertEqual(self.client.put("/api/availability/me/", {"slots": [self.slot.id]}, format="json").status_code, 200)
        self.assertEqual(self.client.get("/api/availability/me/").data["slots"], [self.slot.id])
        self.assertEqual(self.client.put("/api/availability/me/", {"slots": [9999]}, format="json").status_code, 400)
        self.client.put("/api/availability/me/", {"slots": []}, format="json")
        self.assertEqual(self.prof.availability.count(), 0)
    def test_professor_sees_only_self(self):
        other = Professor.objects.create(user=mkuser("o@x.com", "professor"))
        self.as_(self.pu); self.assertEqual([p["id"] for p in self.client.get("/api/professors/").data], [self.prof.id])
        self.assertEqual(self.client.get(f"/api/professors/{other.id}/availability/").status_code, 404)
    def test_slot_validation(self):
        self.as_(self.mgr)
        self.assertEqual(self.client.post("/api/slots/", {"weekday": 1, "start": "10:00", "end": "09:00"}).status_code, 400)
        self.assertEqual(self.client.post("/api/slots/", {"weekday": 1, "start": "08:00", "end": "09:30"}).status_code, 201)
    def test_deactivate_and_delete(self):
        self.as_(self.mgr)
        r = self.client.patch(f"/api/professors/{self.prof.id}/", {"is_active": False}); self.assertEqual(r.status_code, 200, r.data)
        self.prof.refresh_from_db(); self.assertFalse(self.prof.is_active); self.assertFalse(self.prof.user.is_active)
        self.assertEqual(self.client.delete(f"/api/professors/{self.prof.id}/").status_code, 204)
        self.assertFalse(User.objects.filter(email="p@x.com").exists())
        self.assertEqual(self.client.delete(f"/api/users/{self.mgr.id}/").status_code, 400)
    def test_delete_blocked_by_relationships(self):
        c = Course.objects.create(name="A", code="A", coordinator=self.co); Subject.objects.create(name="S", code="S", course=c)
        self.as_(self.co); self.assertEqual(self.client.delete(f"/api/courses/{c.id}/").status_code, 409)
        self.assertEqual(self.client.delete(f"/api/subjects/{Subject.objects.get().id}/").status_code, 204)
        self.assertEqual(self.client.delete(f"/api/courses/{c.id}/").status_code, 204)
    def test_delete_slot_removes_availability(self):
        Availability.objects.create(professor=self.prof, slot=self.slot); self.as_(self.mgr)
        self.assertEqual(self.client.delete(f"/api/slots/{self.slot.id}/").status_code, 204); self.assertEqual(self.prof.availability.count(), 0)
    def test_dashboard_real_numbers(self):
        self.as_(self.mgr); cards = {c["label"]: c["value"] for c in self.client.get("/api/dashboard/").data["cards"]}
        self.assertEqual(cards["Professores ativos"], 1)

    def test_change_password(self):
        self.as_(self.pu)
        self.assertEqual(self.client.post("/api/auth/password/", {"current": "errada", "new": "1"}).status_code, 400)
        self.assertEqual(self.client.post("/api/auth/password/", {"current": "Senha@12345", "new": "1234"}).status_code, 200)
        from rest_framework.test import APIClient
        self.assertEqual(APIClient().post("/api/auth/login/", {"email": "p@x.com", "password": "1234"}, format="json").status_code, 200)
    def test_professor_edits_own_basic_profile(self):
        self.as_(self.pu)
        r = self.client.patch("/api/profile/me/", {"full_name": "Novo Nome", "institutional_id": "123"}); self.assertEqual(r.status_code, 200)
        self.pu.refresh_from_db(); self.prof.refresh_from_db()
        self.assertEqual((self.pu.first_name, self.prof.institutional_id), ("Novo Nome", "123"))
        self.assertEqual(self.client.patch("/api/profile/me/", {"full_name": " "}).status_code, 400)
        self.as_(self.co); self.assertEqual(self.client.patch("/api/profile/me/", {"full_name": "x"}).status_code, 200)
        self.as_(self.mgr); self.assertEqual(self.client.patch("/api/profile/me/", {"full_name": "x"}).status_code, 403)
    def test_student_count(self):
        self.as_(self.co); cid = self.client.post("/api/courses/", {"name": "SI", "code": "SI"}).data["id"]
        r = self.client.post("/api/subjects/", {"name": "BD", "code": "BD", "course": cid}); self.assertEqual(r.data["student_count"], 30)
        self.assertEqual(self.client.post("/api/subjects/", {"name": "X", "code": "X", "course": cid, "student_count": 0}).status_code, 400)
    def test_deactivating_slot_clears_availability(self):
        Availability.objects.create(professor=self.prof, slot=self.slot)
        self.as_(self.mgr); self.client.patch(f"/api/slots/{self.slot.id}/", {"is_active": False})
        self.assertEqual(self.prof.availability.count(), 0)
    def test_pagination_only_with_page_param(self):
        self.as_(self.co)
        for i in range(12): Room.objects.create(name=f"S{i}", capacity=10)
        self.assertIsInstance(self.client.get("/api/rooms/").data, list)
        d = self.client.get("/api/rooms/?page=2").data; self.assertEqual((d["count"], len(d["results"])), (12, 2))
        self.assertEqual(self.client.get("/api/rooms/?page=1&search=S11").data["count"], 1)

    def test_course_period_display_name_and_search(self):
        self.as_(self.co)
        r1 = self.client.post("/api/courses/", {"name": "Sistemas de Informação", "period": 1, "code": "SI-1"})
        self.assertEqual(r1.status_code, 201, r1.data)
        self.assertEqual(r1.data["period"], 1)
        self.assertEqual(r1.data["period_label"], "1º Semestre")
        self.assertEqual(r1.data["display_name"], "Sistemas de Informação - 1º Semestre")

        r2 = self.client.post("/api/courses/", {"name": "Sistemas de Informação", "period": 2, "code": "SI-2"})
        self.assertEqual(r2.status_code, 201, r2.data)
        self.assertEqual(r2.data["period_label"], "2º Semestre")
        self.assertEqual(r2.data["display_name"], "Sistemas de Informação - 2º Semestre")

        # Reject invalid period (0 or text)
        self.assertEqual(self.client.post("/api/courses/", {"name": "SI", "period": 0, "code": "SI-0"}).status_code, 400)
        self.assertEqual(self.client.post("/api/courses/", {"name": "SI", "period": "abc", "code": "SI-X"}).status_code, 400)

        # Search by period number returns matching course
        res = self.client.get("/api/courses/?search=2").data
        self.assertEqual([c["code"] for c in res], ["SI-2"])

        # Subject exposes course display_name, period int and period_label
        rs = self.client.post("/api/subjects/", {"name": "Algoritmos", "code": "ALG-1", "course": r1.data["id"]})
        self.assertEqual(rs.status_code, 201, rs.data)
        self.assertEqual(rs.data["course_name"], "Sistemas de Informação - 1º Semestre")
        self.assertEqual(rs.data["course_period"], 1)
        self.assertEqual(rs.data["course_period_label"], "1º Semestre")

    def test_course_allowed_slots_and_manager_coord_edit_professor_availability(self):
        slot2 = Slot.objects.create(weekday=1, start=time(8), end=time(9))
        c1 = Course.objects.create(name="EDS", period=2, code="EDS-T2", coordinator=self.co)

        # Coordinator configures allowed_slots of own course
        self.as_(self.co)
        r_put = self.client.put(f"/api/courses/{c1.id}/slots/", {"slots": [self.slot.id]}, format="json")
        self.assertEqual(r_put.status_code, 200, r_put.data)
        self.assertEqual(r_put.data["slots"], [self.slot.id])
        self.assertEqual(self.client.get(f"/api/courses/{c1.id}/slots/").data["slots"], [self.slot.id])

        # Other coordinator cannot edit course slots (filtered out of queryset -> 404)
        self.as_(self.co2)
        self.assertIn(self.client.put(f"/api/courses/{c1.id}/slots/", {"slots": []}, format="json").status_code, (403, 404))

        # Coordinator and Manager can edit professor availability; Professor cannot edit via this endpoint
        self.as_(self.co)
        r_av = self.client.put(f"/api/professors/{self.prof.id}/availability/", {"slots": [self.slot.id, slot2.id]}, format="json")
        self.assertEqual(r_av.status_code, 200, r_av.data)
        self.assertEqual(r_av.data["slots"], sorted([self.slot.id, slot2.id]))

        self.as_(self.mgr)
        r_av2 = self.client.put(f"/api/professors/{self.prof.id}/availability/", {"slots": [slot2.id]}, format="json")
        self.assertEqual(r_av2.status_code, 200, r_av2.data)
        self.assertEqual(r_av2.data["slots"], [slot2.id])

        self.as_(self.pu)
        self.assertEqual(
            self.client.put(f"/api/professors/{self.prof.id}/availability/", {"slots": []}, format="json").status_code,
            403,
        )

    def test_subject_min_max_consecutive_validation(self):
        c1 = Course.objects.create(name="EDS", period=4, code="EDS-T4", coordinator=self.co)
        self.as_(self.co)
        ok = self.client.post(
            "/api/subjects/",
            {"name": "Engenharia de Requisitos", "nickname": "EngReq", "code": "ER-4", "course": c1.id, "weekly_lessons": 4, "min_consecutive": 2, "max_consecutive": 2},
            format="json",
        )
        self.assertEqual(ok.status_code, 201, ok.data)
        self.assertEqual((ok.data["min_consecutive"], ok.data["max_consecutive"], ok.data["nickname"]), (2, 2, "EngReq"))

        # max < min -> 400
        bad1 = self.client.post(
            "/api/subjects/",
            {"name": "Bad1", "code": "BAD1", "course": c1.id, "weekly_lessons": 4, "min_consecutive": 3, "max_consecutive": 2},
            format="json",
        )
        self.assertEqual(bad1.status_code, 400)

        # min > weekly_lessons -> 400
        bad2 = self.client.post(
            "/api/subjects/",
            {"name": "Bad2", "code": "BAD2", "course": c1.id, "weekly_lessons": 2, "min_consecutive": 3},
            format="json",
        )
        self.assertEqual(bad2.status_code, 400)

    def test_course_max_weekly_hours_blocks_excess_subjects(self):
        self.as_(self.co)
        # Rejeita limite semanal <= 0
        self.assertEqual(
            self.client.post("/api/courses/", {"name": "ADS", "period": 1, "code": "ADS-0", "max_weekly_hours": 0}).status_code,
            400,
        )

        # Cria curso com limite de 4h semanais
        rc = self.client.post(
            "/api/courses/",
            {"name": "ADS", "period": 1, "code": "ADS-1", "max_weekly_hours": 4},
            format="json",
        )
        self.assertEqual(rc.status_code, 201, rc.data)
        cid = rc.data["id"]
        self.assertEqual(rc.data["max_weekly_hours"], 4)
        self.assertEqual(rc.data["used_weekly_minutes"], 0)
        self.assertEqual(rc.data["remaining_weekly_minutes"], 240)

        # Adiciona 2h -> OK (2h/4h)
        s1 = self.client.post(
            "/api/subjects/",
            {"name": "Algoritmos", "code": "ADS-ALG", "course": cid, "weekly_lessons": 2, "lesson_minutes": 60},
            format="json",
        )
        self.assertEqual(s1.status_code, 201, s1.data)

        # Tentar adicionar 3h (passaria para 5h > 4h) -> bloqueado (400)
        too_big = self.client.post(
            "/api/subjects/",
            {"name": "Cálculo", "code": "ADS-CAL", "course": cid, "weekly_lessons": 3, "lesson_minutes": 60},
            format="json",
        )
        self.assertEqual(too_big.status_code, 400)

        # Adiciona mais 2h -> atinge exatamente o limite (4h/4h)
        s2 = self.client.post(
            "/api/subjects/",
            {"name": "Banco de Dados", "code": "ADS-BD", "course": cid, "weekly_lessons": 2, "lesson_minutes": 60},
            format="json",
        )
        self.assertEqual(s2.status_code, 201, s2.data)

        # Curso agora mostra 240 min usados e 0 restantes
        course_info = self.client.get(f"/api/courses/{cid}/").data
        self.assertEqual(course_info["used_weekly_minutes"], 240)
        self.assertEqual(course_info["remaining_weekly_minutes"], 0)

        # Qualquer nova disciplina além do limite -> bloqueado (400)
        extra = self.client.post(
            "/api/subjects/",
            {"name": "Redes", "code": "ADS-RED", "course": cid, "weekly_lessons": 1, "lesson_minutes": 60},
            format="json",
        )
        self.assertEqual(extra.status_code, 400)

        # Reduzir limite do curso abaixo das 4h já cadastradas -> bloqueado (400)
        self.assertEqual(
            self.client.patch(f"/api/courses/{cid}/", {"max_weekly_hours": 3}, format="json").status_code,
            400,
        )

        # Editar disciplina existente para exceder o limite -> bloqueado (400)
        self.assertEqual(
            self.client.patch(f"/api/subjects/{s2.data['id']}/", {"weekly_lessons": 3}, format="json").status_code,
            400,
        )

        # Desativar disciplina libera 2h -> permite adicionar outra de 2h
        self.assertEqual(
            self.client.patch(f"/api/subjects/{s2.data['id']}/", {"is_active": False}, format="json").status_code,
            200,
        )
        s3 = self.client.post(
            "/api/subjects/",
            {"name": "Redes", "code": "ADS-RED", "course": cid, "weekly_lessons": 2, "lesson_minutes": 60},
            format="json",
        )
        self.assertEqual(s3.status_code, 201, s3.data)

        # Reativar s2 com o curso já em 4h/4h -> bloqueado (400)
        self.assertEqual(
            self.client.patch(f"/api/subjects/{s2.data['id']}/", {"is_active": True}, format="json").status_code,
            400,
        )

        # Aumentar limite do curso para 6h -> agora reativar s2 funciona (200)
        self.assertEqual(
            self.client.patch(f"/api/courses/{cid}/", {"max_weekly_hours": 6}, format="json").status_code,
            200,
        )
        self.assertEqual(
            self.client.patch(f"/api/subjects/{s2.data['id']}/", {"is_active": True}, format="json").status_code,
            200,
        )




