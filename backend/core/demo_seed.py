"""Synthetic demo data for the walkthrough video (`manage.py seed_demo`).

Everything is fictitious: @example.com emails, DEMO-ID-xxxx identity numbers, ReportLab-generated PDFs that say DEMO.
Built mostly through the real service layer so audit events, notifications, numbering and receipts are genuine.
"""

import random
from datetime import datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone

from accounts.models import Office, Tenant, User
from audit.models import AuditEvent
from audit.services import log_event
from billing import services as billing
from clients import services as client_services
from clients.models import Client, ClientConsent, IdentityCheck
from comms.services import post_message
from core.pdf import render_text_pdf
from documents import services as doc_services
from documents.models import Document, DocumentRequest, Template
from matters import services as matter_services
from matters.models import Approval, Deadline, MatterParty, MatterTask
from notary import services as notary_services
from notary.models import NotarialAct, NotaryJournalEntry, SignatureRecord
from scheduling.models import Appointment, Availability, Service

from .demo_reset import DEMO_PLATFORM_ADMIN_EMAIL, DEMO_TENANT_SLUGS

DEMO_PASSWORD = "Demo@12345"
WORK_WEEK = [5, 6, 0, 1, 2, 3]  # Saturday–Thursday (Friday off)
JURISDICTION = {
    "country": "SO",
    "currency": "USD",
    "default_tax_rate": 0,
    "identity_check_validity_days": 365,
    "remote_notarization_allowed": False,
    "esignature_legally_recognised": False,
    "journal_retention_years": 10,
    "disclaimer": "Demo environment — no legal validity is claimed.",
}


class SeedRequest:
    """Minimal request stand-in so service functions write realistic audit events."""

    def __init__(self, user):
        self.user = user
        self.META = {"REMOTE_ADDR": "127.0.0.1", "HTTP_USER_AGENT": "seed_demo"}
        self.query_params = {}


def tz():
    return ZoneInfo(settings.TIME_ZONE)


def at(day_offset, hour, minute=0):
    d = timezone.localdate() + timedelta(days=day_offset)
    return datetime(d.year, d.month, d.day, hour, minute, tzinfo=tz())


def pdf(title, body):
    return render_text_pdf(title, body, meta_lines=["Synthetic demo document — not a real record."])


