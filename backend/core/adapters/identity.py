import uuid

from .base import AdapterResult, IdentityVerificationAdapter


class DemoIdentityAdapter(IdentityVerificationAdapter):
    """SIMULATED identity verification. Accepts any synthetic ID starting with 'DEMO-ID-'; rejects everything else."""

    def verify(self, *, id_type, id_number, full_name):
        ok = str(id_number).upper().startswith("DEMO-ID-")
        return AdapterResult(
            success=ok,
            reference=f"DEMO-IDV-{uuid.uuid4().hex[:10].upper()}",
            message="Simulated verification passed (demo only)."
            if ok
            else "Simulated verification failed: only synthetic DEMO-ID-* numbers are accepted.",
            data={"id_type": id_type, "method": "demo_simulated"},
        )


def get_identity_adapter() -> IdentityVerificationAdapter:
    return DemoIdentityAdapter()
