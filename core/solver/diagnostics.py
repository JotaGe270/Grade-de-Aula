import math
from collections import defaultdict
from core.services.time_utils import WEEKDAY_NAMES


def format_free_slot_windows(slot_list, course_id, used_course_slot, needed_count, filter_slot_ids=None):
    """Sugere até duas janelas de horários livres para a turma."""
    free_by_day = defaultdict(list)
    for sl in sorted(slot_list, key=lambda x: (x["weekday"], x["start"])):
        if (course_id, sl["id"]) not in used_course_slot:
            if filter_slot_ids is None or sl["id"] in filter_slot_ids:
                free_by_day[sl["weekday"]].append(sl)

    windows = []
    sorted_days = sorted(
        free_by_day.items(),
        key=lambda kv: (0 if len(kv[1]) >= needed_count else 1, kv[0]),
    )
    for day_idx, s_list in sorted_days[:2]:
        picked = s_list[:max(1, needed_count)]
        times_str = ", ".join(f"{s['start'][:5]}–{s['end'][:5]}" for s in picked)
        windows.append(f"{WEEKDAY_NAMES[day_idx]} ({times_str})")

    return " ou ".join(windows) if windows else "nenhum horário livre restante na grade do curso"


def diagnose_missing(solver, subj, missing, alloc, used_course_slot, used_prof_slot, prof_mins):
    """Gera explicação legível e sugestão prática para aulas que não puderam ser alocadas."""
    qual_ids = subj.get("qualified_prof_ids") or []
    target_profs = [solver.professors[pid] for pid in qual_ids if pid in solver.professors]
    if not qual_ids or not target_profs:
        return {
            "professor": "Sem professor atribuído",
            "reason": "Nenhum professor atribuído/habilitado para esta disciplina.",
            "suggestion": "Atribuir pelo menos um professor ativo à disciplina na aba Professores.",
        }

    prof_names = ", ".join(p["full_name"] for p in target_profs)
    course_id = subj["course_id"]
    allowed_ids = set(subj.get("allowed_slot_ids") or []) or None
    free_windows = format_free_slot_windows(
        solver.slot_list, course_id, used_course_slot, missing, filter_slot_ids=allowed_ids
    )

    if not solver.prof_list:
        return {
            "professor": "Nenhum",
            "reason": "Nenhum professor ativo cadastrado.",
            "suggestion": "Solicitar ao Gestor o cadastro de professores ativos.",
        }

    sid = subj["id"]
    pairs = solver.valid_pairs_by_subject[sid]
    if not pairs:
        if allowed_ids and any(p.get("available_slot_ids") for p in target_profs):
            return {
                "professor": prof_names,
                "reason": "A disponibilidade marcada pelo(s) docente(s) não coincide com os horários permitidos desta turma.",
                "suggestion": (
                    f"Ajustar os slots permitidos da turma ou falar com {prof_names} para abrir disponibilidade em {free_windows}."
                ),
            }
        if any(p.get("busy_other_course_slots", 0) > 0 for p in target_profs):
            return {
                "professor": prof_names,
                "reason": "Todos os horários disponíveis do(s) docente(s) já estão ocupados em grades publicadas de outras turmas/cursos.",
                "suggestion": (
                    f"Falar com {prof_names} para abrir novos horários de disponibilidade "
                    f"(sugestão de horários livres na turma: {free_windows}), pois sua disponibilidade atual "
                    f"já foi consumida por outras grades publicadas."
                ),
            }
        return {
            "professor": prof_names,
            "reason": "Nenhum horário disponível marcado pelo(s) docente(s) habilitado(s).",
            "suggestion": (
                f"Falar com {prof_names} para marcar disponibilidade no sistema "
                f"(sugestão de horários livres na turma: {free_windows})."
            ),
        }

    reasons = set()
    has_overload = False
    has_slot_clash = False
    prof_marked_slots = {
        ov_id
        for _, slot_id in pairs
        for ov_id in solver.overlapping_slots.get(slot_id, {slot_id})
    }

    for pid, slot_id in pairs:
        dur = solver.slots[slot_id]["duration_mins"]
        max_mins = solver.professors[pid]["max_weekly_mins"]
        if (course_id, slot_id) in used_course_slot:
            reasons.add("Horários disponíveis já ocupados por outras disciplinas do curso.")
            has_slot_clash = True
        if (pid, slot_id) in used_prof_slot:
            reasons.add("Professor já está alocado em outra aula nesses mesmos horários.")
            has_slot_clash = True
        if prof_mins[pid] + dur > max_mins:
            reasons.add("Carga horária semanal máxima do professor foi atingida.")
            has_overload = True

    free_prof_slots = {
        slot_id for (pid, slot_id) in pairs
        if (course_id, slot_id) not in used_course_slot and (pid, slot_id) not in used_prof_slot
    }

    suggestions = []
    if has_overload and free_prof_slots:
        avail_free_windows = format_free_slot_windows(
            solver.slot_list, course_id, used_course_slot, missing, filter_slot_ids=free_prof_slots
        )
        needed_hours = math.ceil((missing * subj.get("lesson_minutes", 50)) / 60.0)
        suggestions.append(
            f"Falar com o Gestor para ampliar a carga semanal máxima de {prof_names} em +{needed_hours}h "
            f"(docente já tem disponibilidade livre em {avail_free_windows}), "
            f"ou atribuir outro professor para dividir a disciplina."
        )
    elif has_slot_clash:
        target_prof_ids = {p["id"] for p in target_profs}
        blocking = [
            a for a in alloc
            if a["slotId"] in prof_marked_slots
            and (a["courseId"] == course_id or a["professorId"] in target_prof_ids)
        ]
        own_clash_subjs = sorted({a["subject"] for a in blocking if a["professorId"] in target_prof_ids})
        other_clash = [a for a in blocking if a["professorId"] not in target_prof_ids]

        if own_clash_subjs:
            subjs_txt = ", ".join(own_clash_subjs)
            suggestions.append(
                f"Falar com {prof_names} para perguntar se pode abrir disponibilidade em outro dia "
                f"(sugestão de horários vagos na turma: {free_windows}), pois seus horários atuais "
                f"já estão ocupados lecionando '{subjs_txt}'."
            )
        if other_clash:
            other_contacts = sorted({f"{a['professor']} ({a['subject']})" for a in other_clash})
            contacts_txt = ", ".join(other_contacts[:2])
            suggestions.append(
                f"Ou falar com {contacts_txt} para verificar se pode mover sua aula para {free_windows}, "
                f"liberando o horário para {prof_names}."
            )
        if not suggestions:
            suggestions.append(
                f"Falar com {prof_names} para verificar se pode lecionar em {free_windows}."
            )
    else:
        suggestions.append(
            f"Falar com {prof_names} para verificar disponibilidade em {free_windows}."
        )

    return {
        "professor": prof_names,
        "reason": " ".join(sorted(reasons)) or "Sem combinação viável de horários disponíveis.",
        "suggestion": " ".join(suggestions),
    }
