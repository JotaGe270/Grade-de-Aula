import math
from collections import defaultdict
from .evaluator import _contiguous_run_lengths


def find_suboptimal_demands(solver, state):
    """Identifica índices de aulas não alocadas, fora de min/max unidas, não geminadas ou fora do dia preferido."""
    flagged = []
    for idx, assignment in enumerate(state):
        if assignment is None:
            flagged.append(idx)
        else:
            sid = solver.demands[idx]["subject_id"]
            pref = solver.subjects[sid].get("preferred_days") or []
            if pref and solver.slots[assignment[1]]["weekday"] not in pref:
                flagged.append(idx)

    for sid, d_indices in solver.demands_by_subject.items():
        if len(d_indices) < 2:
            continue
        assigned = [(d, solver.slot_day_index[state[d][1]]) for d in d_indices if state[d] is not None]
        if len(assigned) < 2:
            continue
        subj = solver.subjects[sid]
        min_c = max(1, int(subj.get("min_consecutive") or 1))
        raw_max_c = subj.get("max_consecutive")
        max_c = int(raw_max_c) if raw_max_c is not None else None
        effective_max = max(
            1,
            min(solver.max_slots_in_a_day, max_c) if max_c is not None else solver.max_slots_in_a_day,
        )
        min_days_needed = max(1, math.ceil(len(assigned) / effective_max))

        by_day = defaultdict(list)
        for _, (day, pos) in assigned:
            by_day[day].append(pos)

        is_bad = len(by_day) > min_days_needed
        if not is_bad:
            for pos_list in by_day.values():
                pos_list.sort()
                if len(pos_list) > 1 and (pos_list[-1] - pos_list[0] + 1) > len(pos_list):
                    is_bad = True
                    break
                if min_c > 1 and any(r < min_c for r in _contiguous_run_lengths(pos_list)):
                    is_bad = True
                    break
                if max_c is not None and len(pos_list) > max_c:
                    is_bad = True
                    break
        if is_bad:
            flagged.extend(d_indices)
    return list(set(flagged))


def _pick_consecutive_or_random_pair(solver, state, d1, sid1, pairs1):
    subj = solver.subjects[sid1]
    raw_max_c = subj.get("max_consecutive")
    max_c = int(raw_max_c) if raw_max_c is not None else None

    sibling_indices = [
        idx for idx in solver.demands_by_subject[sid1]
        if idx != d1 and state[idx] is not None
    ]
    if sibling_indices and solver.rng.random() < 0.55:
        day_counts = defaultdict(int)
        for idx in sibling_indices:
            day_counts[solver.slot_day_index[state[idx][1]][0]] += 1
        eligible_siblings = [
            idx for idx in sibling_indices
            if max_c is None or day_counts[solver.slot_day_index[state[idx][1]][0]] < max_c
        ]
        if eligible_siblings:
            sib_idx = solver.rng.choice(eligible_siblings)
            sib_pid, sib_slot = state[sib_idx]
            sib_day, sib_pos = solver.slot_day_index[sib_slot]
            day_slots = solver.slots_by_day[sib_day]
            sib_ov = solver.overlapping_slots.get(sib_slot, {sib_slot})

            adj_candidates = []
            for adj_pos in (sib_pos - 1, sib_pos + 1):
                if 0 <= adj_pos < len(day_slots):
                    adj_slot = day_slots[adj_pos]
                    if adj_slot in sib_ov:
                        continue
                    if (sib_pid, adj_slot) in pairs1:
                        adj_candidates.append((sib_pid, adj_slot))
                    else:
                        adj_candidates.extend((p, sl) for (p, sl) in pairs1 if sl == adj_slot)
            if adj_candidates:
                return solver.rng.choice(adj_candidates)

    return solver.rng.choice(pairs1)


def _relocate_colliding_demands(solver, state, new_state, d1, old_pair, c1, target_pid, target_slot):
    target_ov = solver.overlapping_slots.get(target_slot, {target_slot})
    n_demands = len(solver.demands)

    colliding = []
    for d2, asg2 in enumerate(state):
        if d2 == d1 or asg2 is None:
            continue
        p2, s2 = asg2
        sid2 = solver.demands[d2]["subject_id"]
        c2 = solver.subjects[sid2]["course_id"]
        if s2 in target_ov and (c2 == c1 or p2 == target_pid):
            colliding.append((d2, sid2, c2))

    if not colliding:
        return

    for d2, sid2, c2 in colliding:
        pairs2 = solver.valid_pairs_by_subject[sid2]
        if not pairs2:
            continue

        occupied_course = set()
        occupied_prof = set()
        prof_load = defaultdict(int)
        for k in range(n_demands):
            if k == d2 or new_state[k] is None:
                continue
            pk, sk = new_state[k]
            ck = solver.subjects[solver.demands[k]["subject_id"]]["course_id"]
            prof_load[pk] += solver.slots[sk]["duration_mins"]
            for ov_id in solver.overlapping_slots.get(sk, {sk}):
                occupied_course.add((ck, ov_id))
                occupied_prof.add((pk, ov_id))

        sample2 = solver.rng.sample(pairs2, min(len(pairs2), 16))
        relocated = False
        for cand_p2, cand_s2 in sample2:
            dur2 = solver.slots[cand_s2]["duration_mins"]
            if (
                (c2, cand_s2) not in occupied_course
                and (cand_p2, cand_s2) not in occupied_prof
                and prof_load[cand_p2] + dur2 <= solver.professors[cand_p2]["max_weekly_mins"]
            ):
                new_state[d2] = (cand_p2, cand_s2)
                relocated = True
                break

        if not relocated and old_pair is not None:
            _, old_s1 = old_pair
            if (c2, old_s1) not in occupied_course:
                cand2_at_old = [
                    p for (p, sl) in pairs2
                    if sl == old_s1 and (p, old_s1) not in occupied_prof
                ]
                if cand2_at_old:
                    new_state[d2] = (cand2_at_old[0], old_s1)


