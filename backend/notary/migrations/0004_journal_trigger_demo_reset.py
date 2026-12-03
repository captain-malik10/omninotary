from django.db import migrations

# The journal stays append-only. The ONLY exception: a DELETE inside a transaction that ran
# `SET LOCAL omninotary.demo_reset = 'on'` — done exclusively by `manage.py reset_demo`, which is gated by
# ALLOW_DEMO_RESET=True + --yes and limited to the demo tenants (DECISIONS D54). UPDATE and TRUNCATE are
# always refused. SET LOCAL cannot leak beyond that transaction.
FORWARD = """
CREATE OR REPLACE FUNCTION notary_journal_block_modification() RETURNS trigger AS $$
BEGIN
    IF TG_OP = 'DELETE' AND current_setting('omninotary.demo_reset', true) = 'on' THEN
        RETURN OLD;
    END IF;
    RAISE EXCEPTION 'Notary journal entries are append-only: % is not allowed on %. '
                    'Record a correction entry instead.', TG_OP, TG_TABLE_NAME
        USING ERRCODE = 'integrity_constraint_violation';
END;
$$ LANGUAGE plpgsql;
"""

REVERSE = """
CREATE OR REPLACE FUNCTION notary_journal_block_modification() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'Notary journal entries are append-only: % is not allowed on %. '
                    'Record a correction entry instead.', TG_OP, TG_TABLE_NAME
        USING ERRCODE = 'integrity_constraint_violation';
END;
$$ LANGUAGE plpgsql;
"""


class Migration(migrations.Migration):
    dependencies = [("notary", "0003_journal_immutable_trigger")]
    operations = [migrations.RunSQL(FORWARD, REVERSE)]
