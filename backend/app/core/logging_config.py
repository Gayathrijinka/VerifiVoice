"""Structured logging configuration for VerifiVoice."""

import logging
import sys


def configure_logging(level: str = "INFO") -> logging.Logger:
    """Configure root application logger with consistent formatting."""
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    logger = logging.getLogger("verifivoice")
    logger.setLevel(numeric_level)

    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setLevel(numeric_level)
        formatter = logging.Formatter(
            fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
            datefmt="%Y-%m-%dT%H:%M:%SZ",
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)
        logger.propagate = False

    return logger


def get_logger(name: str) -> logging.Logger:
    """Return a child logger under the verifivoice namespace."""
    return logging.getLogger(f"verifivoice.{name}")
