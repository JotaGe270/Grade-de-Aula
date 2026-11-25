WEEKDAY_NAMES = ("Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado")


def parse_time_mins(val):
    """Converte datetime.time ou string 'HH:MM[:SS]' em minutos desde 00:00."""
    if val is None:
        return None
    if hasattr(val, "hour") and hasattr(val, "minute"):
        return val.hour * 60 + val.minute
    parts = str(val).strip().split(":")
    if len(parts) >= 2:
        try:
            return int(parts[0]) * 60 + int(parts[1])
        except ValueError:
            return None
    return None


def build_slot_meta(slots):
    """Mapeia slot_id -> (weekday, start_min, end_min, duration_mins)."""
    meta = {}
    for sl in slots:
        start_min = sl.start.hour * 60 + sl.start.minute
        end_min = sl.end.hour * 60 + sl.end.minute
        meta[sl.id] = (sl.weekday, start_min, end_min, max(1, end_min - start_min))
    return meta


def extract_item_slot_info(item, slot_meta, default_duration=50):
    """Obtém (weekday, start_min, end_min, duration_mins) de um item de alocação."""
    slot_id = item.get("slotId")
    if slot_id in slot_meta:
        return slot_meta[slot_id]
    weekday = item.get("weekday")
    start_min = parse_time_mins(item.get("start"))
    end_min = parse_time_mins(item.get("end"))
    duration = (
        max(1, end_min - start_min)
        if (start_min is not None and end_min is not None)
        else default_duration
    )
    return (weekday, start_min, end_min, duration)


def intervals_overlap(w1, s1, e1, w2, s2, e2):
    """Retorna True se dois intervalos no mesmo dia da semana se sobrepõem."""
    if None in (w1, s1, e1, w2, s2, e2):
        return False
    return w1 == w2 and s1 < e2 and e1 > s2
