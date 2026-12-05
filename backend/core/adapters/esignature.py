import uuid

from .base import AdapterResult, ESignatureAdapter


class DemoESignatureAdapter(ESignatureAdapter):
    """DEMO e-signature. Produces a reference only. NOT a legally compliant electronic signature
    and NOT remote online notarization."""

    def sign(self, *, document_sha256, signer_name, signer_role):
        return AdapterResult(
            success=True,
            reference=f"DEMO-ESIG-{uuid.uuid4().hex[:10].upper()}",
            message="Demo e-signature — no legal validity.",
            data={
                "document_sha256": document_sha256,
                "signer_name": signer_name,
                "signer_role": signer_role,
                "legally_compliant": False,
            },
        )


def get_esignature_adapter() -> ESignatureAdapter:
    return DemoESignatureAdapter()
