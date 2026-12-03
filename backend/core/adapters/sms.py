import logging
import uuid

from .base import AdapterResult, SMSAdapter

logger = logging.getLogger(__name__)


class DemoSMSAdapter(SMSAdapter):
    """Logs the message instead of sending it. No real SMS is ever delivered."""

    def send(self, *, to, body):
        ref = f"DEMO-SMS-{uuid.uuid4().hex[:10].upper()}"
        logger.info("[DEMO SMS] to=%s ref=%s body=%s", to, ref, body)
        return AdapterResult(success=True, reference=ref, message="Logged only (demo SMS).")


def get_sms_adapter() -> SMSAdapter:
    return DemoSMSAdapter()
