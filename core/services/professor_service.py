from core.models import Professor, User


def get_or_create_active_professor(user, select_user=False):
    """Retorna o perfil Professor ativo para professores ou coordenadores que lecionam."""
    if not (user and user.is_active):
        return None
    if user.role == User.Role.PROFESSOR:
        qs = Professor.objects.filter(user=user, is_active=True)
        if select_user:
            qs = qs.select_related("user")
        return qs.first()
    if user.role == User.Role.COORDINATOR:
        professor, _ = Professor.objects.get_or_create(
            user=user, defaults={"max_weekly_hours": 16}
        )
        return professor if professor.is_active else None
    return None
