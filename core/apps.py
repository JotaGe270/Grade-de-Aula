import logging
import os
import sys
from django.apps import AppConfig

logger = logging.getLogger(__name__)


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "core"

    def ready(self):
        # Em desenvolvimento (`runserver`), inicializa os dados nativos apenas se o banco
        # estiver vazio (sem apagar contas extras criadas manualmente pelo gestor).
        # Para restaurar os dados nativos explicitamente, use `python manage.py seed_demo`.
        if "test" in sys.argv or "runserver" not in sys.argv:
            return
        if os.environ.get("RUN_MAIN") == "true":
            return

        from django.core.management import call_command
        from django.db.utils import OperationalError, ProgrammingError
        from core.management.commands.seed_demo import seed_native_data
        from core.models import User

        try:
            if not User.objects.exists():
                seed_native_data(preserve_schedules=True)
        except (OperationalError, ProgrammingError):
            try:
                call_command("migrate", interactive=False, verbosity=0)
                if not User.objects.exists():
                    seed_native_data(preserve_schedules=True)
            except Exception as exc:
                logger.warning("Falha ao inicializar dados nativos automaticamente: %s", exc)
