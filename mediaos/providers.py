from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum


class CostClass(str, Enum):
    FREE = "free"
    PAID = "paid"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class ProviderPolicy:
    cost: CostClass
    terms_reviewed: bool
    commercial_use_allowed: bool
    user_approved: bool = False


@dataclass(frozen=True)
class ProviderDescriptor:
    provider_id: str
    media_type: str
    availability: str
    cost: CostClass
    terms_reviewed: bool
    commercial_use_allowed: bool
    notes: str = ""


class ProviderBlocked(RuntimeError):
    pass


class VideoProvider(ABC):
    """Adapter contract; implementations must not hide costs or licence limits."""

    provider_id: str

    @abstractmethod
    def generate(self, prompt: str, duration_seconds: int, references: list[str] | None = None):
        raise NotImplementedError

    @abstractmethod
    def status(self, job_id: str):
        raise NotImplementedError

    @abstractmethod
    def fetch_result(self, job_id: str):
        raise NotImplementedError


class ImageProvider(ABC):
    """Replaceable image-generation adapter. No provider is active by default."""

    provider_id: str

    @abstractmethod
    def generate(self, prompt: str, negative_prompt: str = "", references: list[str] | None = None):
        raise NotImplementedError

    @abstractmethod
    def status(self, job_id: str):
        raise NotImplementedError

    @abstractmethod
    def fetch_result(self, job_id: str):
        raise NotImplementedError


def assert_provider_allowed(policy: ProviderPolicy) -> None:
    if policy.cost != CostClass.FREE and not policy.user_approved:
        raise ProviderBlocked("Paid or unknown-cost provider requires explicit user approval.")
    if not policy.terms_reviewed:
        raise ProviderBlocked("Provider terms have not been reviewed.")
    if not policy.commercial_use_allowed:
        raise ProviderBlocked("Commercial use has not been confirmed.")
