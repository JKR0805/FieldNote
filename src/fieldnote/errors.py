"""Exception types."""


class FieldnoteError(Exception):
    """Base class for all package errors."""


class ManifestError(FieldnoteError):
    """The corpus manifest is malformed."""


class IngestError(FieldnoteError):
    """A document could not be ingested."""


class GoldSetError(FieldnoteError):
    """The gold set violates its invariants."""


class ProviderTimeout(FieldnoteError):
    """The LLM provider timed out after retries."""


class ProviderQuotaExhausted(FieldnoteError):
    """The provider kept refusing with rate-limit errors; stop and resume later."""
