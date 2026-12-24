from django.core.management.base import BaseCommand

from core.models import SevaSettings
from core.permissions import sync_roles


class Command(BaseCommand):
    help = "Create roles, permissions and default settings."

    def handle(self, *args, **options):
        sync_roles()
        SevaSettings.load()
        self.stdout.write(self.style.SUCCESS("Roles and settings are ready."))
