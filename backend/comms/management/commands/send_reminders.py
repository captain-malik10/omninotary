from django.core.management.base import BaseCommand

from comms.services import send_reminders


class Command(BaseCommand):
    help = "Send appointment (24h) and deadline (remind_days_before) reminders via the DEMO SMS adapter + in-app."

    def handle(self, *args, **options):
        counts = send_reminders()
        self.stdout.write(
            self.style.SUCCESS(
                f"Reminders sent: {counts['appointments']} appointment(s), {counts['deadlines']} deadline(s) [DEMO SMS]"
            )
        )
