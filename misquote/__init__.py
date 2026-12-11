"""misquote: catch invented and altered quotes in AI-written and human-written text."""
from .cite import check_links
from .core import Quote, Report, Result, check, extract
from .names import check_names

__all__ = ["Quote", "Report", "Result", "check", "check_links", "check_names", "extract"]
__version__ = "0.2.0"
