from collections import defaultdict
from django.db import transaction

from core.models import Course, Professor, ScheduleProposal, Slot, Subject, User
from core.services.time_utils import build_slot_meta, extract_item_slot_info, intervals_overlap


class ScheduleServiceError(Exception):
    """Erro de validação ou conflito nas operações de grade horária."""

    def __init__(self, payload, status_code=400):
        super().__init__(str(payload))
        self.payload = payload
        self.status_code = status_code


def _collect_busy_professor_usage(other_published, target_course_ids, slot_meta):
    """Calcula slots bloqueados e minutos já alocados em outras grades publicadas."""
    busy_prof_slots = defaultdict(set)
    busy_prof_mins = defaultdict(int)
    counted_prof_allocs = defaultdict(set)

    for pub in other_published:
        for item in (pub.alloc or []):
            item_cid = item.get("courseId") if item.get("courseId") is not None else pub.course_id
            if item_cid in target_course_ids:
                continue
            pid = item.get("professorId")
            sid = item.get("slotId")
            if not pid or not sid:
                continue

            weekday, start_min, end_min, duration = extract_item_slot_info(item, slot_meta)
            if sid not in counted_prof_allocs[pid]:
                counted_prof_allocs[pid].add(sid)
                busy_prof_mins[pid] += duration
            busy_prof_slots[pid].add(sid)

            if weekday is not None and start_min is not None and end_min is not None:
                for sl_id, (sl_w, sl_s, sl_e, _) in slot_meta.items():
                    if intervals_overlap(sl_w, sl_s, sl_e, weekday, start_min, end_min):
                        busy_prof_slots[pid].add(sl_id)

    return busy_prof_slots, busy_prof_mins


