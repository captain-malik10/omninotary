import hashlib
import os
import re
import zipfile

from django.conf import settings
from django.core import signing
from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from audit.services import log_event
from core import roles
from core.exceptions import WorkflowError

from .models import Document, DocumentRequest, DocumentVersion, Template

DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
EXTENSION_MIME = {
    "pdf": "application/pdf",
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "docx": DOCX_MIME,
}
INLINE_MIME = {"application/pdf", "image/png", "image/jpeg"}
SIGNER_SALT = "omninotary.documents.download"


# ---------------------------------------------------------------- validation
def sniff_mime(uploaded):
    """Detect the real type from magic bytes (never trust the client-provided content type)."""
    pos = uploaded.tell() if hasattr(uploaded, "tell") else 0
    uploaded.seek(0)
    head = uploaded.read(8)
    mime = None
    if head.startswith(b"%PDF-"):
        mime = "application/pdf"
    elif head.startswith(b"\x89PNG\r\n\x1a\n"):
        mime = "image/png"
    elif head.startswith(b"\xff\xd8\xff"):
        mime = "image/jpeg"
    elif head.startswith(b"PK\x03\x04"):
        uploaded.seek(0)
        try:
            with zipfile.ZipFile(uploaded) as zf:
                if "word/document.xml" in zf.namelist():
                    mime = DOCX_MIME
        except zipfile.BadZipFile:
            mime = None
    uploaded.seek(pos)
    return mime


def validate_upload(uploaded):
    """Extension allow-list, real MIME type must match the extension, max size (settings.UPLOAD_MAX_BYTES)."""
    if uploaded is None:
        raise ValidationError({"file": "A file is required."})
    name = os.path.basename(uploaded.name or "")
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in EXTENSION_MIME:
        raise ValidationError({"file": f"File type '.{ext}' is not allowed. Allowed: pdf, png, jpg, jpeg, docx."})
    max_bytes = settings.UPLOAD_MAX_BYTES
    if uploaded.size > max_bytes:
        raise ValidationError({"file": f"File is too large ({uploaded.size} bytes). Maximum is {max_bytes} bytes."})
    if uploaded.size == 0:
        raise ValidationError({"file": "File is empty."})
    real = sniff_mime(uploaded)
    if real != EXTENSION_MIME[ext]:
        raise ValidationError({"file": "File content does not match its extension (detected " f"{real or 'unknown'})."})
    return real


def _sha256(uploaded):
    h = hashlib.sha256()
    uploaded.seek(0)
    for chunk in uploaded.chunks() if hasattr(uploaded, "chunks") else [uploaded.read()]:
        h.update(chunk)
    uploaded.seek(0)
    return h.hexdigest()


def parse_tags(value):
    if value in (None, ""):
        return []
    if isinstance(value, str):
        value = [value]
    parts = [p for item in value for p in str(item).split(",")]
    return sorted({p.strip().lower()[:50] for p in parts if p.strip()})


# ---------------------------------------------------------------- versions
@transaction.atomic
def add_version(request, document, uploaded, change_note="", user=None, mime=None):
    """Append a new immutable DocumentVersion (never overwrites; PDF §3)."""
    user = user or getattr(request, "user", None)
    mime = mime or validate_upload(uploaded)
    doc = Document.objects.select_for_update().get(pk=document.pk)
    number = doc.current_version_number + 1
    version = DocumentVersion(
        tenant=doc.tenant,
        document=doc,
        version_number=number,
        original_filename=os.path.basename(uploaded.name)[:255],
        size_bytes=uploaded.size,
        mime_type=mime,
        sha256=_sha256(uploaded),
        uploaded_by=user if user and user.is_authenticated else None,
        change_note=change_note[:500],
    )
    version.file.save(uploaded.name, uploaded, save=False)
    version.save()
    doc.current_version_number = number
    doc.save(update_fields=["current_version_number", "updated_at"])
    document.current_version_number = number
    log_event(
        request,
        "document.version_added",
        doc,
        metadata={"version": number, "sha256": version.sha256, "size": version.size_bytes},
        actor=user,
    )
    return version


