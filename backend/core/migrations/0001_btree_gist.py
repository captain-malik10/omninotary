from django.contrib.postgres.operations import BtreeGistExtension
from django.db import migrations


class Migration(migrations.Migration):
    """Enables btree_gist (needed by scheduling.Appointment's ExclusionConstraint on notary + time range)."""

    dependencies = []
    operations = [BtreeGistExtension()]
