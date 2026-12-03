from django.db import migrations

ROLES = [
    ("platform_admin", "Platform administrator", "Configures tenants, plans, audit oversight and global settings."),
    ("firm_admin", "Firm administrator", "Manages offices, employees, services, pricing, templates and permissions."),
    ("notary", "Notary", "Accepts appointments, reviews identity evidence, conducts acts and maintains the journal."),
    ("lawyer", "Lawyer / legal officer", "Manages matters, clients, tasks, documents, hearings and billing."),
    ("assistant", "Receptionist / case assistant",
     "Schedules, performs intake, collects documents, updates non-restricted tasks."),
    ("client", "Client", "Requests services, uploads documents, follows status, pays and downloads permitted files."),
]


def seed_roles(apps, schema_editor):
    Role = apps.get_model("accounts", "Role")
    for code, name, description in ROLES:
        Role.objects.update_or_create(code=code, defaults={"name": name, "description": description})


def unseed_roles(apps, schema_editor):
    apps.get_model("accounts", "Role").objects.filter(code__in=[r[0] for r in ROLES]).delete()


class Migration(migrations.Migration):
    dependencies = [("accounts", "0001_initial")]
    operations = [migrations.RunPython(seed_roles, unseed_roles)]
