import math
import random
import time as pytime
from collections import defaultdict

from core.services.time_utils import parse_time_mins
from .constraints import ConstraintTracker, precompute_day_order, precompute_overlaps
from .diagnostics import diagnose_missing
from .evaluator import evaluate_state_detailed
from .neighborhood import generate_neighbors


class HybridTimetableSolver:
    """
    Motor Híbrido de Otimização de Grade Acadêmica:
    Combina Simulated Annealing (SA) + Tabu Search (TS) para alocar aulas
    respeitando disponibilidades, carga horária, conflitos de curso/professor
    e priorizando aulas geminadas da mesma disciplina no mesmo dia.
    """

    HARD_UNASSIGNED = 10_000
    HARD_COURSE_CONFLICT = 2_500
    HARD_PROF_CONFLICT = 2_500
    HARD_OVERLOAD = 2_000

    SOFT_CONSECUTIVE_MIN = 120
    SOFT_CONSECUTIVE_MAX = 120
    SOFT_UNQUALIFIED_PROF = 80
    SOFT_SPLIT_PROFESSOR = 40
    SOFT_SPLIT_SUBJECT_DAYS = 35
    SOFT_NON_CONSECUTIVE = 25
    SOFT_NON_PREFERRED_DAY = 15
    SOFT_PROF_GAP = 8
    SOFT_LOAD_BALANCE = 10

    ALGORITHM_LABELS = {
        "hybrid": "Híbrido (Simulated Annealing + Tabu Search)",
        "sa": "Simulated Annealing",
        "tabu": "Tabu Search (Busca Tabu)",
    }

    @staticmethod
    def _time_to_mins(t_str):
        return parse_time_mins(t_str)

    def __init__(
        self,
        slots,
        subjects,
        professors,
        mode="hybrid",
        seed=None,
        max_sa_iterations=600,
        max_ts_iterations=250,
        tabu_tenure=9,
    ):
        if seed is not None and (
            isinstance(seed, bool)
            or not isinstance(seed, (int, float, str, bytes, bytearray))
        ):
            raise ValueError("Seed inválido.")

        self.rng = random.Random(seed)
        self.mode = mode if mode in self.ALGORITHM_LABELS else "hybrid"
        self.max_sa_iterations = max_sa_iterations
        self.max_ts_iterations = max_ts_iterations
        self.tabu_tenure = tabu_tenure

        self.slots = {s["id"]: s for s in slots}
        self.slot_list = list(slots)
        self.subjects = {s["id"]: s for s in subjects}
        self.subject_list = list(subjects)
        self.professors = {p["id"]: p for p in professors}
        self.prof_list = list(professors)

        self.overlapping_slots = precompute_overlaps(self.slot_list)
        self.slots_by_day, self.slot_day_index, self.max_slots_in_a_day = precompute_day_order(
            self.slot_list
        )

        self.demands = []
        self.demands_by_subject = defaultdict(list)
        self.valid_pairs_by_subject = {}

        for subj in self.subject_list:
            sid = subj["id"]
            qual_ids = set(subj.get("qualified_prof_ids") or [])
            allowed_ids = set(subj.get("allowed_slot_ids") or [])
            pairs = []
            if qual_ids:
                for prof in self.prof_list:
                    pid = prof["id"]
                    if pid not in qual_ids:
                        continue
                    for slot_id in prof["available_slot_ids"]:
                        if slot_id in self.slots and (not allowed_ids or slot_id in allowed_ids):
                            pairs.append((pid, slot_id))
                pairs.sort(key=lambda ps: (ps[0], ps[1]))
            self.valid_pairs_by_subject[sid] = pairs

        ordered_subjects = sorted(
            self.subject_list,
            key=lambda s: (len(self.valid_pairs_by_subject[s["id"]]), -s["weekly_lessons"], s["id"]),
        )
        for subj in ordered_subjects:
            for lesson_num in range(subj["weekly_lessons"]):
                d_idx = len(self.demands)
                self.demands.append({
                    "index": d_idx,
                    "subject_id": subj["id"],
                    "lesson_num": lesson_num,
                })
                self.demands_by_subject[subj["id"]].append(d_idx)

        if len(self.demands) > 30:
            self.max_sa_iterations = max(self.max_sa_iterations, min(1600, len(self.demands) * 20))
            self.max_ts_iterations = max(self.max_ts_iterations, min(450, len(self.demands) * 6))

    def _is_qualified(self, subject_id, prof_id):
        qual = self.subjects[subject_id].get("qualified_prof_ids")
        return bool(qual) and prof_id in qual

    def evaluate_detailed(self, state):
        return evaluate_state_detailed(self, state)

    def cost(self, state):
        return self.evaluate_detailed(state)["total_cost"]

    #build inicial 

    def build_initial_solution(self):
        """Fase 0: Heurística construtiva gulosa orientada por restrições."""
        state = [None] * len(self.demands)
        tracker = ConstraintTracker(self.overlapping_slots)
        subj_positions = defaultdict(list)
        subj_prof = {}

        for d_idx, demand in enumerate(self.demands):
            sid = demand["subject_id"]
            subj = self.subjects[sid]
            course_id = subj["course_id"]
            pref_days = set(subj.get("preferred_days") or [])
            candidates = self.valid_pairs_by_subject[sid]
            candidate_set = set(candidates)

            best_pair = None
            best_score = float("inf")

            for pid, slot_id in candidates:
                dur = self.slots[slot_id]["duration_mins"]
                max_mins = self.professors[pid]["max_weekly_mins"]
                if not tracker.can_assign(course_id, pid, slot_id, dur, max_mins):
                    continue

                weekday, day_pos = self.slot_day_index[slot_id]
                score = 0.0
                if not self._is_qualified(sid, pid):
                    score += self.SOFT_UNQUALIFIED_PROF
                if sid in subj_prof and subj_prof[sid] != pid:
                    score += self.SOFT_SPLIT_PROFESSOR

                existing_pos = subj_positions[sid]
                min_c = max(1, int(subj.get("min_consecutive") or 1))
                raw_max_c = subj.get("max_consecutive")
                max_c = int(raw_max_c) if raw_max_c is not None else None
                if existing_pos:
                    day_counts = defaultdict(int)
                    for d_prev, _ in existing_pos:
                        day_counts[d_prev] += 1
                    same_day_pos = [pos for (d, pos) in existing_pos if d == weekday]
                    if same_day_pos:
                        if max_c is not None and len(same_day_pos) >= max_c:
                            score += self.SOFT_CONSECUTIVE_MAX * 2
                        else:
                            min_dist = min(abs(day_pos - pos) for pos in same_day_pos)
                            if min_dist == 1:
                                score -= 25.0
                            else:
                                score += self.SOFT_NON_CONSECUTIVE * (min_dist - 1)
                    else:
                        has_incomplete_day = any(cnt < min_c for cnt in day_counts.values())
                        all_days_full = max_c is not None and all(cnt >= max_c for cnt in day_counts.values())
                        if has_incomplete_day:
                            score += self.SOFT_CONSECUTIVE_MIN
                        elif not all_days_full:
                            score += self.SOFT_SPLIT_SUBJECT_DAYS
                        if all_days_full and min_c >= 2:
                            day_slots = self.slots_by_day[weekday]
                            slot_ov = self.overlapping_slots.get(slot_id, {slot_id})
                            for adj_idx in (day_pos - 1, day_pos + 1):
                                if 0 <= adj_idx < len(day_slots):
                                    adj_slot_id = day_slots[adj_idx]
                                    adj_dur = self.slots[adj_slot_id]["duration_mins"]
                                    if (
                                        adj_slot_id not in slot_ov
                                        and (pid, adj_slot_id) in candidate_set
                                        and tracker.can_assign(course_id, pid, adj_slot_id, dur + adj_dur, max_mins)
                                    ):
                                        score -= 15.0
                                        break
                elif subj["weekly_lessons"] >= 2:
                    day_slots = self.slots_by_day[weekday]
                    slot_ov = self.overlapping_slots.get(slot_id, {slot_id})
                    for adj_idx in (day_pos - 1, day_pos + 1):
                        if 0 <= adj_idx < len(day_slots):
                            adj_slot_id = day_slots[adj_idx]
                            adj_dur = self.slots[adj_slot_id]["duration_mins"]
                            if (
                                adj_slot_id not in slot_ov
                                and (pid, adj_slot_id) in candidate_set
                                and tracker.can_assign(course_id, pid, adj_slot_id, dur + adj_dur, max_mins)
                            ):
                                score -= 15.0
                                break

                if pref_days and weekday not in pref_days:
                    score += self.SOFT_NON_PREFERRED_DAY
                score += (tracker.prof_mins[pid] / max(1, max_mins)) * self.SOFT_LOAD_BALANCE

                if score < best_score:
                    best_score = score
                    best_pair = (pid, slot_id)

            if best_pair is not None:
                pid, slot_id = best_pair
                state[d_idx] = best_pair
                tracker.assign(course_id, pid, slot_id, self.slots[slot_id]["duration_mins"])
                subj_positions[sid].append(self.slot_day_index[slot_id])
                subj_prof.setdefault(sid, pid)

        return state

    #simulated annealing

    def run_simulated_annealing(self, initial_state, use_tabu_memory=True):
        """Fase 1: Simulated Annealing (com Memória Tabu integrada no modo híbrido)."""
        current = list(initial_state)
        current_cost = self.cost(current)
        best = list(current)
        best_cost = current_cost

        T_init, T, T_min, alpha = 120.0, 120.0, 0.25, 0.985
        tabu_memory = {}
        short_tenure = max(4, self.tabu_tenure // 2)
        improvements = 0
        stagnation = 0

        for it in range(1, self.max_sa_iterations + 1):
            if best_cost == 0:
                break

            candidates = generate_neighbors(self, current, count=4)
            if not candidates:
                break

            chosen = None
            chosen_cost = float("inf")
            for cand_state, move_key, rev_key in candidates:
                c_cost = self.cost(cand_state)
                is_tabu = use_tabu_memory and tabu_memory.get(move_key, 0) > it
                if is_tabu and c_cost >= best_cost:
                    continue
                if c_cost < chosen_cost:
                    chosen = (cand_state, move_key, rev_key, c_cost)
                    chosen_cost = c_cost

            if chosen is None:
                cand_state, move_key, rev_key = candidates[0]
                chosen = (cand_state, move_key, rev_key, self.cost(cand_state))

            cand_state, _, rev_key, cand_cost = chosen
            delta = cand_cost - current_cost
            accept = delta <= 0 or (self.rng.random() < math.exp(-delta / max(T, 1e-6)))

            if accept:
                current = cand_state
                current_cost = cand_cost
                if use_tabu_memory:
                    tabu_memory[rev_key] = it + short_tenure
                if current_cost < best_cost:
                    best = list(current)
                    best_cost = current_cost
                    improvements += 1
                    stagnation = 0
                else:
                    stagnation += 1
            else:
                stagnation += 1

            if stagnation >= 80:
                T = max(T, T_init * 0.35)
                current = list(best)
                current_cost = best_cost
                stagnation = 0
            else:
                T = max(T_min, T * alpha)

        return best, best_cost, improvements

    #busca tabu

    def run_tabu_search(self, initial_state):
        """Fase 2: Tabu Search de Intensificação."""
        current = list(initial_state)
        current_cost = self.cost(current)
        best = list(current)
        best_cost = current_cost

        tabu_list = {}
        improvements = 0
        no_improve_iters = 0

        for it in range(1, self.max_ts_iterations + 1):
            if best_cost == 0:
                break

            neighbors = generate_neighbors(self, current, count=18)
            if not neighbors:
                break

            best_candidate = None
            best_cand_cost = float("inf")
            best_rev_key = None

            for cand_state, move_key, rev_key in neighbors:
                cand_cost = self.cost(cand_state)
                if tabu_list.get(move_key, 0) > it and cand_cost >= best_cost:
                    continue
                if cand_cost < best_cand_cost:
                    best_cand_cost = cand_cost
                    best_candidate = cand_state
                    best_rev_key = rev_key

            if best_candidate is None:
                cand_state, _, rev_key = neighbors[0]
                best_candidate = cand_state
                best_cand_cost = self.cost(cand_state)
                best_rev_key = rev_key

            current = best_candidate
            current_cost = best_cand_cost
            if best_rev_key is not None:
                tenure = self.tabu_tenure + self.rng.randint(-2, 2)
                tabu_list[best_rev_key] = it + max(3, tenure)

            if current_cost < best_cost:
                best = list(current)
                best_cost = current_cost
                improvements += 1
                no_improve_iters = 0
            else:
                no_improve_iters += 1

            if no_improve_iters >= 90:
                break

        return best, best_cost, improvements

    def _sanitize_and_build_result(self, best_state, metrics):
        tracker = ConstraintTracker(self.overlapping_slots)
        clean_state = [None] * len(best_state)

        for d_idx, asg in enumerate(best_state):
            if asg is None:
                continue
            pid, slot_id = asg
            sid = self.demands[d_idx]["subject_id"]
            course_id = self.subjects[sid]["course_id"]
            dur = self.slots[slot_id]["duration_mins"]
            max_mins = self.professors[pid]["max_weekly_mins"]

            if not self._is_qualified(sid, pid):
                continue
            if slot_id not in self.professors[pid]["available_slot_ids"]:
                continue
            allowed_ids = self.subjects[sid].get("allowed_slot_ids")
            if allowed_ids and slot_id not in allowed_ids:
                continue
            if not tracker.can_assign(course_id, pid, slot_id, dur, max_mins):
                continue

            clean_state[d_idx] = (pid, slot_id)
            tracker.assign(course_id, pid, slot_id, dur)

        for d_idx, asg in enumerate(clean_state):
            if asg is not None:
                continue
            sid = self.demands[d_idx]["subject_id"]
            course_id = self.subjects[sid]["course_id"]
            for pid, slot_id in self.valid_pairs_by_subject[sid]:
                dur = self.slots[slot_id]["duration_mins"]
                max_mins = self.professors[pid]["max_weekly_mins"]
                if tracker.can_assign(course_id, pid, slot_id, dur, max_mins):
                    clean_state[d_idx] = (pid, slot_id)
                    tracker.assign(course_id, pid, slot_id, dur)
                    break

        alloc = []
        done_by_subject = defaultdict(int)
        for d_idx, asg in enumerate(clean_state):
            if asg is None:
                continue
            pid, slot_id = asg
            sid = self.demands[d_idx]["subject_id"]
            subj = self.subjects[sid]
            prof = self.professors[pid]
            slot = self.slots[slot_id]
            done_by_subject[sid] += 1
            alloc.append({
                "subjectId": sid,
                "subject": subj["name"],
                "subjectNickname": subj.get("nickname") or "",
                "code": subj["code"],
                "courseId": subj["course_id"],
                "course": subj["course_name"],
                "professor": prof["full_name"],
                "professorNickname": prof.get("nickname") or "",
                "professorId": pid,
                "slotId": slot_id,
                "weekday": slot["weekday"],
                "start": slot["start"],
                "end": slot["end"],
            })

        alloc.sort(key=lambda a: (a["weekday"], a["start"], a["course"], a["subject"]))

        pending = []
        for subj in self.subject_list:
            sid = subj["id"]
            missing = subj["weekly_lessons"] - done_by_subject[sid]
            if missing > 0:
                diag = diagnose_missing(
                    self,
                    subj,
                    missing,
                    alloc,
                    tracker.used_course_slot,
                    tracker.used_prof_slot,
                    tracker.prof_mins,
                )
                pending.append({
                    "subjectId": sid,
                    "subject": subj["name"],
                    "course": subj["course_name"],
                    "professor": diag["professor"],
                    "missing": missing,
                    "reason": diag["reason"],
                    "suggestion": diag["suggestion"],
                })

        final_eval = self.evaluate_detailed(clean_state)
        total_lessons = sum(s["weekly_lessons"] for s in self.subject_list)

        return {
            "alloc": alloc,
            "pending": pending,
            "total": total_lessons,
            "metrics": {
                **metrics,
                "final_cost": final_eval["total_cost"],
                "hard_conflicts": (
                    final_eval["course_conflicts"]
                    + final_eval["prof_conflicts"]
                    + final_eval["overload_violations"]
                ),
                "soft_cost": final_eval["soft_cost"],
                "split_subject_days": final_eval["split_subject_days"],
                "non_consecutive_lessons": final_eval["non_consecutive_lessons"],
                "consecutive_min_violations": final_eval["consecutive_min_violations"],
                "consecutive_max_violations": final_eval["consecutive_max_violations"],
                "same_day_repeats": final_eval["same_day_repeats"],
                "non_preferred_days": final_eval["non_preferred_days"],
                "prof_gaps": final_eval["prof_gaps"],
            },
        }

    def solve(self):
        t0 = pytime.perf_counter()
        initial_state = self.build_initial_solution()
        initial_cost = self.cost(initial_state)

        sa_improvements = 0
        ts_improvements = 0
        sa_cost = initial_cost

        if self.mode == "sa":
            best_state, final_raw_cost, sa_improvements = self.run_simulated_annealing(
                initial_state, use_tabu_memory=False
            )
            sa_cost = final_raw_cost
        elif self.mode == "tabu":
            best_state, _, ts_improvements = self.run_tabu_search(initial_state)
        else:
            sa_state, sa_cost, sa_improvements = self.run_simulated_annealing(
                initial_state, use_tabu_memory=True
            )
            best_state, _, ts_improvements = self.run_tabu_search(sa_state)

        elapsed_ms = round((pytime.perf_counter() - t0) * 1000, 1)
        metrics = {
            "algorithm": self.mode,
            "algorithm_label": self.ALGORITHM_LABELS[self.mode],
            "initial_cost": initial_cost,
            "sa_cost": sa_cost,
            "sa_improvements": sa_improvements,
            "ts_improvements": ts_improvements,
            "total_improvements": sa_improvements + ts_improvements,
            "elapsed_ms": elapsed_ms,
        }
        return self._sanitize_and_build_result(best_state, metrics)