def generate_schedule_proposal(user, course_id=None, algorithm="hybrid", seed=None):
    """Prepara dados, executa o motor híbrido e persiste a proposta de grade."""
    from core.solver import HybridTimetableSolver

    if seed is not None and (isinstance(seed, bool) or not isinstance(seed, (int, float, str))):
        raise ScheduleServiceError({"seed": "Seed inválido."}, status_code=400)

    slots_qs = Slot.objects.filter(is_active=True).order_by("weekday", "start")
    subs_qs = (
        Subject.objects.filter(is_active=True, course__is_active=True)
        .select_related("course")
        .prefetch_related("professors", "course__allowed_slots")
    )
    if user.role == User.Role.COORDINATOR:
        subs_qs = subs_qs.filter(course__coordinator=user)

    course_obj = None
    if course_id:
        course_qs = Course.objects.filter(pk=course_id, is_active=True)
        if user.role == User.Role.COORDINATOR:
            course_qs = course_qs.filter(coordinator=user)
        course_obj = course_qs.first()
        if not course_obj:
            raise ScheduleServiceError(
                {"detail": "Curso inválido ou fora da sua coordenação."}, status_code=400
            )
        subs_qs = subs_qs.filter(course_id=course_obj.id)

    profs_qs = (
        Professor.objects.filter(is_active=True, user__is_active=True)
        .select_related("user")
        .prefetch_related("availability", "subjects")
    )

    slots_list = list(slots_qs)
    subs_list = list(subs_qs)
    profs_list = list(profs_qs)

    if not slots_list:
        raise ScheduleServiceError({"detail": "Nenhum horário ativo cadastrado."}, status_code=400)
    if not subs_list:
        raise ScheduleServiceError(
            {"detail": "Nenhuma disciplina ativa encontrada neste curso para gerar a grade."},
            status_code=400,
        )
    if not profs_list:
        raise ScheduleServiceError({"detail": "Nenhum professor ativo cadastrado."}, status_code=400)

    slot_meta = build_slot_meta(slots_list)
    slots_data = []
    slots_serial = []
    for sl in slots_list:
        _, _, _, dur = slot_meta[sl.id]
        start_str = sl.start.strftime("%H:%M:%S")
        end_str = sl.end.strftime("%H:%M:%S")
        slots_data.append({
            "id": sl.id,
            "weekday": sl.weekday,
            "start": start_str,
            "end": end_str,
            "duration_mins": dur,
        })
        slots_serial.append({
            "id": sl.id,
            "weekday": sl.weekday,
            "start": start_str,
            "end": end_str,
        })

    # Respeita horários e cargas já ocupados por grades PUBLICADAS de OUTROS cursos
    target_course_ids = {sb.course_id for sb in subs_list}
    other_published = ScheduleProposal.objects.filter(
        status=ScheduleProposal.Status.PUBLISHED
    )
    busy_prof_slots, busy_prof_mins = _collect_busy_professor_usage(
        other_published, target_course_ids, slot_meta
    )

    active_prof_ids = {p.id for p in profs_list}
    active_slot_ids = {sl.id for sl in slots_list}
    subjects_data = [
        {
            "id": sb.id,
            "name": sb.name,
            "nickname": sb.nickname or "",
            "code": sb.code,
            "course_id": sb.course_id,
            "course_name": sb.course.display_name,
            "weekly_lessons": sb.weekly_lessons,
            "min_consecutive": sb.min_consecutive,
            "max_consecutive": sb.max_consecutive,
            "lesson_minutes": sb.lesson_minutes,
            "preferred_days": sb.preferred_days or [],
            "allowed_slot_ids": [
                sl.id for sl in sb.course.allowed_slots.all() if sl.id in active_slot_ids
            ],
            "qualified_prof_ids": [p.id for p in sb.professors.all() if p.id in active_prof_ids],
        }
        for sb in subs_list
    ]

    professors_data = []
    for prof in profs_list:
        raw_avail_ids = {a.slot_id for a in prof.availability.all()}
        avail_ids = raw_avail_ids - busy_prof_slots[prof.id]
        rem_mins = max(0, prof.max_weekly_hours * 60 - busy_prof_mins[prof.id])
        professors_data.append({
            "id": prof.id,
            "full_name": prof.user.first_name or prof.user.email,
            "nickname": prof.nickname or "",
            "max_weekly_mins": rem_mins,
            "available_slot_ids": avail_ids,
            "busy_slot_ids": set(busy_prof_slots[prof.id]),
            "busy_other_course_slots": len(raw_avail_ids & busy_prof_slots[prof.id]),
        })

    algo = str(algorithm or "hybrid").lower()
    if algo not in ("hybrid", "sa", "tabu"):
        algo = "hybrid"

    try:
        solver = HybridTimetableSolver(
            slots=slots_data,
            subjects=subjects_data,
            professors=professors_data,
            mode=algo,
            seed=seed,
        )
        result = solver.solve()
    except (ValueError, TypeError) as exc:
        raise ScheduleServiceError({"seed": "Seed inválido."}, status_code=400) from exc

    scope_label = (
        course_obj.display_name
        if course_obj
        else ("Meus cursos" if user.role == User.Role.COORDINATOR else "Todos os cursos")
    )

    with transaction.atomic():
        proposal = ScheduleProposal.objects.create(
            created_by=user,
            course=course_obj,
            by_name=user.first_name or user.email,
            scope=scope_label,
            algorithm=algo,
            status=ScheduleProposal.Status.DRAFT,
            total=result["total"],
            alloc=result["alloc"],
            pending=result["pending"],
            slots=slots_serial,
            metrics=result["metrics"],
        )

        # Mantém até 10 propostas no histórico por usuário e curso (preservando publicadas)
        hist_qs = ScheduleProposal.objects.filter(
            created_by=user, course=course_obj
        ).exclude(status=ScheduleProposal.Status.PUBLISHED)
        old_ids = list(hist_qs.order_by("-created_at", "-id").values_list("id", flat=True)[10:])
        if old_ids:
            ScheduleProposal.objects.filter(id__in=old_ids).delete()

    return proposal


def _proposal_covered_course_ids(prop):
    covered = set()
    if prop.course_id is not None:
        covered.add(prop.course_id)
    for item in (prop.alloc or []):
        cid = item.get("courseId")
        if cid is not None:
            covered.add(cid)
    return covered


