import math
from collections import defaultdict


def _contiguous_run_lengths(sorted_positions):
    if not sorted_positions:
        return []
    runs = []
    cur = 1
    for prev, curr in zip(sorted_positions, sorted_positions[1:]):
        if curr == prev + 1:
            cur += 1
        else:
            runs.append(cur)
            cur = 1
    runs.append(cur)
    return runs


def evaluate_state_detailed(solver, state):
    """
    Calcula o custo total de um estado `state` (lista onde state[i] = (prof_id, slot_id) ou None).
    Respeita min_consecutive / max_consecutive (aulas unidas) por disciplina e prioriza aulas geminadas.
    """
    unassigned = 0
    course_conflicts = 0
    prof_conflicts = 0
    overload_violations = 0

    unqualified_count = 0
    split_prof_count = 0
    split_subject_days = 0
    non_consecutive_lessons = 0
    consecutive_min_violations = 0
    consecutive_max_violations = 0
    non_preferred_days = 0
    prof_gaps = 0
    load_balance_cost = 0.0

    used_course_slot = set()
    used_prof_slot = set()
    prof_mins = defaultdict(int)
    subj_profs = defaultdict(set)
    subj_day_indices = defaultdict(lambda: defaultdict(list))
    prof_day_indices = defaultdict(lambda: defaultdict(list))

    for d_idx, assignment in enumerate(state):
        if assignment is None:
            unassigned += 1
            continue
        prof_id, slot_id = assignment
        subj_id = solver.demands[d_idx]["subject_id"]
        subj = solver.subjects[subj_id]
        slot = solver.slots[slot_id]
        course_id = subj["course_id"]
        weekday = slot["weekday"]

        if (course_id, slot_id) in used_course_slot:
            course_conflicts += 1
        if (prof_id, slot_id) in used_prof_slot:
            prof_conflicts += 1
        for ov_id in solver.overlapping_slots.get(slot_id, {slot_id}):
            used_course_slot.add((course_id, ov_id))
            used_prof_slot.add((prof_id, ov_id))
        prof_mins[prof_id] += slot["duration_mins"]

        if not solver._is_qualified(subj_id, prof_id):
            unqualified_count += 1
        subj_profs[subj_id].add(prof_id)

        pref_days = subj.get("preferred_days") or []
        if pref_days and weekday not in pref_days:
            non_preferred_days += 1

        _, day_pos = solver.slot_day_index[slot_id]
        subj_day_indices[subj_id][weekday].append(day_pos)
        prof_day_indices[prof_id][weekday].append(day_pos)

    for prof_id, mins in prof_mins.items():
        max_mins = solver.professors[prof_id]["max_weekly_mins"]
        if mins > max_mins:
            excess = mins - max_mins
            overload_violations += 1 + math.ceil(excess / 50.0)
        if max_mins > 0:
            ratio = min(2.0, mins / max_mins)
            load_balance_cost += (ratio ** 2) * solver.SOFT_LOAD_BALANCE

    for pset in subj_profs.values():
        if len(pset) > 1:
            split_prof_count += len(pset) - 1

    for subj_id, days_map in subj_day_indices.items():
        subj = solver.subjects[subj_id]
        min_c = max(1, int(subj.get("min_consecutive") or 1))
        raw_max_c = subj.get("max_consecutive")
        max_c = int(raw_max_c) if raw_max_c is not None else None

        total_alloc_for_subj = sum(len(pos_list) for pos_list in days_map.values())
        effective_max_per_day = max(
            1,
            min(solver.max_slots_in_a_day, max_c) if max_c is not None else solver.max_slots_in_a_day,
        )

        if total_alloc_for_subj > 1:
            min_days_needed = max(1, math.ceil(total_alloc_for_subj / effective_max_per_day))
            if len(days_map) > min_days_needed:
                split_subject_days += len(days_map) - min_days_needed

        for pos_list in days_map.values():
            pos_list.sort()
            if len(pos_list) > 1:
                gaps = (pos_list[-1] - pos_list[0] + 1) - len(pos_list)
                if gaps > 0:
                    non_consecutive_lessons += gaps

            if min_c > 1 and total_alloc_for_subj >= min_c:
                for run_len in _contiguous_run_lengths(pos_list):
                    if run_len < min_c:
                        consecutive_min_violations += min_c - run_len

            if max_c is not None and len(pos_list) > max_c:
                consecutive_max_violations += len(pos_list) - max_c

    for days_map in prof_day_indices.values():
        for indices in days_map.values():
            if len(indices) > 1:
                indices.sort()
                gaps = (indices[-1] - indices[0] + 1) - len(indices)
                if gaps > 0:
                    prof_gaps += gaps

    hard_cost = (
        unassigned * solver.HARD_UNASSIGNED
        + course_conflicts * solver.HARD_COURSE_CONFLICT
        + prof_conflicts * solver.HARD_PROF_CONFLICT
        + overload_violations * solver.HARD_OVERLOAD
    )
    soft_cost = (
        unqualified_count * solver.SOFT_UNQUALIFIED_PROF
        + split_prof_count * solver.SOFT_SPLIT_PROFESSOR
        + consecutive_min_violations * solver.SOFT_CONSECUTIVE_MIN
        + consecutive_max_violations * solver.SOFT_CONSECUTIVE_MAX
        + split_subject_days * solver.SOFT_SPLIT_SUBJECT_DAYS
        + non_consecutive_lessons * solver.SOFT_NON_CONSECUTIVE
        + non_preferred_days * solver.SOFT_NON_PREFERRED_DAY
        + prof_gaps * solver.SOFT_PROF_GAP
        + round(load_balance_cost, 2)
    )

    return {
        "total_cost": round(hard_cost + soft_cost, 2),
        "hard_cost": hard_cost,
        "soft_cost": round(soft_cost, 2),
        "unassigned": unassigned,
        "course_conflicts": course_conflicts,
        "prof_conflicts": prof_conflicts,
        "overload_violations": overload_violations,
        "unqualified_count": unqualified_count,
        "split_subject_days": split_subject_days,
        "non_consecutive_lessons": non_consecutive_lessons,
        "consecutive_min_violations": consecutive_min_violations,
        "consecutive_max_violations": consecutive_max_violations,
        "same_day_repeats": split_subject_days,
        "non_preferred_days": non_preferred_days,
        "prof_gaps": prof_gaps,
    }


