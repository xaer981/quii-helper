"""Read-only views of device status, separate from transport failures."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import ClassVar

from quii_helper.support.error_codes import (
    DEVICE_CGI_ERROR_CODES,
    VendorErrorInfo,
)


@dataclass(frozen=True)
class DeviceErrorInfo:
    """Command-specific details for a nonzero device status.

    Attributes:
        code: Original numeric device code, not an SDK equivalent.
        name: Symbolic name or UNKNOWN_DEVICE_ERROR for an unmapped code.
        message: Short English description without raw response data.
    """

    code: int
    name: str
    message: str

    def __str__(self) -> str:
        """Format the device code and description for display."""
        return f"[{self.code}] {self.message}"


class DeviceResult:
    """Share status properties without changing dataclass fields or ordering."""

    error: int
    _error_codes: ClassVar[Mapping[int, VendorErrorInfo]] = {}

    @property
    def success(self) -> bool:
        """Whether the device reported a zero command status."""
        return self.error == 0

    @property
    def error_info(self) -> DeviceErrorInfo | None:
        """Return details for a nonzero device code, otherwise None."""
        if self.error == 0:
            return None
        info = self._error_codes.get(self.error)
        if info is None:
            return DeviceErrorInfo(
                self.error, "UNKNOWN_DEVICE_ERROR", "Unknown device error."
            )
        text = info.description
        message = text[0].upper() + text[1:] + "."
        return DeviceErrorInfo(self.error, info.name, message)


class CgiResult(DeviceResult):
    """Interpret only raw CGI codes, never a same-numbered SDK fallback."""

    _error_codes = DEVICE_CGI_ERROR_CODES
