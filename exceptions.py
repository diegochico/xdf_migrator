"""
XDF Migration Tool Custom Exceptions

This module defines custom exceptions for better error handling and debugging.
"""

from typing import Optional


class XDFMigrationError(Exception):
    """Base exception for XDF migration operations."""

    def __init__(self, message: str, element_id: Optional[str] = None, address: Optional[int] = None):
        self.element_id = element_id
        self.address = address
        super().__init__(message)

    def __str__(self) -> str:
        parts = [super().__str__()]
        if self.element_id:
            parts.append(f"Element ID: {self.element_id}")
        if self.address:
            parts.append(f"Address: 0x{self.address:X}")
        return " | ".join(parts)


class FileError(XDFMigrationError):
    """Raised when file operations fail."""
    pass


class ParseError(XDFMigrationError):
    """Raised when parsing operations fail."""
    pass


class ValidationError(XDFMigrationError):
    """Raised when validation fails."""
    pass


class PatternMatchError(XDFMigrationError):
    """Raised when pattern matching fails."""
    pass


class AxisLinkError(XDFMigrationError):
    """Raised when axis linking operations fail."""
    pass


class ConfigurationError(XDFMigrationError):
    """Raised when configuration is invalid."""
    pass


class BinaryAnalysisError(XDFMigrationError):
    """Raised when binary analysis fails."""
    pass


def handle_exceptions(func):
    """Decorator for consistent exception handling."""
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except XDFMigrationError:
            # Re-raise our custom exceptions
            raise
        except Exception as e:
            # Convert unexpected exceptions to our base exception
            raise XDFMigrationError(f"Unexpected error in {func.__name__}: {str(e)}") from e
    return wrapper
