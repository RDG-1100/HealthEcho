"""Domain and integration exceptions for HealthEcho."""


class HealthEchoError(RuntimeError):
    """Base exception for HealthEcho backend errors."""


class ConfigurationError(HealthEchoError):
    """Raised when required service configuration is missing."""


class ConversationCapacityError(HealthEchoError):
    """Raised when in-memory conversation storage reaches capacity."""


class SarvamProviderError(HealthEchoError):
    """Raised when calling the Sarvam AI provider fails."""

    def __init__(self, message: str, *, is_transient: bool = False) -> None:
        super().__init__(message)
        self.is_transient = is_transient


class SarvamTimeoutError(SarvamProviderError):
    """Raised when a Sarvam AI request times out."""

    def __init__(self, message: str = "Sarvam request timed out.") -> None:
        super().__init__(message, is_transient=True)


class SarvamResponseError(ValueError):
    """Raised when Sarvam AI returns an unusable or malformed response."""


class ConversationAgentError(HealthEchoError):
    """Raised when the conversation agent fails to produce a valid decision."""


class SafetyEvaluationError(HealthEchoError):
    """Raised when deterministic safety evaluation fails unexpectedly."""
