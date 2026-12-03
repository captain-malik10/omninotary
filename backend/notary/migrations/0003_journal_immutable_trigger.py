from django.db import migrations

TABLE = "notary_notaryjournalentry"

FORWARD = f"""
CREATE OR REPLACE FUNCTION notary_journal_block_modification() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'Notary journal entries are append-only: % is not allowed on %. '
                    'Record a correction entry instead.', TG_OP, TG_TABLE_NAME
        USING ERRCODE = 'integrity_constraint_violation';
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS notary_journal_immutable ON {TABLE};
CREATE TRIGGER notary_journal_immutable
    BEFORE UPDATE OR DELETE ON {TABLE}
    FOR EACH ROW EXECUTE FUNCTION notary_journal_block_modification();

DROP TRIGGER IF EXISTS notary_journal_no_truncate ON {TABLE};
CREATE TRIGGER notary_journal_no_truncate
    BEFORE TRUNCATE ON {TABLE}
    FOR EACH STATEMENT EXECUTE FUNCTION notary_journal_block_modification();
"""

REVERSE = f"""
DROP TRIGGER IF EXISTS notary_journal_no_truncate ON {TABLE};
DROP TRIGGER IF EXISTS notary_journal_immutable ON {TABLE};
DROP FUNCTION IF EXISTS notary_journal_block_modification();
"""


class Migration(migrations.Migration):
    """A3: completed journal entries cannot be silently edited or deleted — enforced in the database itself."""

    dependencies = [("notary", "0002_initial")]
    operations = [migrations.RunSQL(FORWARD, REVERSE)]