@transaction.atomic
def publish_schedule_proposal(proposal):
    """Valida conflitos entre cursos publicados, arquiva a anterior do mesmo escopo e publica."""
    other_published = list(
        ScheduleProposal.objects.filter(
            status=ScheduleProposal.Status.PUBLISHED
        ).exclude(pk=proposal.pk)
    )

    slot_meta = build_slot_meta(Slot.objects.all())
    proposal_alloc = proposal.alloc or []
    proposal_course_ids = _proposal_covered_course_ids(proposal)

    other_prof_allocs = defaultdict(list)
    other_prof_mins = defaultdict(int)
    other_counted_slots = defaultdict(set)

    for pub in other_published:
        for other_item in (pub.alloc or []):
            other_cid = (
                other_item.get("courseId")
                if other_item.get("courseId") is not None
                else pub.course_id
            )
            pid = other_item.get("professorId")
            sid = other_item.get("slotId")
            if not pid:
                continue
            if other_cid is not None and other_cid in proposal_course_ids:
                continue
            w, s_min, e_min, dur = extract_item_slot_info(other_item, slot_meta)
            other_prof_allocs[pid].append((other_cid, sid, w, s_min, e_min))
            dedup_key = (other_cid, sid, w, s_min, e_min)
            if dedup_key not in other_counted_slots[pid]:
                other_counted_slots[pid].add(dedup_key)
                other_prof_mins[pid] += dur

    proposal_prof_mins = defaultdict(int)
    for item in proposal_alloc:
        pid = item.get("professorId")
        sid = item.get("slotId")
        if not pid:
            continue
        cur_cid = item.get("courseId") if item.get("courseId") is not None else proposal.course_id
        w, s_min, e_min, dur = extract_item_slot_info(item, slot_meta)
        proposal_prof_mins[pid] += dur

        for other_cid, other_sid, other_w, other_s, other_e in other_prof_allocs.get(pid, []):
            if cur_cid is not None and other_cid is not None and cur_cid == other_cid:
                continue
            if (sid is not None and sid == other_sid) or intervals_overlap(
                w, s_min, e_min, other_w, other_s, other_e
            ):
                raise ScheduleServiceError(
                    {
                        "detail": (
                            "Conflito de horário: professor já está alocado neste horário "
                            "em outra grade publicada."
                        )
                    },
                    status_code=409,
                )

    if proposal_prof_mins:
        prof_max_map = {
            p.id: p.max_weekly_hours * 60
            for p in Professor.objects.filter(id__in=proposal_prof_mins.keys())
        }
        for pid, mins in proposal_prof_mins.items():
            max_mins = prof_max_map.get(pid)
            if (
                max_mins is not None
                and other_prof_mins[pid] > 0
                and (other_prof_mins[pid] + mins) > max_mins
            ):
                raise ScheduleServiceError(
                    {
                        "detail": (
                            "Sobrecarga de carga horária: professor excede a carga semanal "
                            "máxima somando outras grades publicadas."
                        )
                    },
                    status_code=409,
                )

    # Arquiva propostas publicadas anteriores do mesmo escopo de curso(s)
    archive_ids = []
    for pub in other_published:
        if proposal.course_id is not None:
            if pub.course_id == proposal.course_id:
                archive_ids.append(pub.pk)
        else:
            pub_courses = _proposal_covered_course_ids(pub)
            if pub_courses and pub_courses.issubset(proposal_course_ids):
                archive_ids.append(pub.pk)
            elif pub.course_id is None and pub.created_by_id == proposal.created_by_id:
                archive_ids.append(pub.pk)
    if archive_ids:
        ScheduleProposal.objects.filter(pk__in=archive_ids).update(status=ScheduleProposal.Status.ARCHIVED)

    proposal.status = ScheduleProposal.Status.PUBLISHED
    proposal.save(update_fields=["status"])
    return proposal
