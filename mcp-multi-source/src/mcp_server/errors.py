from enum import Enum
from typing import Any, Optional

class SourceErrorCode(str, Enum):
    RATE_LIMITED        = "rate_limited"
    AUTH_EXPIRED        = "auth_expired"
    NOT_FOUND           = "not_found"
    UPSTREAM_DOWN       = "upstream_down"
    PERMISSION_DENIED   = "permission_denied"
    VALIDATION          = "validation"
    UNKNOWN             = "unknown"
    
class SourceError(Exception):
    def __init__(
        self, 
        source: str,
        code: SourceErrorCode,
        message: str,
        details: Optional[dict[str, Any]] = None,
    ):
        self.source     = source
        self.code       = code
        self.message    = message
        self.details    = details or {}
        super().__init__(f"[{source}] {code}: {message}")
        
    def to_tool_result(self) -> dict:
        """Return a model-friendly structured error."""
        return {
            "ok": False,
            "source": self.source,
            "error_code": self.code.value,
            "message": self.message,
            "details": self.details
        }