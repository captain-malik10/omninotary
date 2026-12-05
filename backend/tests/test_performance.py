"""Query budgets for the most-used list endpoints: the number of SQL queries must not grow with the number of rows
(no N+1). Each test creates ~8 rows with related data; any per-row query would exceed the budget."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from billing import services as billing
from clients.models import Client, IdentityCheck
from documents.models import Document, DocumentVersion
from matters.models import ConflictCheck, LegalMatter, MatterTask, TaskComment
from notary.models import NotarialAct
from scheduling.models import Appointment

from .conftest import api

pytestmark = pytest.mark.django_db
N = 8
BUDGET = 12  # auth + tenant + count + main query + a handful of prefetches; independent of N


def test_clients_list_query_budget(firm_a, django_assert_max_num_queries):
    for i in range(N):
        c = Client.objects.create(tenant=firm_a.tenant, full_name=f"Perf Client {i}")
        IdentityCheck.objects.create(tenant=firm_a.tenant, client=c, id_type="passport", id_number_masked="****0001")
        LegalMatter.objects.create(tenant=firm_a.tenant, client=c, title=f"M{i}", matter_number=f"MAT-P-{i}")
    with django_assert_max_num_queries(BUDGET):
        r = api(firm_a.lawyer).get("/api/clients", {"page_size": 100})
    assert r.status_code == 200 and r.data["count"] >= N


def test_appointments_list_query_budget(firm_a, django_assert_max_num_queries):
    start = timezone.now() + timedelta(days=5)
    for i in range(N):
        Appointment.objects.create(
            tenant=firm_a.tenant,
            client=firm_a.client,
            service=firm_a.affidavit,
            notary=firm_a.notary,
            office=firm_a.office,
            status="requested",
            fee=10,
            start_at=start + timedelta(hours=i),
            end_at=start + timedelta(hours=i, minutes=30),
        )
    with django_assert_max_num_queries(BUDGET):
        r = api(firm_a.assistant).get("/api/appointments", {"page_size": 100})
    assert r.status_code == 200 and r.data["count"] == N


def test_notarial_acts_list_query_budget(firm_a, django_assert_max_num_queries):
    for _ in range(N):
        NotarialAct.objects.create(
            tenant=firm_a.tenant,
            client=firm_a.client,
            service=firm_a.affidavit,
            notary=firm_a.notary,
            act_type="affidavit",
        )
    with django_assert_max_num_queries(BUDGET):
        r = api(firm_a.notary).get("/api/notarial-acts", {"page_size": 100})
    assert r.status_code == 200 and r.data["count"] == N


def test_matters_and_tasks_list_query_budget(firm_a, django_assert_max_num_queries):
    for i in range(N):
        m = LegalMatter.objects.create(
            tenant=firm_a.tenant,
            client=firm_a.client,
            title=f"M{i}",
            matter_number=f"MAT-Q-{i}",
            responsible_lawyer=firm_a.lawyer,
        )
        ConflictCheck.objects.create(tenant=firm_a.tenant, matter=m, search_terms=["x"], checked_by=firm_a.lawyer)
        t = MatterTask.objects.create(tenant=firm_a.tenant, matter=m, title=f"T{i}", assignee=firm_a.lawyer)
        TaskComment.objects.create(tenant=firm_a.tenant, task=t, author=firm_a.lawyer, body="c")
    with django_assert_max_num_queries(BUDGET + 2):  # matters prefetch parties, tasks, team, conflict checks
        r = api(firm_a.lawyer).get("/api/matters", {"page_size": 100})
    assert r.status_code == 200 and r.data["count"] == N
    with django_assert_max_num_queries(BUDGET):
        r = api(firm_a.lawyer).get("/api/tasks", {"page_size": 100})
    assert r.status_code == 200 and r.data["count"] == N and r.data["results"][0]["comments_count"] == 1


def test_documents_list_query_budget(firm_a, django_assert_max_num_queries):
    for i in range(N):
        d = Document.objects.create(tenant=firm_a.tenant, client=firm_a.client, title=f"D{i}", current_version_number=1)
        DocumentVersion.objects.create(
            tenant=firm_a.tenant,
            document=d,
            version_number=1,
            file="x.pdf",
            mime_type="application/pdf",
            sha256="0" * 64,
            uploaded_by=firm_a.lawyer,
        )
    with django_assert_max_num_queries(BUDGET):
        r = api(firm_a.lawyer).get("/api/documents", {"page_size": 100})
    assert r.status_code == 200 and r.data["count"] == N
    assert r.data["results"][0]["latest_version"]["version_number"] == 1


def test_invoices_list_query_budget(firm_a, django_assert_max_num_queries):
    class Req:
        user = firm_a.admin
        META = {}

    for _ in range(N):
        billing.create_invoice(
            Req(),
            tenant=firm_a.tenant,
            client=firm_a.client,
            lines=[{"service": firm_a.affidavit, "quantity": Decimal("1")}],
        )
    with django_assert_max_num_queries(BUDGET):
        r = api(firm_a.lawyer).get("/api/invoices", {"page_size": 100})
    assert r.status_code == 200 and r.data["count"] == N
