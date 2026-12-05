from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from core.emails import frontend_url, send_branded_email


class Command(BaseCommand):
    help = "Send a branded test email to check the EMAIL_* configuration: manage.py send_test_email you@example.com"

    def add_arguments(self, parser):
        parser.add_argument("address")

    def handle(self, *args, **options):
        try:
            sent = send_branded_email(
                options["address"],
                "Test email",
                "Email delivery works",
                ["This is a test message from OmniNotary & Legal Services.", f"Backend: {settings.EMAIL_BACKEND}"],
                details={
                    "SMTP host": settings.EMAIL_HOST,
                    "Port": settings.EMAIL_PORT,
                    "TLS": settings.EMAIL_USE_TLS,
                    "From": settings.DEFAULT_FROM_EMAIL,
                },
                action_url=frontend_url("/login"),
                action_label="Open OmniNotary",
                fail_silently=False,
            )
        except Exception as exc:  # surface SMTP errors clearly
            raise CommandError(f"Sending failed: {exc}")
        self.stdout.write(
            self.style.SUCCESS(f"Sent {sent} email(s) to {options['address']} via {settings.EMAIL_BACKEND}")
        )