@transaction.atomic
def create_document(request, *, tenant, uploaded, title=None, user=None, change_note="", **fields):
    mime = validate_upload(uploaded)
    user = user or getattr(request, "user", None)
    doc = Document.objects.create(
        tenant=tenant,
        title=(title or os.path.basename(uploaded.name))[:255],
        uploaded_by=user if user and user.is_authenticated else None,
        **fields,
    )
    log_event(request, "document.created", doc, actor=user, metadata={"category": doc.category})
    version = add_version(request, doc, uploaded, change_note=change_note or "Initial upload", user=user, mime=mime)
    return doc, version


@transaction.atomic
def create_generated_document(request, *, tenant, title, pdf_bytes, filename, user=None, **fields):
    """Store server-generated PDFs (templates, receipts) as a Document + version."""
    upload = ContentFile(pdf_bytes, name=filename)
    return create_document(request, tenant=tenant, uploaded=upload, title=title, user=user, **fields)


# ---------------------------------------------------------------- access control
def _matter_privileged(user, matter):
    if matter is None:
        return True
    if user.role_id == roles.FIRM_ADMIN or matter.responsible_lawyer_id == user.pk:
        return True
    return matter.team.filter(pk=user.pk).exists()


def can_access_document(user, doc):
    if not user or not user.is_authenticated:
        return False
    if user.role_id == roles.PLATFORM_ADMIN:
        return True
    if doc.tenant_id != user.tenant_id:
        return False
    if user.role_id == roles.CLIENT:
        return (
            doc.visibility == Document.Visibility.CLIENT_VISIBLE
            and doc.client_id is not None
            and doc.client.portal_user_id == user.pk
        )
    sensitive = doc.is_sensitive or (doc.matter_id and doc.matter.is_sensitive)
    if not sensitive:
        return True
    if user.role_id == roles.FIRM_ADMIN:
        return True
    if doc.matter_id:
        return _matter_privileged(user, doc.matter)
    if doc.act_id and doc.act.notary_id == user.pk:
        return True
    if user.role_id == roles.NOTARY and doc.category == Document.Category.IDENTITY:
        return True  # notaries review identity evidence
    return doc.uploaded_by_id == user.pk


def visible_documents(user, qs):
    """Queryset version of can_access_document (tenant filtering is done by the mixin)."""
    if user.role_id == roles.PLATFORM_ADMIN:
        return qs
    if user.role_id == roles.CLIENT:
        return qs.filter(visibility=Document.Visibility.CLIENT_VISIBLE, client__portal_user=user)
    if user.role_id == roles.FIRM_ADMIN:
        return qs
    sensitive = Q(is_sensitive=True) | Q(matter__is_sensitive=True)
    allowed_sensitive = (
        Q(matter__responsible_lawyer=user) | Q(matter__team=user) | Q(uploaded_by=user) | Q(act__notary=user)
    )
    if user.role_id == roles.NOTARY:
        allowed_sensitive |= Q(category=Document.Category.IDENTITY, matter__isnull=True)
    return qs.filter(~sensitive | allowed_sensitive).distinct()


# ---------------------------------------------------------------- signed URLs
def make_download_token(user, version, disposition="attachment"):
    if disposition == "inline" and version.mime_type not in INLINE_MIME:
        disposition = "attachment"
    return signing.TimestampSigner(salt=SIGNER_SALT).sign_object({"v": version.pk, "d": disposition, "u": user.pk})


def make_download_url(request, user, version, disposition="attachment"):
    token = make_download_token(user, version, disposition)
    path = reverse("document-file", kwargs={"token": token})
    return request.build_absolute_uri(path) if request is not None else path


