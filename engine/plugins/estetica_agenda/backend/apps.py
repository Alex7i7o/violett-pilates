# Developed by FireSeed - Fueling Innovation
from django.apps import AppConfig


class EsteticaAgendaConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'plugins.estetica_agenda.backend'
    label = 'estetica_agenda'

    def ready(self):
        import plugins.estetica_agenda.backend.hooks  # noqa: F401
