from django.core.management.base import BaseCommand, CommandError

from core.demo_reset import reset_demo_data
from core.demo_seed import DEMO_PASSWORD, seed_demo_data


class Command(BaseCommand):
    help = "Create the synthetic demo tenants, accounts and data (password for every account: Demo@12345)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--reset", action="store_true", help="Remove existing demo data first (requires ALLOW_DEMO_RESET=True)."
        )

    def handle(self, *args, **options):
        if options["reset"]:
            reset_demo_data(log=self.stdout.write)
        try:
            seeder = seed_demo_data(log=self.stdout.write)
        except RuntimeError as exc:
            raise CommandError(str(exc))
        self.stdout.write(
            self.style.SUCCESS(
                f"Demo ready. Password for all demo accounts: {DEMO_PASSWORD}\n"
                f"Story A: appointment #{seeder.story_a['appointment']}, act #{seeder.story_a['act']}, "
                f"identity check #{seeder.story_a['identity_check']}\n"
                f"Story B: open {seeder.story_b['open_ready']}, close {seeder.story_b['close_ready']} "
                f"(task #{seeder.story_b['review_task']}, approval #{seeder.story_b['approval']})"
            )
        )
