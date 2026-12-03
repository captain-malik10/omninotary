import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, connection, transaction

from accounts.models import Tenant, User
from notary.models import NotarialAct, NotaryJournalEntry

pytestmark = pytest.mark.django_db


def test_seed_demo_then_reset_demo(settings):
    settings.ALLOW_DEMO_RESET = True
    call_command("seed_demo")
    assert set(Tenant.objects.values_list("slug", flat=True)) >= {"benadir", "horizon"}
    assert User.objects.filter(email="notary1@benadir.example.com").get().check_password("Demo@12345")
    assert NotaryJournalEntry.objects.filter(reference__endswith="-000001").exists()
    assert NotarialAct.objects.filter(tenant__slug="benadir", status="in_progress").count() == 1  # Story A

    # Normal operation: journal is still append-only
    with pytest.raises(IntegrityError, match="append-only"):
        with transaction.atomic(), connection.cursor() as cur:
            cur.execute("DELETE FROM notary_notaryjournalentry")

    call_command("reset_demo", "--yes")
    assert not Tenant.objects.filter(slug__in=["benadir", "horizon"]).exists()
    assert not NotaryJournalEntry.objects.exists()
    assert not User.objects.filter(email__endswith="@benadir.example.com").exists()

    # The bypass flag does not outlive the reset; journal rows created afterwards are protected again
    with connection.cursor() as cur:
        cur.execute("SELECT current_setting('omninotary.demo_reset', true)")
        assert cur.fetchone()[0] in (None, "", "off")


def test_reset_demo_requires_flag_and_confirmation(settings):
    settings.ALLOW_DEMO_RESET = False
    with pytest.raises(CommandError, match="disabled"):
        call_command("reset_demo", "--yes")
    settings.ALLOW_DEMO_RESET = True
    with pytest.raises(CommandError, match="--yes"):
        call_command("reset_demo")