def resolve_download_token(token):
    try:
        data = signing.TimestampSigner(salt=SIGNER_SALT).unsign_object(token, max_age=settings.SIGNED_URL_MAX_AGE)
    except signing.SignatureExpired:
        raise WorkflowError("link_expired", "This download link has expired. Request a new one.", status_code=410)
    except signing.BadSignature:
        raise WorkflowError("invalid_link", "Invalid download link.", status_code=403)
    try:
        version = DocumentVersion.objects.select_related("document").get(pk=data["v"])
    except DocumentVersion.DoesNotExist:
        raise WorkflowError("not_found", "File not found.", status_code=404)
    return version, data.get("d", "attachment"), data.get("u")


# ---------------------------------------------------------------- document requests
@transaction.atomic
def fulfil_document_request(request, doc_request, document):
    if doc_request.status != DocumentRequest.Status.REQUESTED:
        raise WorkflowError("invalid_transition", f"Document request is already {doc_request.status}.")
    if document.tenant_id != doc_request.tenant_id or (
        document.client_id and document.client_id != doc_request.client_id
    ):
        raise ValidationError({"document": "Document does not belong to this client."})
    doc_request.status = DocumentRequest.Status.FULFILLED
    doc_request.fulfilled_document = document
    doc_request.fulfilled_at = timezone.now()
    doc_request.save(update_fields=["status", "fulfilled_document", "fulfilled_at", "updated_at"])
    log_event(request, "document_request.fulfilled", doc_request, metadata={"document": document.pk})
    from comms.models import Notification
    from comms.services import notify

    if doc_request.requested_by_id:
        notify(
            doc_request.requested_by,
            tenant=doc_request.tenant,
            type=Notification.Type.DOCUMENT_REQUEST,
            title=f"Document received: {doc_request.title}",
            link=f"/documents/{document.pk}",
        )
    return doc_request


# ---------------------------------------------------------------- templates
PLACEHOLDER = re.compile(r"\{\{\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*\}\}")


def render_template(template, values):
    values = values or {}
    missing = [
        f["name"] for f in (template.fields or []) if f.get("required") and not str(values.get(f["name"], "")).strip()
    ]
    if missing:
        raise ValidationError({"values": f"Missing required fields: {', '.join(missing)}"})
    unknown = []

    def repl(m):
        key = m.group(1)
        if key in values:
            return str(values[key])
        unknown.append(key)
        return m.group(0)

    text = PLACEHOLDER.sub(repl, template.body)
    return text, sorted(set(unknown))


@transaction.atomic
def submit_template_for_review(request, template, approver):
    from matters.models import Approval

    if template.status not in (Template.Status.DRAFT,):
        raise WorkflowError("invalid_transition", f"Template is {template.status}; only drafts can be submitted.")
    template.status = Template.Status.IN_REVIEW
    template.save(update_fields=["status", "updated_at"])
    approval = Approval.objects.create(
        tenant=template.tenant,
        template=template,
        requested_by=request.user,
        approver=approver,
        title=f"Template review: {template.name}",
    )
    log_event(request, "template.submitted_for_review", template, metadata={"approval": approval.pk})
    return approval


def export_template_pdf(request, template, values, *, title=None, client=None, matter=None, act=None):
    from core.pdf import render_text_pdf

    if template.status != Template.Status.APPROVED:
        raise WorkflowError("template_not_approved", "Only approved templates can be exported as final PDF.")
    text, unknown = render_template(template, values)
    if unknown:
        raise ValidationError({"values": f"Missing values for placeholders: {', '.join(unknown)}"})
    title = title or template.name
    pdf = render_text_pdf(
        title, text, meta_lines=[f"Template: {template.name} v{template.version}", f"Firm: {template.tenant.name}"]
    )
    doc, version = create_generated_document(
        request,
        tenant=template.tenant,
        title=title,
        pdf_bytes=pdf,
        filename=f"{re.sub(r'[^a-zA-Z0-9]+', '-', title).strip('-').lower() or 'document'}.pdf",
        category=Document.Category.FINAL,
        client=client,
        matter=matter,
        act=act,
        tags=["generated", f"template-{template.pk}"],
    )
    log_event(request, "template.exported_pdf", template, metadata={"document": doc.pk, "version": version.pk})
    return doc, version