class Seeder:
    def __init__(self, log=print):
        self.log = log
        self.rng = random.Random(17)
        self.id_counter = 0
        self.counts = {}

    # ------------------------------------------------------------------ helpers
    def next_demo_id(self):
        self.id_counter += 1
        return f"DEMO-ID-{self.id_counter:04d}"

    def user(self, tenant, office, role, email, name, phone=""):
        return User.objects.create_user(
            email=email, password=DEMO_PASSWORD, full_name=name, role_id=role, tenant=tenant, office=office, phone=phone
        )

    def doc(self, req, tenant, title, body, filename, **fields):
        d, _ = doc_services.create_generated_document(
            req, tenant=tenant, title=title, pdf_bytes=pdf(title, body), filename=filename, user=req.user, **fields
        )
        return d

    def backdate(self, obj, when):
        type(obj).objects.filter(pk=obj.pk).update(created_at=when)
        AuditEvent.objects.filter(object_type=obj._meta.label, object_id=str(obj.pk)).update(created_at=when)

    # ------------------------------------------------------------------ main
    @transaction.atomic
    def run(self):
        if Tenant.objects.filter(slug__in=DEMO_TENANT_SLUGS).exists():
            raise RuntimeError("Demo data already exists. Run `manage.py reset_demo --yes` or `seed_demo --reset`.")
        self.platform = User.objects.create_superuser(
            email=DEMO_PLATFORM_ADMIN_EMAIL, password=DEMO_PASSWORD, full_name="Platform Administrator (Demo)"
        )
        self.seed_benadir()
        self.seed_horizon()
        self.log("Demo data created: " + ", ".join(f"{k}={v}" for k, v in self.counts.items()))

    # ------------------------------------------------------------------ tenant 1
    def seed_benadir(self):
        t = Tenant.objects.create(
            name="Benadir Notary & Law Chambers",
            slug="benadir",
            plan=Tenant.Plan.PROFESSIONAL,
            # Benadir offers the remote DEMO mode (still no legal validity); Horizon keeps the default (not allowed).
            jurisdiction_settings={**JURISDICTION, "remote_notarization_allowed": True},
        )
        office = Office.objects.create(
            tenant=t,
            name="Mogadishu Main Office",
            timezone="Africa/Mogadishu",
            address="DEMO address — Maka Al Mukarama Road, Hodan District, Mogadishu",
        )
        log_event(SeedRequest(self.platform), "tenant.created", t, tenant=t)
        self.t, self.office = t, office
        U = lambda role, local, name, phone="": self.user(t, office, role, f"{local}@benadir.example.com", name, phone)
        self.admin = U("firm_admin", "admin", "Faisal Admin (Demo)", "+252600000001")
        self.notary1 = U("notary", "notary1", "Notary Asha Demo", "+252600000002")
        self.notary2 = U("notary", "notary2", "Notary Yusuf Demo", "+252600000003")
        self.lawyer1 = U("lawyer", "lawyer1", "Advocate Hodan Demo", "+252600000004")
        self.lawyer2 = U("lawyer", "lawyer2", "Senior Partner Omar Demo", "+252600000005")
        self.assistant = U("assistant", "assistant", "Assistant Layla Demo", "+252600000006")
        self.portal = {
            k: U("client", f"client.{k.lower()}", f"Demo Client {k}", f"+25261000000{i}")
            for i, k in enumerate("ABCD", start=1)
        }
        self.counts["users"] = User.objects.filter(tenant=t).count() + 1

        self.seed_services()
        self.seed_clients()
        self.seed_templates()
        self.seed_appointments_and_acts()
        self.seed_story_a()
        self.seed_matters()
        self.seed_invoices()
        self.seed_document_requests()

    def seed_services(self):
        t = self.t
        S = lambda **kw: Service.objects.create(tenant=t, is_public=True, is_active=True, **kw)
        self.svc = {
            "affidavit": S(
                name="Affidavit (sworn statement)",
                category="affidavit",
                base_price=Decimal("25.00"),
                tax_rate=Decimal("5.00"),
                duration_minutes=30,
                required_documents=["identity", "original_document"],
                modes=["in_person", "remote_demo"],
                description="Sworn written statement before a notary.",
            ),
            "acknowledgment": S(
                name="Acknowledgment of signature",
                category="acknowledgment",
                base_price=Decimal("30.00"),
                tax_rate=Decimal("5.00"),
                duration_minutes=30,
                required_documents=["identity", "original_document"],
                modes=["in_person"],
                description="Notary confirms the signer acknowledged signing the document.",
            ),
            "certified_copy": S(
                name="Certified true copy",
                category="certified_copy",
                base_price=Decimal("10.00"),
                tax_rate=Decimal("0.00"),
                duration_minutes=30,
                required_documents=["original_document"],
                modes=["in_person"],
                description="Certified copy of an original document.",
            ),
            "witnessing": S(
                name="Witnessing of signature",
                category="witnessing",
                base_price=Decimal("20.00"),
                tax_rate=Decimal("5.00"),
                duration_minutes=30,
                required_documents=["identity"],
                modes=["in_person", "remote_demo"],
                description="Notary witnesses a signature.",
            ),
            "land": S(
                name="Land title transfer attestation (Benadir)",
                category="other",
                base_price=Decimal("75.00"),
                tax_rate=Decimal("5.00"),
                duration_minutes=60,
                required_documents=["identity", "original_document", "supporting"],
                modes=["in_person"],
                description="Configurable local service type: attestation of a land title transfer deed.",
            ),
            "consult": S(
                name="Legal consultation (per hour)",
                category="legal_consultation",
                base_price=Decimal("40.00"),
                tax_rate=Decimal("5.00"),
                duration_minutes=60,
                required_documents=[],
                modes=["in_person"],
                description="Advice session with a lawyer.",
            ),
        }
        for notary in (self.notary1, self.notary2):
            for wd in WORK_WEEK:
                Availability.objects.create(
                    tenant=t, notary=notary, office=self.office, weekday=wd, start_time=time(8, 0), end_time=time(16, 0)
                )
        self.counts["services"] = len(self.svc)

    def seed_clients(self):
        t, req = self.t, SeedRequest(self.assistant)
        individuals = [
            "Ayaan W. Demo",
            "Bashir K. Demo",
            "Deeqa M. Demo",
            "Abdirahman H. Demo",
            "Nimco S. Demo",
            "Liban A. Demo",
            "Sahra J. Demo",
            "Mahad O. Demo",
            "Ifrah D. Demo",
            "Guled F. Demo",
            "Khadra Y. Demo",
        ]
        businesses = [
            ("Juba Logistics Demo Ltd", "Hassan Demo-Contact"),
            ("Hiiraan Real Estate Demo Co.", "Muna Demo-Contact"),
            ("Shabelle Agro Demo Cooperative", "Ali Demo-Contact"),
            ("Banadir Tech Demo LLC", "Filsan Demo-Contact"),
        ]
        self.clients = {}
        for k, user in self.portal.items():
            ctype, company = ("business", "Kaah Trading Co. (Demo)") if k == "D" else ("individual", "")
            self.clients[k] = Client.objects.create(
                tenant=t,
                client_type=ctype,
                full_name=user.full_name,
                company_name=company,
                email=user.email,
                phone=user.phone,
                address="DEMO address, Mogadishu",
                portal_user=user,
                created_by=self.assistant,
            )
        others = []
        for i, name in enumerate(individuals, start=1):
            others.append(
                Client.objects.create(
                    tenant=t,
                    full_name=name,
                    email=f"individual{i:02d}@example.com",
                    phone=f"+2526150000{i:02d}",
                    address="DEMO address, Mogadishu",
                    created_by=self.assistant,
                )
            )
        for i, (company, contact) in enumerate(businesses, start=1):
            others.append(
                Client.objects.create(
                    tenant=t,
                    client_type="business",
                    full_name=contact,
                    company_name=company,
                    email=f"business{i:02d}@example.com",
                    phone=f"+2526160000{i:02d}",
                    address="DEMO business address, Mogadishu",
                    created_by=self.assistant,
                )
            )
        self.others = others
        allc = list(self.clients.values()) + others
        for c in allc:
            log_event(req, "client.created", c)
            for ctype in ("data_processing", "electronic_communication"):
                ClientConsent.objects.create(
                    tenant=t,
                    client=c,
                    consent_type=ctype,
                    granted=True,
                    granted_at=timezone.now() - timedelta(days=45),
                    text_version="v1",
                )
            if self.rng.random() < 0.5:
                ClientConsent.objects.create(
                    tenant=t,
                    client=c,
                    consent_type="sms_notifications",
                    granted=True,
                    granted_at=timezone.now() - timedelta(days=40),
                    text_version="v1",
                )
        self.counts["clients"] = len(allc) + 1  # + horizon

        # Identity checks in every state
        nreq = SeedRequest(self.notary1)
        self.id_docs = {}

        def submit(client, with_doc=True, id_type="national_id"):
            ev = None
            if with_doc:
                ev = self.doc(
                    req,
                    t,
                    f"ID evidence — {client.display_name}",
                    f"SYNTHETIC IDENTITY CARD\nName: {client.full_name}\nNumber: (masked)\n"
                    "This is a generated demo image substitute, not a real identity document.",
                    "id-evidence.pdf",
                    category=Document.Category.IDENTITY,
                    client=client,
                    is_sensitive=True,
                    tags=["identity", "demo"],
                )
                self.id_docs[client.pk] = ev
            return client_services.create_identity_check(
                req, client=client, id_type=id_type, id_number=self.next_demo_id(), evidence_document=ev
            )

        verified = [self.clients["B"], self.clients["C"], self.clients["D"]] + others[:7] + others[11:13]
        for c in verified:
            chk = submit(c, id_type=self.rng.choice(["national_id", "passport", "drivers_license"]))
            client_services.review_identity_check(nreq, chk, decision="verify")
            IdentityCheck.objects.filter(pk=chk.pk).update(
                reviewed_at=timezone.now() - timedelta(days=50), expires_at=timezone.now() + timedelta(days=315)
            )
        # pending: Story A + two more
        self.check_a = submit(self.clients["A"], id_type="passport")
        for c in others[7:9]:
            submit(c)
        # rejected with reason
        for c, reason in (
            (others[9], "Photo on the ID evidence is unreadable; please upload a clearer scan."),
            (others[10], "Name on the ID does not match the client profile."),
        ):
            chk = submit(c)
            client_services.review_identity_check(nreq, chk, decision="reject", rejection_reason=reason)
        # expired (verified long ago)
        for c in others[13:15]:
            chk = submit(c, with_doc=False)
            client_services.review_identity_check(nreq, chk, decision="verify")
            IdentityCheck.objects.filter(pk=chk.pk).update(
                reviewed_at=timezone.now() - timedelta(days=400), expires_at=timezone.now() - timedelta(days=35)
            )
        client_services.expire_stale_checks(tenant=t)
        self.verified_clients = verified
        self.counts["identity_checks"] = IdentityCheck.objects.filter(tenant=t).count()

    def seed_templates(self):
        t, req = self.t, SeedRequest(self.lawyer1)
        aff = Template.objects.create(
            tenant=t,
            name="General affidavit",
            category="affidavit",
            created_by=self.lawyer1,
            body=(
                "I, {{deponent_name}}, holder of identity number {{id_number}}, residing at {{address}}, "
                "do solemnly declare that {{statement}}.\n\nDeclared at {{place}} on {{date}}."
            ),
            fields=[
                {"name": n, "label": n.replace("_", " ").title(), "type": "text", "required": True}
                for n in ("deponent_name", "id_number", "address", "statement", "place", "date")
            ],
        )
        approval = doc_services.submit_template_for_review(req, aff, self.lawyer2)
        matter_services.decide_approval(SeedRequest(self.lawyer2), approval, "approve", "Approved for use.")
        Template.objects.create(
            tenant=t,
            name="Special power of attorney",
            category="power_of_attorney",
            created_by=self.lawyer1,
            body="I, {{grantor}}, appoint {{attorney}} to act on my behalf in {{scope}}.",
            fields=[{"name": n, "required": True} for n in ("grantor", "attorney", "scope")],
        )
        self.template_affidavit = aff

    # ------------------------------------------------------------------ appointments & acts
    def _act_type(self, service):
        return (
            service.category
            if service.category in ("affidavit", "acknowledgment", "certified_copy", "witnessing")
            else "other"
        )

    def seed_appointments_and_acts(self):
        t = self.t
        notary_services_ = [
            self.svc[k] for k in ("affidavit", "acknowledgment", "certified_copy", "witnessing", "land")
        ]
        past_cycle = ["completed", "completed", "cancelled", "completed", "rejected", "completed"]
        future_cycle = [
            "confirmed",
            "requested",
            "confirmed",
            "rescheduled",
            "requested",
            "returned_for_evidence",
            "confirmed",
            "cancelled",
        ]
        reasons = {
            "cancelled": "Client asked to cancel (demo).",
            "rejected": "Service not available for this document type.",
            "returned_for_evidence": "Please upload the original document before the appointment.",
            "rescheduled": "Notary unavailable; moved to a new slot.",
        }
        all_clients = list(self.clients.values()) + self.others
        self.completed_appts = []
        i = 0
        for offset in list(range(-30, 0)) + list(range(1, 15)):
            day = at(offset, 8)
            if day.weekday() not in WORK_WEEK:
                continue
            for slot, notary in enumerate((self.notary1, self.notary2)):
                if offset < 0 and slot == 1 and offset % 2:
                    continue
                status = (past_cycle if offset < 0 else future_cycle)[i % (6 if offset < 0 else 8)]
                service = notary_services_[i % len(notary_services_)]
                client = (
                    self.rng.choice(self.verified_clients) if status == "completed" else self.rng.choice(all_clients)
                )
                start = at(offset, 9 + (i % 3) if slot == 0 else 13 + (i % 2))
                appt = Appointment.objects.create(
                    tenant=t,
                    client=client,
                    service=service,
                    office=self.office,
                    notary=notary if status != "requested" else None,
                    mode="in_person",
                    start_at=start,
                    end_at=start + timedelta(minutes=service.duration_minutes),
                    status=status,
                    fee=service.base_price,
                    status_reason=reasons.get(status, ""),
                    requested_by=client.portal_user or self.assistant,
                    confirmed_by=self.assistant if status in ("confirmed", "rescheduled", "completed") else None,
                    confirmed_at=start - timedelta(days=3)
                    if status in ("confirmed", "rescheduled", "completed")
                    else None,
                    notes="Seeded demo appointment.",
                )
                created = start - timedelta(days=self.rng.randint(3, 10))
                log_event(SeedRequest(client.portal_user or self.assistant), "appointment.requested", appt)
                if status != "requested":
                    log_event(
                        SeedRequest(self.assistant),
                        f"appointment.{status}",
                        appt,
                        metadata={"from": "requested", "to": status, "reason": appt.status_reason},
                    )
                self.backdate(appt, created)
                if status == "completed":
                    self.completed_appts.append(appt)
                i += 1
        # Completed acts with journal entries in chronological order → NJ-YYYY-000001, 000002, …
        for appt in sorted(self.completed_appts, key=lambda a: a.start_at):
            self._completed_act(appt)
        # One correction entry
        act = NotarialAct.objects.filter(tenant=t, status="completed").order_by("completed_at")[1]
        notary_services.record_correction(
            SeedRequest(act.notary),
            act,
            "Location recorded incorrectly at the time.",
            {"location": "Mogadishu Main Office — Room 2"},
        )
        self.counts["appointments"] = Appointment.objects.filter(tenant=t).count()
        self.counts["journal_entries"] = NotaryJournalEntry.objects.filter(tenant=t).count()

    def _completed_act(self, appt):
        t, client, notary = self.t, appt.client, appt.notary
        req = SeedRequest(notary)
        evidence = []
        if "identity" in appt.service.required_documents and client.pk in self.id_docs:
            evidence.append(self.id_docs[client.pk])
        if "original_document" in appt.service.required_documents:
            evidence.append(
                self.doc(
                    req,
                    t,
                    f"Original document — {appt.service.name}",
                    f"Synthetic original document presented by {client.display_name}.",
                    "original.pdf",
                    category=Document.Category.ORIGINAL_DOCUMENT,
                    client=client,
                    appointment=appt,
                    tags=["original", "demo"],
                )
            )
        if "supporting" in appt.service.required_documents:
            evidence.append(
                self.doc(
                    req,
                    t,
                    "Supporting evidence — title deed extract (demo)",
                    "Synthetic supporting evidence.",
                    "supporting.pdf",
                    category=Document.Category.SUPPORTING,
                    client=client,
                    appointment=appt,
                )
            )
        check = client.identity_checks.order_by("-created_at").first()
        act = NotarialAct.objects.create(
            tenant=t,
            appointment=appt,
            client=client,
            service=appt.service,
            notary=notary,
            act_type=self._act_type(appt.service),
            status="completed",
            location=self.office.name,
            mode=appt.mode,
            parties=[{"name": client.display_name, "role": "signer"}],
            identity_check=check,
            outcome="Act performed and recorded (demo record — no legal validity).",
            performed_at=appt.start_at,
            completed_at=appt.end_at,
        )
        act.evidence.set(evidence)
        entry = NotaryJournalEntry(
            tenant=t,
            act=act,
            entry_type="original",
            snapshot=notary_services.build_snapshot(act),
            recorded_by=notary,
            recorded_at=appt.end_at,
        )
        entry.save()
        SignatureRecord.objects.create(
            tenant=t,
            act=act,
            signer_name=client.display_name,
            signer_role="signer",
            signature_type="demo_esignature",
            is_demo=True,
            legally_compliant=False,
            provider_reference=f"DEMO-ESIG-SEED{act.pk:04d}",
            signed_at=appt.end_at,
            metadata={"journal_reference": entry.reference},
        )
        SignatureRecord.objects.create(
            tenant=t,
            act=act,
            signer_name=notary.full_name,
            signer_role="notary",
            signer_user=notary,
            signature_type="seal",
            seal_identifier=f"DEMO-SEAL-BNR-{notary.pk:02d}",
            is_demo=False,
            legally_compliant=False,
            signed_at=appt.end_at,
            metadata={"note": "Seal metadata recorded; demo environment."},
        )
        log_event(req, "notarial_act.completed", act, metadata={"journal_reference": entry.reference})
        log_event(req, "journal_entry.recorded", entry, metadata={"reference": entry.reference})
        self.backdate(act, appt.start_at)

    def seed_story_a(self):
        """Confirmed appointment today for Demo Client A; identity PENDING; original document missing."""
        t, client = self.t, self.clients["A"]
        start = at(0, 11)
        if start.weekday() not in WORK_WEEK:  # never on Friday
            start = at(1, 11)
        svc = self.svc["affidavit"]
        appt = Appointment.objects.create(
            tenant=t,
            client=client,
            service=svc,
            office=self.office,
            notary=self.notary1,
            mode="in_person",
            start_at=start,
            end_at=start + timedelta(minutes=svc.duration_minutes),
            status="confirmed",
            fee=svc.base_price,
            requested_by=client.portal_user,
            confirmed_by=self.assistant,
            confirmed_at=timezone.now() - timedelta(days=2),
            notes="STORY A — sworn affidavit of residence. Identity check still pending; original document not yet attached.",
        )
        log_event(SeedRequest(client.portal_user), "appointment.requested", appt)
        log_event(
            SeedRequest(self.assistant),
            "appointment.confirmed",
            appt,
            metadata={"from": "requested", "to": "confirmed"},
        )
        self.backdate(appt, timezone.now() - timedelta(days=4))
        act = NotarialAct.objects.create(
            tenant=t,
            appointment=appt,
            client=client,
            service=svc,
            notary=self.notary1,
            act_type="affidavit",
            status="in_progress",
            location=self.office.name,
            mode="in_person",
            performed_at=start,
            parties=[{"name": client.full_name, "role": "deponent"}],
            outcome="",
        )
        act.evidence.set([self.id_docs[client.pk]])
        log_event(SeedRequest(self.notary1), "notarial_act.created", act)
        log_event(SeedRequest(self.notary1), "notarial_act.in_progress", act)
        post_message(
            SeedRequest(self.assistant),
            tenant=t,
            client=client,
            sender=self.assistant,
            appointment=appt,
            body="Hello! Your affidavit appointment is confirmed. Please bring the original document.",
        )
        post_message(
            SeedRequest(client.portal_user),
            tenant=t,
            client=client,
            sender=client.portal_user,
            appointment=appt,
            body="Thank you, I will bring the original deed with me.",
        )
        self.story_a = {"appointment": appt.pk, "act": act.pk, "identity_check": self.check_a.pk}

    # ------------------------------------------------------------------ matters
    def seed_matters(self):
        t = self.t
        L1 = SeedRequest(self.lawyer1)
        C = self.clients

        def matter(title, category, client, desc, **kw):
            return matter_services.create_matter(
                L1, tenant=t, title=title, category=category, client=client, description=desc, **kw
            )

        # Archived + closed history
        m_arch = matter(
            "Juba Logistics — share transfer", "corporate", self.others[11], "Transfer of 20% shareholding (demo)."
        )
        m_closed = matter(
            "Ayaan W. Demo — tenancy agreement review",
            "property",
            self.others[0],
            "Review of a residential lease (demo).",
        )
        for m in (m_arch, m_closed):
            matter_services.run_conflict_check(L1, tenant=t, matter=m)
            matter_services.assign_lawyer(L1, m, self.lawyer1)
            matter_services.open_matter(L1, m)
            task = MatterTask.objects.create(
                tenant=t,
                matter=m,
                title="Final review",
                assignee=self.lawyer1,
                priority="medium",
                created_by=self.lawyer1,
            )
            matter_services.transition_task(L1, task, "done")
            matter_services.close_matter(L1, m, "All work delivered; client satisfied (demo).")
        m_arch.refresh_from_db()
        matter_services.archive_matter(L1, m_arch)

        # Open matter with an overdue deadline and overdue task
        m_open = matter(
            "Estate of the late M. Demo — succession",
            "probate",
            self.others[3],
            "Succession and distribution of estate assets (demo).",
        )
        MatterParty.objects.create(tenant=t, matter=m_open, name="Heirs of M. Demo", role="related_party")
        matter_services.run_conflict_check(L1, tenant=t, matter=m_open)
        matter_services.assign_lawyer(L1, m_open, self.lawyer1)
        matter_services.open_matter(L1, m_open)
        m_open.team.add(self.assistant)
        for title, prio, due, who in (
            ("Collect death certificate copy", "high", -4, self.assistant),
            ("Draft inventory of assets", "urgent", 3, self.lawyer1),
            ("Notify heirs of hearing", "low", 9, self.assistant),
        ):
            MatterTask.objects.create(
                tenant=t,
                matter=m_open,
                title=title,
                priority=prio,
                assignee=who,
                due_date=timezone.localdate() + timedelta(days=due),
                created_by=self.lawyer1,
            )
        Deadline.objects.create(
            tenant=t,
            matter=m_open,
            title="File succession petition",
            kind="filing",
            due_at=at(-2, 12),
            remind_days_before=3,
            assigned_to=self.lawyer1,
        )
        Deadline.objects.create(
            tenant=t,
            matter=m_open,
            title="Probate court hearing",
            kind="hearing",
            due_at=at(5, 10),
            remind_days_before=3,
            assigned_to=self.lawyer1,
        )
        inv_doc = self.doc(
            L1,
            t,
            "Inventory of estate assets",
            "Draft inventory (synthetic):\n- House (demo)\n" "- Vehicle (demo)\n- Bank account (demo)",
            "inventory-v1.pdf",
            matter=m_open,
            client=m_open.client,
            category=Document.Category.DRAFT,
            folder="Estate/Inventory",
            tags=["inventory", "probate"],
        )
        doc_services.add_version(
            L1,
            inv_doc,
            ContentFile(
                pdf("Inventory of estate assets — v2", "Updated inventory with land plot (demo)."),
                name="inventory-v2.pdf",
            ),
            change_note="Added land plot",
        )

        # STORY B1: matter in conflict_check, clear, lawyer assigned → ready to open live
        m_b1 = matter(
            "Demo Client B — commercial lease dispute",
            "litigation",
            C["B"],
            "STORY B1 — dispute with landlord over lease termination (demo).",
        )
        MatterParty.objects.create(
            tenant=t,
            matter=m_b1,
            name="Hodan Plaza Landlord Demo Ltd",
            role="opposing_party",
            organization="Hodan Plaza Landlord Demo Ltd",
        )
        matter_services.run_conflict_check(L1, tenant=t, matter=m_b1)
        matter_services.assign_lawyer(L1, m_b1, self.lawyer1)

        # STORY B2: open → in review; one task awaiting review, one approval pending; versioned contract
        m_b2 = matter(
            "Kaah Trading Co. — distribution agreement",
            "corporate",
            C["D"],
            "STORY B2 — drafting and negotiating an exclusive distribution agreement (demo).",
        )
        MatterParty.objects.create(
            tenant=t,
            matter=m_b2,
            name="Gulf Supplies Demo FZE",
            role="related_party",
            organization="Gulf Supplies Demo FZE",
        )
        matter_services.run_conflict_check(L1, tenant=t, matter=m_b2)
        matter_services.assign_lawyer(L1, m_b2, self.lawyer1)
        matter_services.open_matter(L1, m_b2)
        m_b2.team.add(self.lawyer2)
        for title, prio in (
            ("Review supplier's draft terms", "high"),
            ("Check exclusivity clause", "medium"),
            ("Agree payment terms with client", "medium"),
        ):
            task = MatterTask.objects.create(
                tenant=t,
                matter=m_b2,
                title=title,
                priority=prio,
                assignee=self.lawyer1,
                created_by=self.lawyer1,
                due_date=timezone.localdate() - timedelta(days=2),
            )
            matter_services.transition_task(L1, task, "in_progress")
            matter_services.transition_task(L1, task, "done")
        review_task = MatterTask.objects.create(
            tenant=t,
            matter=m_b2,
            title="Prepare final agreement for signature",
            priority="urgent",
            assignee=self.lawyer1,
            requires_review=True,
            reviewer=self.lawyer2,
            created_by=self.lawyer1,
            due_date=timezone.localdate() + timedelta(days=2),
            description="Senior partner must review before signing.",
        )
        matter_services.transition_task(L1, review_task, "in_progress")
        matter_services.transition_task(L1, review_task, "in_review")
        contract = self.doc(
            L1,
            t,
            "Exclusive Distribution Agreement",
            "EXCLUSIVE DISTRIBUTION AGREEMENT (synthetic draft v1)\nParties: Kaah Trading Co. (Demo) "
            "and Gulf Supplies Demo FZE.\nTerm: 2 years.",
            "distribution-agreement-v1.pdf",
            matter=m_b2,
            client=C["D"],
            category=Document.Category.CONTRACT,
            folder="Contracts",
            tags=["contract", "distribution"],
            visibility=Document.Visibility.CLIENT_VISIBLE,
        )
        doc_services.add_version(
            L1,
            contract,
            ContentFile(
                pdf(
                    "Exclusive Distribution Agreement — v2",
                    "EXCLUSIVE DISTRIBUTION AGREEMENT (synthetic draft v2)\nChanges: exclusivity limited to Banadir region; "
                    "payment terms 30 days.",
                ),
                name="distribution-agreement-v2.pdf",
            ),
            change_note="Client comments incorporated",
        )
        approval = Approval.objects.create(
            tenant=t,
            matter=m_b2,
            document=contract,
            requested_by=self.lawyer1,
            approver=self.lawyer2,
            title="Approve final distribution agreement (v2)",
        )
        log_event(L1, "approval.requested", approval)
        m_b2.refresh_from_db()
        matter_services.submit_matter_review(L1, m_b2)
        Deadline.objects.create(
            tenant=t,
            matter=m_b2,
            title="Target signing date",
            kind="milestone",
            due_at=at(6, 11),
            remind_days_before=2,
            assigned_to=self.lawyer1,
        )
        post_message(
            L1,
            tenant=t,
            client=C["D"],
            sender=self.lawyer1,
            matter=m_b2,
            body="Version 2 of the distribution agreement is uploaded for your review.",
        )
        post_message(
            SeedRequest(C["D"].portal_user),
            tenant=t,
            client=C["D"],
            sender=C["D"].portal_user,
            matter=m_b2,
            body="Thanks — the payment terms look good to us.",
        )
        post_message(
            L1,
            tenant=t,
            client=C["D"],
            sender=self.lawyer1,
            matter=m_b2,
            is_internal=True,
            body="INTERNAL: Omar to confirm exclusivity wording before we close.",
        )

        # Intake matter + one with a resolved potential conflict
        matter("Demo Client C — employment contract advice", "employment", C["C"], "Initial intake (demo).")
        m_conf = matter(
            "Hiiraan Real Estate — boundary dispute",
            "property",
            self.others[12],
            "Boundary dispute with a neighbouring plot owner (demo).",
        )
        MatterParty.objects.create(tenant=t, matter=m_conf, name="Ayaan W. Demo", role="opposing_party")
        chk = matter_services.run_conflict_check(L1, tenant=t, matter=m_conf)
        if chk.status == "potential_conflict":
            matter_services.resolve_conflict(
                L1, chk, "Former client on an unrelated lease matter; no conflict " "after review (demo)."
            )
        self.story_b = {
            "open_ready": m_b1.matter_number,
            "close_ready": m_b2.matter_number,
            "review_task": review_task.pk,
            "approval": approval.pk,
        }
        self.counts["matters"] = 7

    # ------------------------------------------------------------------ billing
    def seed_invoices(self):
        t, C = self.t, self.clients
        A = SeedRequest(self.admin)
        L1 = SeedRequest(self.lawyer1)
        due = timezone.localdate() + timedelta(days=14)
        # Paid (client pays in the portal, test mode)
        inv = billing.create_invoice(
            A,
            tenant=t,
            client=C["B"],
            due_date=due,
            lines=[
                {"service": self.svc["affidavit"], "quantity": Decimal("1")},
                {"service": self.svc["certified_copy"], "quantity": Decimal("3")},
            ],
        )
        billing.issue_invoice(A, inv)
        billing.pay_invoice(SeedRequest(C["B"].portal_user), inv, method="mobile_money_demo")
        # Partially paid — legal fees for Story B2
        m_b2 = C["D"].matters.get(title__startswith="Kaah Trading")
        inv = billing.create_invoice(
            L1,
            tenant=t,
            client=C["D"],
            matter=m_b2,
            due_date=due,
            lines=[
                {"service": self.svc["consult"], "quantity": Decimal("6"), "discount_percent": Decimal("10")},
                {
                    "description": "Courier and printing (demo)",
                    "unit_price": Decimal("15.00"),
                    "tax_rate": Decimal("0"),
                },
            ],
        )
        billing.issue_invoice(L1, inv)
        billing.pay_invoice(SeedRequest(C["D"].portal_user), inv, amount=Decimal("120.00"), method="card_demo")
        # Unpaid & overdue
        inv = billing.create_invoice(
            A,
            tenant=t,
            client=C["C"],
            due_date=timezone.localdate() - timedelta(days=5),
            lines=[{"service": self.svc["acknowledgment"]}],
        )
        billing.issue_invoice(A, inv)
        # Unpaid, Story A fee
        inv = billing.create_invoice(
            A, tenant=t, client=C["A"], due_date=due, appointment=C["A"].appointments.get(notes__startswith="STORY A")
        )
        billing.issue_invoice(A, inv)
        # Refunded
        inv = billing.create_invoice(
            A, tenant=t, client=self.others[1], due_date=due, lines=[{"service": self.svc["land"]}]
        )
        billing.issue_invoice(A, inv)
        billing.pay_invoice(A, inv, method="cash")
        billing.refund_invoice(A, inv, reason="Appointment cancelled by the office (demo).")
        # Paid by other clients (revenue history)
        for c in self.verified_clients[3:8]:
            inv = billing.create_invoice(
                A, tenant=t, client=c, due_date=due, lines=[{"service": self.rng.choice(list(self.svc.values()))}]
            )
            billing.issue_invoice(A, inv)
            billing.pay_invoice(A, inv, method=self.rng.choice(["cash", "card_demo", "mobile_money_demo"]))
        # Draft
        billing.create_invoice(
            L1, tenant=t, client=self.others[12], lines=[{"service": self.svc["consult"], "quantity": Decimal("2")}]
        )
        from billing.models import Invoice

        self.counts["invoices"] = Invoice.objects.filter(tenant=t).count()

    def seed_document_requests(self):
        t, C = self.t, self.clients
        A = SeedRequest(self.assistant)
        dr = DocumentRequest.objects.create(
            tenant=t,
            client=C["C"],
            title="Copy of employment contract",
            description="Please upload your current employment contract (PDF).",
            category="supporting",
            requested_by=self.assistant,
            due_date=timezone.localdate() + timedelta(days=5),
            matter=C["C"].matters.first(),
        )
        log_event(A, "document_request.created", dr)
        dr2 = DocumentRequest.objects.create(
            tenant=t,
            client=C["B"],
            title="Signed lease agreement",
            category="original_document",
            requested_by=self.assistant,
        )
        log_event(A, "document_request.created", dr2)
        doc = self.doc(
            SeedRequest(C["B"].portal_user),
            t,
            "Signed lease agreement (demo)",
            "Synthetic lease.",
            "lease.pdf",
            client=C["B"],
            category=Document.Category.ORIGINAL_DOCUMENT,
            visibility=Document.Visibility.CLIENT_VISIBLE,
        )
        doc_services.fulfil_document_request(SeedRequest(C["B"].portal_user), dr2, doc)

    # ------------------------------------------------------------------ tenant 2 (isolation proof)
    def seed_horizon(self):
        t = Tenant.objects.create(
            name="Horizon Legal Partners", slug="horizon", plan=Tenant.Plan.STANDARD, jurisdiction_settings=JURISDICTION
        )
        office = Office.objects.create(
            tenant=t, name="Horizon Hargeisa Office", timezone="Africa/Mogadishu", address="DEMO address, Hargeisa"
        )
        U = lambda role, local, name: self.user(t, office, role, f"{local}@horizon.example.com", name)
        admin = U("firm_admin", "admin", "Horizon Admin (Demo)")
        notary = U("notary", "notary", "Horizon Notary (Demo)")
        lawyer = U("lawyer", "lawyer", "Horizon Lawyer (Demo)")
        cu = U("client", "client", "Horizon Demo Client")
        client = Client.objects.create(
            tenant=t, full_name=cu.full_name, email=cu.email, portal_user=cu, address="DEMO address, Hargeisa"
        )
        svc = Service.objects.create(
            tenant=t,
            name="Affidavit",
            category="affidavit",
            base_price=Decimal("30.00"),
            tax_rate=Decimal("0"),
            required_documents=["identity"],
            modes=["in_person"],
        )
        for wd in WORK_WEEK:
            Availability.objects.create(
                tenant=t, notary=notary, office=office, weekday=wd, start_time=time(8, 0), end_time=time(16, 0)
            )
        start = at(2, 10) if at(2, 10).weekday() in WORK_WEEK else at(3, 10)
        Appointment.objects.create(
            tenant=t,
            client=client,
            service=svc,
            office=office,
            notary=notary,
            start_at=start,
            end_at=start + timedelta(minutes=30),
            status="confirmed",
            fee=svc.base_price,
            confirmed_by=admin,
            confirmed_at=timezone.now(),
        )
        req = SeedRequest(lawyer)
        m = matter_services.create_matter(
            req,
            tenant=t,
            title="Horizon — confidential merger (isolation test)",
            category="corporate",
            client=client,
            description="Must never be visible " "to Benadir users.",
        )
        self.doc(
            req,
            t,
            "Horizon confidential memo",
            "Synthetic confidential memo of tenant 2.",
            "memo.pdf",
            matter=m,
            client=client,
            is_sensitive=True,
        )
        inv = billing.create_invoice(req, tenant=t, client=client, lines=[{"service": svc}])
        billing.issue_invoice(req, inv)
        billing.pay_invoice(req, inv)


