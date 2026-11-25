from core.models import User


def mkuser(email, role, name="X"):
    return User.objects.create_user(username=email, email=email, password="Senha@12345", role=role, first_name=name)


