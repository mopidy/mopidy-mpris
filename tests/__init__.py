from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from mopidy.models import Track
    from mopidy.testing import DummyServer


def add_to_tracklist(server: DummyServer, *tracks: Track) -> None:
    """Put tracks in the dummy library, and add them to the tracklist by URI."""
    server.backend.add_tracks(*tracks).get()
    server.core.tracklist.add(uris=[track.uri for track in tracks]).get()
