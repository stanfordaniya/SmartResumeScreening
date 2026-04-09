# parsing/exceptions.py
"""
Custom exception classes for the parsing module.
Provides specific error types for better error handling and debugging.
"""


class ParsingException(Exception):
    """Base exception for all parsing-related errors"""
    pass


class FileValidationError(ParsingException):
    """Raised when a file doesn't exist, is invalid, or cannot be read"""
    pass


class ExtractionError(ParsingException):
    """Raised when text extraction from a file fails"""
    pass


class OCRError(ParsingException):
    """Raised when OCR processing fails"""
    pass


class ValidationError(ParsingException):
    """Raised when parsed data validation fails"""
    pass