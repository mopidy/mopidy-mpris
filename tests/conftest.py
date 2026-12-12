from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from mopidy.testing import DummyServer

if TYPE_CHECKING:
    from collections.abc import Generator


@pytest.fixture
def server() -> Generator[DummyServer]:
    with DummyServer() as server:
        yield server
