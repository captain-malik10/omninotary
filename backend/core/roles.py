"""Role codes (rows of accounts.Role; PK = code). See docs/DECISIONS.md D3."""

PLATFORM_ADMIN = "platform_admin"
FIRM_ADMIN = "firm_admin"
NOTARY = "notary"
LAWYER = "lawyer"
ASSISTANT = "assistant"
CLIENT = "client"

ROLE_DEFINITIONS = [
    (PLATFORM_ADMIN, "Platform administrator", "Configures tenants, plans, audit oversight and global settings."),
    (FIRM_ADMIN, "Firm administrator", "Manages offices, employees, services, pricing, templates and permissions."),
    (NOTARY, "Notary", "Accepts appointments, reviews identity evidence, conducts acts and maintains the journal."),
    (LAWYER, "Lawyer / legal officer", "Manages matters, clients, tasks, documents, hearings and billing."),
    (
        ASSISTANT,
        "Receptionist / case assistant",
        "Schedules, performs intake, collects documents, updates non-restricted tasks.",
    ),
    (CLIENT, "Client", "Requests services, uploads documents, follows status, pays and downloads permitted files."),
]

ALL_ROLES = [r[0] for r in ROLE_DEFINITIONS]
STAFF_ROLES = {FIRM_ADMIN, NOTARY, LAWYER, ASSISTANT}
INVITABLE_ROLES = [FIRM_ADMIN, NOTARY, LAWYER, ASSISTANT, CLIENT]

# Functional groups
NOTARY_ROLES = (NOTARY, FIRM_ADMIN)  # identity review, notarial acts
LEGAL_ROLES = (LAWYER, FIRM_ADMIN)  # matters lifecycle, approvals, templates
BILLING_ROLES = (FIRM_ADMIN, LAWYER, ASSISTANT, NOTARY)
SCHEDULING_ROLES = (FIRM_ADMIN, ASSISTANT, NOTARY)
