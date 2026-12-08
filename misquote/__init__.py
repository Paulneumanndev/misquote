"""misquote: catch invented and altered quotes in AI-written and human-written text."""
from .core import Quote, Report, Result, check, extract

__all__ = ["Quote", "Report", "Result", "check", "extract"]
__version__ = "0.1.1"
