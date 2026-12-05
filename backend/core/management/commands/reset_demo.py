from django.core.exceptions import ImproperlyConfigured
from django.core.management.base import BaseCommand, CommandError

from core.demo_reset import DEMO_TENANT_SLUGS, reset_demo_data


class Command(BaseCommand):
    help = (
        f"Delete ONLY the demo tenants {DEMO_TENANT_SLUGS} and the demo platform admin. Requires "
        "ALLOW_DEMO_RESET=True and --yes. The journal trigger permits these deletes only inside this transaction."
    )

    def add_arguments(self, parser):
        parser.add_argument("--yes", action="store_true", help="Confirm deletion of the demo tenants.")
        parser.add_argument("--reseed", action="store_true", help="Run seed_demo afterwards.")

    def handle(self, *args, **options):
        if not options["yes"]:
            raise CommandError("Refusing to delete demo data without --yes.")
        try:
            reset_demo_data(log=self.stdout.write)
        except ImproperlyConfigured as exc:
            raise CommandError(str(exc))
        if options["reseed"]:
            from django.core.management import call_command

            call_command("seed_demo", stdout=self.stdout)
        self.stdout.write(self.style.SUCCESS("Demo reset complete."))
