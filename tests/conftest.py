from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from mopidy.testing import DummyServer

if TYPE_CHECKING:
    from collections.abc import Generator

    from mopidy.models import TlTrack, Track

    from tests import AddToTracklist


@pytest.fixture
def server() -> Generator[DummyServer]:
    with DummyServer() as server:
        yield server


@pytest.fixture
def add_to_tracklist(server: DummyServer) -> AddToTracklist:
    """Put tracks in the dummy library, and add them to the tracklist by URI."""

    def add(*tracks: Track) -> list[TlTrack]:
        server.backend.add_tracks(*tracks).get()
        return server.core.tracklist.add(uris=[track.uri for track in tracks]).get()

    return add