def classify_allocations(solver, alloc):
    """
    Classifica cada bloco de `alloc` em:
      - "ok": dentro de todas as restrições
      - "soft": violação de restrição fraca (amarelo)
      - "hard": violação de restrição forte sem choque físico (vermelho)
      - "missing": ausência de professor por impossibilidade física ou falta de docente atribuído
    Adiciona/atualiza `constraintLevel` e `violations` em cada item e retorna contadores resumidos.
    """
    subj_profs = defaultdict(set)
    subj_day_positions = defaultdict(lambda: defaultdict(list))
    prof_day_positions = defaultdict(lambda: defaultdict(list))

    for item in alloc:
        sid = item["subjectId"]
        pid = item.get("professorId")
        slot_id = item["slotId"]
        weekday, day_pos = solver.slot_day_index[slot_id]
        subj_day_positions[sid][weekday].append(day_pos)
        if pid is not None:
            subj_profs[sid].add(pid)
            prof_day_positions[pid][weekday].append(day_pos)

    # Pré-calcula violações por disciplina/dia e professor/dia
    subj_run_len_by_pos = {}
    subj_day_has_gap = {}
    subj_split_days = set()

    for sid, days_map in subj_day_positions.items():
        subj = solver.subjects[sid]
        raw_max_c = subj.get("max_consecutive")
        max_c = int(raw_max_c) if raw_max_c is not None else None
        total_alloc = sum(len(pos_list) for pos_list in days_map.values())
        effective_max_per_day = max(
            1,
            min(solver.max_slots_in_a_day, max_c) if max_c is not None else solver.max_slots_in_a_day,
        )
        if total_alloc > 1:
            min_days_needed = max(1, math.ceil(total_alloc / effective_max_per_day))
            if len(days_map) > min_days_needed:
                subj_split_days.add(sid)

        for weekday, pos_list in days_map.items():
            sorted_pos = sorted(pos_list)
            if len(sorted_pos) > 1 and (sorted_pos[-1] - sorted_pos[0] + 1) > len(sorted_pos):
                subj_day_has_gap[(sid, weekday)] = True
            # Mapeia cada posição ao tamanho do bloco contíguo a que pertence
            run = [sorted_pos[0]]
            for p in sorted_pos[1:]:
                if p == run[-1] + 1:
                    run.append(p)
                else:
                    for rp in run:
                        subj_run_len_by_pos[(sid, weekday, rp)] = len(run)
                    run = [p]
            for rp in run:
                subj_run_len_by_pos[(sid, weekday, rp)] = len(run)

    prof_day_has_gap = set()
    for pid, days_map in prof_day_positions.items():
        for weekday, pos_list in days_map.items():
            if len(pos_list) > 1:
                sorted_pos = sorted(pos_list)
                if (sorted_pos[-1] - sorted_pos[0] + 1) > len(sorted_pos):
                    prof_day_has_gap.add((pid, weekday))

    counts = {"ok": 0, "soft": 0, "hard": 0, "missing": 0}

    for item in alloc:
        hard_viols = list(item.pop("_hard_violations", []))
        pid = item.get("professorId")
        if pid is None:
            item["constraintLevel"] = "missing"
            item["violations"] = hard_viols or ["Faltando professor para este horário."]
            counts["missing"] += 1
            continue

        sid = item["subjectId"]
        subj = solver.subjects[sid]
        slot_id = item["slotId"]
        weekday, day_pos = solver.slot_day_index[slot_id]

        soft_viols = []
        pref_days = subj.get("preferred_days") or []
        if pref_days and weekday not in pref_days:
            soft_viols.append("Fora do dia preferido da disciplina.")

        min_c = max(1, int(subj.get("min_consecutive") or 1))
        raw_max_c = subj.get("max_consecutive")
        max_c = int(raw_max_c) if raw_max_c is not None else None
        total_alloc = sum(len(pl) for pl in subj_day_positions[sid].values())
        if min_c > 1 and total_alloc >= min_c:
            run_len = subj_run_len_by_pos.get((sid, weekday, day_pos), 1)
            if run_len < min_c:
                soft_viols.append(f"Aulas unidas abaixo do mínimo ({min_c}).")
        if max_c is not None and len(subj_day_positions[sid][weekday]) > max_c:
            soft_viols.append(f"Aulas no dia acima do máximo unido ({max_c}).")
        if subj_day_has_gap.get((sid, weekday)):
            soft_viols.append("Aulas da disciplina separadas no mesmo dia.")
        if sid in subj_split_days:
            soft_viols.append("Aulas da disciplina espalhadas em mais dias que o ideal.")
        if len(subj_profs[sid]) > 1:
            soft_viols.append("Disciplina dividida entre mais de um professor.")
        if (pid, weekday) in prof_day_has_gap:
            soft_viols.append("Janela na grade do professor neste dia.")

        if hard_viols:
            item["constraintLevel"] = "hard"
            item["violations"] = hard_viols + soft_viols
            counts["hard"] += 1
        elif soft_viols:
            item["constraintLevel"] = "soft"
            item["violations"] = soft_viols
            counts["soft"] += 1
        else:
            item["constraintLevel"] = "ok"
            item["violations"] = []
            counts["ok"] += 1

    return counts
