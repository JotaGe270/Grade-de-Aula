from collections import defaultdict
from core.services.time_utils import parse_time_mins


def precompute_overlaps(slot_list):
    """Mapeia cada slot_id para o conjunto de slot_ids sobrepostos no mesmo dia (incluindo ele mesmo)."""
    bounds = {
        s["id"]: (s["weekday"], parse_time_mins(s["start"]), parse_time_mins(s["end"]))
        for s in slot_list
    }
    overlapping = {}
    for s1 in slot_list:
        sid1 = s1["id"]
        w1, start1, end1 = bounds[sid1]
        ov = {sid1}
        for s2 in slot_list:
            sid2 = s2["id"]
            w2, start2, end2 = bounds[sid2]
            if w1 == w2 and start1 < end2 and end1 > start2:
                ov.add(sid2)
        overlapping[sid1] = ov
    return overlapping


def precompute_day_order(slot_list):
    """Ordena slots por dia da semana e retorna (slots_by_day, slot_day_index, max_slots_in_a_day)."""
    slots_by_day = defaultdict(list)
    for slot in sorted(slot_list, key=lambda x: (x["weekday"], x["start"])):
        slots_by_day[slot["weekday"]].append(slot["id"])

    slot_day_index = {}
    for day, sids in slots_by_day.items():
        for idx, sid in enumerate(sids):
            slot_day_index[sid] = (day, idx)

    max_slots_in_a_day = max((len(v) for v in slots_by_day.values()), default=4)
    return slots_by_day, slot_day_index, max_slots_in_a_day


class ConstraintTracker:
    """Rastreia uso de curso/slot, professor/slot (com sobreposições) e carga horária."""

    def __init__(self, overlapping_slots):
        self.overlapping_slots = overlapping_slots
        self.used_course_slot = set()
        self.used_prof_slot = set()
        self.prof_mins = defaultdict(int)

    def can_assign(self, course_id, prof_id, slot_id, duration_mins, max_weekly_mins):
        if (course_id, slot_id) in self.used_course_slot:
            return False
        if (prof_id, slot_id) in self.used_prof_slot:
            return False
        if self.prof_mins[prof_id] + duration_mins > max_weekly_mins:
            return False
        return True

    def assign(self, course_id, prof_id, slot_id, duration_mins):
        for ov_id in self.overlapping_slots.get(slot_id, {slot_id}):
            self.used_course_slot.add((course_id, ov_id))
            self.used_prof_slot.add((prof_id, ov_id))
        self.prof_mins[prof_id] += duration_mins
