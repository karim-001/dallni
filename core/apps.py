from django.apps import AppConfig
from django.db.models.signals import post_migrate


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "core"
    verbose_name = "الأساسيات"

    def ready(self):
        from .supabase import lock_public_tables

        post_migrate.connect(lock_public_tables, sender=self)
