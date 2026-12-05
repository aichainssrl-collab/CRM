"""Fixture condivise per la suite backend."""
import pytest

from app.limiter import limiter


@pytest.fixture(autouse=True)
def _reset_rate_limiter():
    """
    Azzera il rate limiter prima di ogni test.

    I limiti (es. 5/min sui form pubblici) sono per IP: senza reset i test
    che invocano lo stesso endpoint si bloccano a vicenda.
    """
    limiter.reset()
    yield
