"""Integration boundary (PDF §8). Real providers are out of scope; all shipped adapters are clearly-labelled mocks.

Every result produced by a mock adapter carries is_demo=True and must be persisted with is_demo / is_test_mode flags.
Nothing here confers legal validity.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class AdapterResult:
    success: bool
    reference: str
    is_demo: bool = True
    provider: str = "DEMO"
    message: str = ""
    data: dict = field(default_factory=dict)


class IdentityVerificationAdapter(ABC):
    @abstractmethod
    def verify(self, *, id_type: str, id_number: str, full_name: str) -> AdapterResult: ...


class SMSAdapter(ABC):
    @abstractmethod
    def send(self, *, to: str, body: str) -> AdapterResult: ...


class PaymentAdapter(ABC):
    @abstractmethod
    def charge(self, *, amount, currency: str, reference: str) -> AdapterResult: ...

    @abstractmethod
    def refund(self, *, amount, currency: str, original_reference: str) -> AdapterResult: ...


class ESignatureAdapter(ABC):
    @abstractmethod
    def sign(self, *, document_sha256: str, signer_name: str, signer_role: str) -> AdapterResult: ...