def seed_demo_data(log=print):
    s = Seeder(log)
    s.run()
    return s


def demo_data_exists():
    return Tenant.objects.filter(slug__in=DEMO_TENANT_SLUGS).exists()


def restore_missing_demo_files(log=print):
    """Re-create demo document files that are missing from storage (D79).

    Hosts without a persistent disk (Render free) lose MEDIA_ROOT on every restart/redeploy while the database keeps
    the DocumentVersion rows. For the synthetic demo tenants only, each missing file is replaced by a clearly labelled
    placeholder PDF at the same path so previews/downloads keep working. Real tenants are never touched.
    """
    from django.core.files.storage import default_storage

    from documents.models import DocumentVersion

    restored = 0
    versions = DocumentVersion.objects.filter(tenant__slug__in=DEMO_TENANT_SLUGS).select_related("document")
    for v in versions.iterator():
        name = v.file.name
        if not name or default_storage.exists(name):
            continue
        body = (
            f"The original demo file for '{v.document.title}' (version {v.version_number}) was not on disk: the free "
            "hosting tier has no persistent storage, so files are lost when the server restarts. This placeholder was "
            "generated automatically. Run `manage.py reset_demo --yes --reseed` to regenerate the full demo set."
        )
        content = pdf(v.document.title, body) if v.mime_type == "application/pdf" else body.encode()
        saved = default_storage.save(name, ContentFile(content))
        if saved != name:  # storage picked another name; point the row at it (metadata only, not a new version)
            DocumentVersion.objects.filter(pk=v.pk).update(file=saved)
        restored += 1
    if restored:
        log(f"Restored {restored} missing demo file(s) with placeholders.")
    return restored