def _try_reassign_operator(solver, state, d1, sid1, c1, pairs1):
    old_pair = state[d1]
    new_pair = _pick_consecutive_or_random_pair(solver, state, d1, sid1, pairs1)
    if new_pair == old_pair:
        return None

    target_pid, target_slot = new_pair
    new_state = list(state)
    new_state[d1] = new_pair
    _relocate_colliding_demands(solver, state, new_state, d1, old_pair, c1, target_pid, target_slot)

    move_key = ("assign", d1, new_pair)
    rev_key = ("assign", d1, old_pair)
    return (new_state, move_key, rev_key)


def _try_block_swap(solver, state, sid1, sid2, pairs1, pairs2):
    d_list1 = [idx for idx in solver.demands_by_subject[sid1] if state[idx] is not None]
    d_list2 = [idx for idx in solver.demands_by_subject[sid2] if state[idx] is not None]
    if sid1 == sid2 or len(d_list1) != len(d_list2) or len(d_list1) < 2:
        return None
    if solver.rng.random() >= 0.65:
        return None

    new_state = list(state)
    for idx1, idx2 in zip(d_list1, d_list2):
        p1_cur, s1_cur = state[idx1]
        p2_cur, s2_cur = state[idx2]
        cand1 = [p for (p, sl) in pairs1 if sl == s2_cur]
        cand2 = [p for (p, sl) in pairs2 if sl == s1_cur]
        if not cand1 or not cand2:
            return None
        np1 = p1_cur if p1_cur in cand1 else cand1[0]
        np2 = p2_cur if p2_cur in cand2 else cand2[0]
        new_state[idx1] = (np1, s2_cur)
        new_state[idx2] = (np2, s1_cur)

    move_key = ("block_swap", min(sid1, sid2), max(sid1, sid2))
    return (new_state, move_key, move_key)


def _try_swap_operator(solver, state, d1, sid1, pairs1):
    n_demands = len(solver.demands)
    d2 = solver.rng.randrange(n_demands)
    if d1 == d2:
        return None
    asg1, asg2 = state[d1], state[d2]
    if asg1 is None or asg2 is None:
        return None
    sid2 = solver.demands[d2]["subject_id"]
    pairs2 = solver.valid_pairs_by_subject[sid2]
    if not pairs2:
        return None

    block_move = _try_block_swap(solver, state, sid1, sid2, pairs1, pairs2)
    if block_move is not None:
        return block_move

    p1, s1 = asg1
    p2, s2 = asg2
    if s1 == s2:
        return None
    cand1 = [p for (p, sl) in pairs1 if sl == s2]
    cand2 = [p for (p, sl) in pairs2 if sl == s1]
    if not cand1 or not cand2:
        return None

    np1 = p1 if p1 in cand1 else solver.rng.choice(cand1)
    np2 = p2 if p2 in cand2 else solver.rng.choice(cand2)
    new_state = list(state)
    new_state[d1] = (np1, s2)
    new_state[d2] = (np2, s1)
    move_key = ("swap", min(d1, d2), max(d1, d2), s2, s1)
    rev_key = ("swap", min(d1, d2), max(d1, d2), s1, s2)
    return (new_state, move_key, rev_key)


def generate_neighbors(solver, state, count=20):
    """
    Gera vizinhos aplicando operadores de:
    1. Agrupamento Consecutivo + Cadeia de Deslocamento (Ejection Chain)
    2. Permutação de blocos de disciplina ou horários individuais (Swap)
    """
    neighbors = []
    n_demands = len(solver.demands)
    if n_demands == 0:
        return neighbors

    problem_indices = find_suboptimal_demands(solver, state)

    for _ in range(count):
        if problem_indices and solver.rng.random() < 0.65:
            d1 = solver.rng.choice(problem_indices)
        else:
            d1 = solver.rng.randrange(n_demands)

        sid1 = solver.demands[d1]["subject_id"]
        c1 = solver.subjects[sid1]["course_id"]
        pairs1 = solver.valid_pairs_by_subject[sid1]
        if not pairs1:
            continue

        if solver.rng.random() < 0.65 or n_demands < 2:
            move = _try_reassign_operator(solver, state, d1, sid1, c1, pairs1)
        else:
            move = _try_swap_operator(solver, state, d1, sid1, pairs1)

        if move is not None:
            neighbors.append(move)

    return neighbors
