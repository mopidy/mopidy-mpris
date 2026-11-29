from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from gi.repository import GLib
from mopidy.models import Album, Artist, Image, Track
from mopidy.types import PlaybackState, Uri

from mopidy_mpris.player import Player

if TYPE_CHECKING:
    from mopidy.testing import DummyServer

    from tests import AddToTracklist

PLAYING = PlaybackState.PLAYING
PAUSED = PlaybackState.PAUSED
STOPPED = PlaybackState.STOPPED


@pytest.fixture
def player(server: DummyServer) -> Player:
    return Player(server.config, server.core)


@pytest.mark.parametrize(
    ("state", "expected"),
    [(PLAYING, "Playing"), (PAUSED, "Paused"), (STOPPED, "Stopped")],
)
def test_get_playback_status(
    add_to_tracklist: AddToTracklist,
    server: DummyServer,
    player: Player,
    state: PlaybackState,
    expected: str,
) -> None:
    add_to_tracklist(Track(uri="dummy:a"))
    if state != STOPPED:
        server.core.playback.play().get()
    if state == PAUSED:
        server.core.playback.pause().get()

    assert player.PlaybackStatus == expected


@pytest.mark.parametrize(
    ("repeat", "single", "expected"),
    [
        (False, False, "None"),
        (False, True, "None"),
        (True, False, "Playlist"),
        (True, True, "Track"),
    ],
)
def test_get_loop_status(
    server: DummyServer, player: Player, repeat: bool, single: bool, expected: str
) -> None:
    server.core.tracklist.set_repeat(repeat)
    server.core.tracklist.set_single(single)

    assert player.LoopStatus == expected


@pytest.mark.parametrize(
    ("status", "expected_repeat", "expected_single"),
    [("None", False, False), ("Track", True, True), ("Playlist", True, False)],
)
def test_set_loop_status(
    server: DummyServer,
    player: Player,
    status: str,
    expected_repeat: bool,
    expected_single: bool,
) -> None:
    player.LoopStatus = status

    assert server.core.tracklist.get_repeat().get() is expected_repeat
    assert server.core.tracklist.get_single().get() is expected_single


def test_set_loop_status_is_ignored_if_can_control_is_false(
    server: DummyServer, player: Player
) -> None:
    player._CanControl = False
    server.core.tracklist.set_repeat(True)
    server.core.tracklist.set_single(True)

    player.LoopStatus = "None"

    assert server.core.tracklist.get_repeat().get() is True
    assert server.core.tracklist.get_single().get() is True


def test_get_rate_is_greater_or_equal_than_minimum_rate(player: Player) -> None:
    assert player.Rate >= player.MinimumRate


def test_get_rate_is_less_or_equal_than_maximum_rate(player: Player) -> None:
    assert player.Rate <= player.MaximumRate


def test_set_rate_to_zero_pauses_playback(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    add_to_tracklist(Track(uri="dummy:a"), Track(uri="dummy:b"))
    server.core.playback.play().get()
    assert server.core.playback.get_state().get() == PLAYING

    player.Rate = 0

    assert server.core.playback.get_state().get() == PAUSED


def test_set_rate_is_ignored_if_can_control_is_false(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    player._CanControl = False
    add_to_tracklist(Track(uri="dummy:a"), Track(uri="dummy:b"))
    server.core.playback.play().get()
    assert server.core.playback.get_state().get() == PLAYING

    player.Rate = 0

    assert server.core.playback.get_state().get() == PLAYING


@pytest.mark.parametrize("random", [True, False])
def test_get_shuffle(server: DummyServer, player: Player, random: bool) -> None:
    server.core.tracklist.set_random(random)

    assert player.Shuffle is random


@pytest.mark.parametrize("value", [True, False])
def test_set_shuffle(server: DummyServer, player: Player, value: bool) -> None:
    server.core.tracklist.set_random(not value)
    assert server.core.tracklist.get_random().get() is not value

    player.Shuffle = value

    assert server.core.tracklist.get_random().get() is value


def test_set_shuffle_is_ignored_if_can_control_is_false(
    server: DummyServer, player: Player
) -> None:
    player._CanControl = False
    server.core.tracklist.set_random(False)

    player.Shuffle = True

    assert server.core.tracklist.get_random().get() is False


def test_get_metadata_is_empty_when_no_current_track(player: Player) -> None:
    assert player.Metadata == {}


def test_get_metadata(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    add_to_tracklist(
        Track(
            uri="dummy:a",
            length=3600000,
            name="a",
            artists=[Artist(name="b"), Artist(name="c"), Artist(name=None)],
            album=Album(name="d", artists=[Artist(name="e"), Artist(name=None)]),
        )
    )
    server.core.playback.play().get()

    (tlid, _track) = server.core.playback.get_current_tl_track().get()

    result = player.Metadata

    assert result["mpris:trackid"] == GLib.Variant("o", f"/com/mopidy/track/{tlid}")
    assert result["mpris:length"] == GLib.Variant("x", 3600000000)
    assert result["xesam:url"] == GLib.Variant("s", "dummy:a")
    assert result["xesam:title"] == GLib.Variant("s", "a")
    assert result["xesam:artist"] == GLib.Variant("as", ["b", "c"])
    assert result["xesam:album"] == GLib.Variant("s", "d")
    assert result["xesam:albumArtist"] == GLib.Variant("as", ["e"])


def test_get_metadata_prefers_stream_title_over_track_name(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    add_to_tracklist(Track(uri="dummy:a", name="Track name"))
    server.core.playback.play().get()

    result = player.Metadata
    assert result["xesam:title"] == GLib.Variant("s", "Track name")

    server.playback.set_stream_metadata(title="Stream title")

    result = player.Metadata
    assert result["xesam:title"] == GLib.Variant("s", "Stream title")


def test_get_metadata_use_library_image_as_art_url(
    add_to_tracklist: AddToTracklist,
    server: DummyServer,
    player: Player,
) -> None:
    server.backend.set_images(
        uri=Uri("dummy:a"),
        images=[
            Image(uri="http://example.com/small.jpg", width=100, height=100),
            Image(uri="http://example.com/large.jpg", width=200, height=200),
            Image(uri="http://example.com/unsized.jpg"),
        ],
    ).get()
    add_to_tracklist(Track(uri="dummy:a"))
    server.core.playback.play().get()

    result = player.Metadata

    assert result["mpris:artUrl"] == GLib.Variant("s", "http://example.com/large.jpg")


def test_get_metadata_has_disc_number_in_album(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    add_to_tracklist(Track(uri="dummy:a", disc_no=2))
    server.core.playback.play().get()

    assert player.Metadata["xesam:discNumber"] == GLib.Variant("i", 2)


def test_get_metadata_has_track_number_in_album(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    add_to_tracklist(Track(uri="dummy:a", track_no=7))
    server.core.playback.play().get()

    assert player.Metadata["xesam:trackNumber"] == GLib.Variant("i", 7)


def test_get_volume_should_return_volume_between_zero_and_one(
    server: DummyServer, player: Player
) -> None:
    # DummyMixer starts out with None as the volume
    assert player.Volume == 0

    server.mixer.set_volume(0)
    assert player.Volume == 0

    server.mixer.set_volume(50)
    assert player.Volume == 0.5

    server.mixer.set_volume(100)
    assert player.Volume == 1


def test_get_volume_should_return_0_if_muted(
    server: DummyServer, player: Player
) -> None:
    assert player.Volume == 0

    server.mixer.set_volume(100)
    assert player.Volume == 1

    server.mixer.set_mute(True)
    assert player.Volume == 0

    server.mixer.set_mute(False)
    assert player.Volume == 1


@pytest.mark.parametrize(
    ("volume", "expected"),
    [(-1.0, 0), (0, 0), (0.5, 50), (1.0, 100), (2.0, 100)],
)
def test_set_volume(
    server: DummyServer, player: Player, volume: float, expected: int
) -> None:
    player.Volume = volume
    server.wait_for_core()

    assert server.mixer.get_volume().get() == expected


def test_set_volume_to_not_a_number_does_not_change_volume(
    server: DummyServer, player: Player
) -> None:
    server.mixer.set_volume(10).get()

    player.Volume = None
    server.wait_for_core()

    assert server.mixer.get_volume().get() == 10


def test_set_volume_is_ignored_if_can_control_is_false(
    server: DummyServer, player: Player
) -> None:
    player._CanControl = False
    server.mixer.set_volume(0)

    player.Volume = 1.0
    server.wait_for_core()

    assert server.mixer.get_volume().get() == 0


def test_set_volume_to_positive_value_unmutes_if_muted(
    server: DummyServer, player: Player
) -> None:
    server.mixer.set_volume(10).get()
    server.mixer.set_mute(True).get()

    player.Volume = 1.0
    server.wait_for_core()

    assert server.mixer.get_volume().get() == 100
    assert server.mixer.get_mute().get() is False


def test_set_volume_to_zero_does_not_unmute_if_muted(
    server: DummyServer, player: Player
) -> None:
    server.mixer.set_volume(10).get()
    server.mixer.set_mute(True).get()

    player.Volume = 0.0
    server.wait_for_core()

    assert server.mixer.get_volume().get() == 0
    assert server.mixer.get_mute().get() is True


def test_get_position_returns_time_position_in_microseconds(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    add_to_tracklist(Track(uri="dummy:a", length=40000))
    server.core.playback.play().get()
    server.core.playback.seek(10000).get()

    result_in_microseconds = player.Position

    result_in_milliseconds = result_in_microseconds // 1000
    assert result_in_milliseconds >= 10000


def test_get_position_when_no_current_track_should_be_zero(player: Player) -> None:
    result_in_microseconds = player.Position

    result_in_milliseconds = result_in_microseconds // 1000
    assert result_in_milliseconds == 0


def test_get_minimum_rate_is_one_or_less(player: Player) -> None:
    assert player.MinimumRate <= 1.0


def test_get_maximum_rate_is_one_or_more(player: Player) -> None:
    assert player.MaximumRate >= 1.0


def test_can_go_next_is_true_if_can_control_and_other_next_track(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    player._CanControl = True
    add_to_tracklist(Track(uri="dummy:a"), Track(uri="dummy:b"))
    server.core.playback.play().get()

    assert player.CanGoNext


def test_can_go_next_is_true_if_last_track(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    player._CanControl = True
    add_to_tracklist(Track(uri="dummy:a"), Track(uri="dummy:b"))
    server.core.playback.play().get()
    server.core.playback.next().get()

    assert player.CanGoNext


def test_can_go_next_is_true_if_next_track_is_the_same(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    player._CanControl = True
    add_to_tracklist(Track(uri="dummy:a"))
    server.core.tracklist.set_repeat(True)
    server.core.playback.play().get()

    assert player.CanGoNext


def test_can_go_next_is_false_if_no_current_track(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    player._CanControl = True
    add_to_tracklist(Track(uri="dummy:a"))
    assert server.core.playback.get_current_track().get() is None

    assert not player.CanGoNext


def test_can_go_next_is_false_if_can_control_is_false(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    player._CanControl = False
    add_to_tracklist(Track(uri="dummy:a"), Track(uri="dummy:b"))
    server.core.playback.play().get()

    assert not player.CanGoNext


def test_can_go_previous_is_true_if_can_control_and_previous_track(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    player._CanControl = True
    add_to_tracklist(Track(uri="dummy:a"), Track(uri="dummy:b"))
    server.core.playback.play().get()
    server.core.playback.next().get()

    assert player.CanGoPrevious


def test_can_go_previous_is_true_if_first_track(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    player._CanControl = True
    add_to_tracklist(Track(uri="dummy:a"), Track(uri="dummy:b"))
    server.core.playback.play().get()

    assert player.CanGoPrevious


def test_can_go_previous_is_true_if_previous_track_is_the_same(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    player._CanControl = True
    add_to_tracklist(Track(uri="dummy:a"))
    server.core.tracklist.set_repeat(True)
    server.core.playback.play().get()

    assert player.CanGoPrevious


def test_can_go_previous_is_false_if_no_current_track(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    player._CanControl = True
    add_to_tracklist(Track(uri="dummy:a"))
    assert server.core.playback.get_current_track().get() is None

    assert not player.CanGoPrevious


def test_can_go_previous_is_false_if_can_control_is_false(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    player._CanControl = False
    add_to_tracklist(Track(uri="dummy:a"), Track(uri="dummy:b"))
    server.core.playback.play().get()
    server.core.playback.next().get()

    assert not player.CanGoPrevious


def test_can_play_is_true_if_can_control_and_current_track(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    player._CanControl = True
    add_to_tracklist(Track(uri="dummy:a"))
    server.core.playback.play().get()
    assert server.core.playback.get_current_track().get()

    assert player.CanPlay


def test_can_play_is_false_if_no_current_track(
    server: DummyServer, player: Player
) -> None:
    player._CanControl = True
    assert not server.core.playback.get_current_track().get()

    assert not player.CanPlay


def test_can_play_if_false_if_can_control_is_false(
    server: DummyServer, player: Player
) -> None:
    player._CanControl = False

    assert not player.CanPlay


def test_can_pause_is_true_if_can_control_and_track_can_be_paused(
    server: DummyServer, player: Player
) -> None:
    player._CanControl = True

    assert player.CanPause


def test_can_pause_if_false_if_can_control_is_false(
    server: DummyServer, player: Player
) -> None:
    player._CanControl = False

    assert not player.CanPause


def test_can_seek_is_true_if_can_control_is_true(
    server: DummyServer, player: Player
) -> None:
    player._CanControl = True

    assert player.CanSeek


def test_can_seek_is_false_if_can_control_is_false(
    server: DummyServer, player: Player
) -> None:
    player._CanControl = False
    result = player.CanSeek
    assert not result


def test_can_control_is_true(server: DummyServer, player: Player) -> None:
    result = player.CanControl
    assert result


def test_next_is_ignored_if_can_go_next_is_false(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    player._CanControl = False
    assert not player.CanGoNext
    add_to_tracklist(Track(uri="dummy:a"), Track(uri="dummy:b"))
    server.core.playback.play().get()
    assert server.core.playback.get_current_track().get().uri == "dummy:a"

    player.Next()

    assert server.core.playback.get_current_track().get().uri == "dummy:a"


def test_next_when_playing_skips_to_next_track_and_keep_playing(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    add_to_tracklist(Track(uri="dummy:a"), Track(uri="dummy:b"))
    server.core.playback.play().get()
    assert server.core.playback.get_current_track().get().uri == "dummy:a"
    assert server.core.playback.get_state().get() == PLAYING

    player.Next()

    assert server.core.playback.get_current_track().get().uri == "dummy:b"
    assert server.core.playback.get_state().get() == PLAYING


def test_next_when_at_end_of_list_should_stop_playback(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    add_to_tracklist(Track(uri="dummy:a"), Track(uri="dummy:b"))
    server.core.playback.play().get()
    server.core.playback.next().get()
    assert server.core.playback.get_current_track().get().uri == "dummy:b"
    assert server.core.playback.get_state().get() == PLAYING
    player.Next()
    assert server.core.playback.get_state().get() == STOPPED


def test_next_when_paused_should_skip_to_next_track_and_stay_paused(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    add_to_tracklist(Track(uri="dummy:a"), Track(uri="dummy:b"))
    server.core.playback.play().get()
    server.core.playback.pause().get()
    assert server.core.playback.get_current_track().get().uri == "dummy:a"
    assert server.core.playback.get_state().get() == PAUSED
    player.Next()
    assert server.core.playback.get_current_track().get().uri == "dummy:b"
    assert server.core.playback.get_state().get() == PAUSED


def test_next_when_stopped_skips_to_next_track_and_stay_stopped(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    add_to_tracklist(Track(uri="dummy:a"), Track(uri="dummy:b"))
    server.core.playback.play().get()
    server.core.playback.stop()
    assert server.core.playback.get_current_track().get().uri == "dummy:a"
    assert server.core.playback.get_state().get() == STOPPED
    player.Next()
    assert server.core.playback.get_current_track().get().uri == "dummy:b"
    assert server.core.playback.get_state().get() == STOPPED


def test_previous_is_ignored_if_can_go_previous_is_false(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    player._CanControl = False
    assert not player.CanGoPrevious
    add_to_tracklist(Track(uri="dummy:a"), Track(uri="dummy:b"))
    server.core.playback.play().get()
    server.core.playback.next().get()
    assert server.core.playback.get_current_track().get().uri == "dummy:b"

    player.Previous()

    assert server.core.playback.get_current_track().get().uri == "dummy:b"


def test_previous_when_playing_skips_to_prev_track_and_keep_playing(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    add_to_tracklist(Track(uri="dummy:a"), Track(uri="dummy:b"))
    server.core.playback.play().get()
    server.core.playback.next().get()
    assert server.core.playback.get_current_track().get().uri == "dummy:b"
    assert server.core.playback.get_state().get() == PLAYING

    player.Previous()

    assert server.core.playback.get_current_track().get().uri == "dummy:a"
    assert server.core.playback.get_state().get() == PLAYING


def test_previous_when_at_start_of_list_should_stop_playback(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    add_to_tracklist(Track(uri="dummy:a"), Track(uri="dummy:b"))
    server.core.playback.play().get()
    assert server.core.playback.get_current_track().get().uri == "dummy:a"
    assert server.core.playback.get_state().get() == PLAYING

    player.Previous()

    assert server.core.playback.get_state().get() == STOPPED


def test_previous_when_paused_skips_to_previous_track_and_pause(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    add_to_tracklist(Track(uri="dummy:a"), Track(uri="dummy:b"))
    server.core.playback.play().get()
    server.core.playback.next().get()
    server.core.playback.pause().get()
    assert server.core.playback.get_current_track().get().uri == "dummy:b"
    assert server.core.playback.get_state().get() == PAUSED

    player.Previous()

    assert server.core.playback.get_current_track().get().uri == "dummy:a"
    assert server.core.playback.get_state().get() == PAUSED


def test_previous_when_stopped_skips_to_previous_track_and_stops(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    add_to_tracklist(Track(uri="dummy:a"), Track(uri="dummy:b"))
    server.core.playback.play().get()
    server.core.playback.next().get()
    server.core.playback.stop()
    assert server.core.playback.get_current_track().get().uri == "dummy:b"
    assert server.core.playback.get_state().get() == STOPPED

    player.Previous()

    assert server.core.playback.get_current_track().get().uri == "dummy:a"
    assert server.core.playback.get_state().get() == STOPPED


def test_pause_is_ignored_if_can_pause_is_false(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    player._CanControl = False
    assert not player.CanPause
    add_to_tracklist(Track(uri="dummy:a"), Track(uri="dummy:b"))
    server.core.playback.play().get()
    assert server.core.playback.get_state().get() == PLAYING

    player.Pause()

    assert server.core.playback.get_state().get() == PLAYING


def test_pause_when_playing_should_pause_playback(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    add_to_tracklist(Track(uri="dummy:a"), Track(uri="dummy:b"))
    server.core.playback.play().get()
    assert server.core.playback.get_state().get() == PLAYING

    player.Pause()

    assert server.core.playback.get_state().get() == PAUSED


def test_pause_when_paused_has_no_effect(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    add_to_tracklist(Track(uri="dummy:a"), Track(uri="dummy:b"))
    server.core.playback.play().get()
    server.core.playback.pause().get()
    assert server.core.playback.get_state().get() == PAUSED

    player.Pause()

    assert server.core.playback.get_state().get() == PAUSED


def test_playpause_is_ignored_if_can_pause_is_false(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    player._CanControl = False
    assert not player.CanPause
    add_to_tracklist(Track(uri="dummy:a"), Track(uri="dummy:b"))
    server.core.playback.play().get()
    assert server.core.playback.get_state().get() == PLAYING

    player.PlayPause()

    assert server.core.playback.get_state().get() == PLAYING


def test_playpause_when_playing_should_pause_playback(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    add_to_tracklist(Track(uri="dummy:a"), Track(uri="dummy:b"))
    server.core.playback.play().get()
    assert server.core.playback.get_state().get() == PLAYING

    player.PlayPause()

    assert server.core.playback.get_state().get() == PAUSED


def test_playpause_when_paused_should_resume_playback(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    add_to_tracklist(Track(uri="dummy:a"), Track(uri="dummy:b"))
    server.core.playback.play().get()
    server.core.playback.pause().get()

    assert server.core.playback.get_state().get() == PAUSED
    at_pause = server.core.playback.get_time_position().get()
    assert at_pause >= 0

    player.PlayPause()

    assert server.core.playback.get_state().get() == PLAYING
    after_pause = server.core.playback.get_time_position().get()
    assert after_pause >= at_pause


def test_playpause_when_stopped_should_start_playback(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    add_to_tracklist(Track(uri="dummy:a"), Track(uri="dummy:b"))
    assert server.core.playback.get_state().get() == STOPPED

    player.PlayPause()

    assert server.core.playback.get_state().get() == PLAYING


def test_stop_is_ignored_if_can_control_is_false(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    player._CanControl = False
    add_to_tracklist(Track(uri="dummy:a"), Track(uri="dummy:b"))
    server.core.playback.play().get()
    assert server.core.playback.get_state().get() == PLAYING

    player.Stop()

    assert server.core.playback.get_state().get() == PLAYING


def test_stop_when_playing_should_stop_playback(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    add_to_tracklist(Track(uri="dummy:a"), Track(uri="dummy:b"))
    server.core.playback.play().get()
    assert server.core.playback.get_state().get() == PLAYING

    player.Stop()

    assert server.core.playback.get_state().get() == STOPPED


def test_stop_when_paused_should_stop_playback(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    add_to_tracklist(Track(uri="dummy:a"), Track(uri="dummy:b"))
    server.core.playback.play().get()
    server.core.playback.pause().get()
    assert server.core.playback.get_state().get() == PAUSED

    player.Stop()

    assert server.core.playback.get_state().get() == STOPPED


def test_play_is_ignored_if_can_play_is_false(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    player._CanControl = False
    assert not player.CanPlay
    add_to_tracklist(Track(uri="dummy:a"), Track(uri="dummy:b"))
    assert server.core.playback.get_state().get() == STOPPED

    player.Play()

    assert server.core.playback.get_state().get() == STOPPED


def test_play_when_stopped_starts_playback(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    add_to_tracklist(Track(uri="dummy:a"), Track(uri="dummy:b"))
    assert server.core.playback.get_state().get() == STOPPED

    player.Play()

    assert server.core.playback.get_state().get() == PLAYING


def test_play_when_playing_has_no_effect(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    add_to_tracklist(Track(uri="dummy:a", length=40000))
    server.core.playback.play().get()
    server.core.playback.seek(20000).get()

    player.Play()

    assert server.core.playback.get_state().get() == PLAYING
    assert server.core.playback.get_time_position().get() == 20000


def test_play_after_pause_resumes_from_same_position(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    add_to_tracklist(Track(uri="dummy:a", length=40000))
    server.core.playback.play().get()

    before_pause = server.core.playback.get_time_position().get()
    assert before_pause >= 0

    player.Pause()

    assert server.core.playback.get_state().get() == PAUSED
    at_pause = server.core.playback.get_time_position().get()
    assert at_pause >= before_pause

    player.Play()

    assert server.core.playback.get_state().get() == PLAYING
    after_pause = server.core.playback.get_time_position().get()
    assert after_pause >= at_pause


def test_play_when_there_is_no_track_has_no_effect(
    server: DummyServer, player: Player
) -> None:
    server.core.tracklist.clear()
    assert server.core.playback.get_state().get() == STOPPED

    player.Play()

    assert server.core.playback.get_state().get() == STOPPED


def test_seek_is_ignored_if_can_seek_is_false(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    player._CanControl = False
    assert not player.CanSeek
    add_to_tracklist(Track(uri="dummy:a", length=40000))
    server.core.playback.play().get()

    before_seek = server.core.playback.get_time_position().get()
    assert before_seek >= 0

    milliseconds_to_seek = 10000
    microseconds_to_seek = milliseconds_to_seek * 1000

    player.Seek(microseconds_to_seek)

    after_seek = server.core.playback.get_time_position().get()
    assert before_seek <= after_seek
    assert after_seek < before_seek + milliseconds_to_seek


def test_seek_seeks_given_microseconds_forward_in_the_current_track(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    add_to_tracklist(Track(uri="dummy:a", length=40000))
    server.core.playback.play().get()

    before_seek = server.core.playback.get_time_position().get()
    assert before_seek >= 0

    milliseconds_to_seek = 10000
    microseconds_to_seek = milliseconds_to_seek * 1000

    player.Seek(microseconds_to_seek)

    assert server.core.playback.get_state().get() == PLAYING

    after_seek = server.core.playback.get_time_position().get()
    assert after_seek >= before_seek + milliseconds_to_seek


def test_seek_seeks_given_microseconds_backward_if_negative(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    add_to_tracklist(Track(uri="dummy:a", length=40000))
    server.core.playback.play().get()
    server.core.playback.seek(20000).get()

    before_seek = server.core.playback.get_time_position().get()
    assert before_seek >= 20000

    milliseconds_to_seek = -10000
    microseconds_to_seek = milliseconds_to_seek * 1000

    player.Seek(microseconds_to_seek)

    assert server.core.playback.get_state().get() == PLAYING

    after_seek = server.core.playback.get_time_position().get()
    assert after_seek >= before_seek + milliseconds_to_seek
    assert after_seek < before_seek


def test_seek_seeks_to_start_of_track_if_new_position_is_negative(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    add_to_tracklist(Track(uri="dummy:a", length=40000))
    server.core.playback.play().get()
    server.core.playback.seek(20000).get()

    before_seek = server.core.playback.get_time_position().get()
    assert before_seek >= 20000

    milliseconds_to_seek = -30000
    microseconds_to_seek = milliseconds_to_seek * 1000

    player.Seek(microseconds_to_seek)

    assert server.core.playback.get_state().get() == PLAYING

    after_seek = server.core.playback.get_time_position().get()
    assert after_seek >= before_seek + milliseconds_to_seek
    assert after_seek < before_seek
    assert after_seek >= 0


def test_seek_skips_to_next_track_if_new_position_gt_track_length(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    add_to_tracklist(Track(uri="dummy:a", length=40000), Track(uri="dummy:b"))
    server.core.playback.play().get()
    server.core.playback.seek(20000).get()

    before_seek = server.core.playback.get_time_position().get()
    assert before_seek >= 20000
    assert server.core.playback.get_state().get() == PLAYING
    assert server.core.playback.get_current_track().get().uri == "dummy:a"

    milliseconds_to_seek = 50000
    microseconds_to_seek = milliseconds_to_seek * 1000

    player.Seek(microseconds_to_seek)

    assert server.core.playback.get_state().get() == PLAYING
    assert server.core.playback.get_current_track().get().uri == "dummy:b"

    after_seek = server.core.playback.get_time_position().get()
    assert after_seek >= 0
    assert after_seek < before_seek


def test_set_position_is_ignored_if_can_seek_is_false(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    player.get_CanSeek = lambda *_: False
    add_to_tracklist(Track(uri="dummy:a", length=40000))
    server.core.playback.play().get()

    before_set_position = server.core.playback.get_time_position().get()
    assert before_set_position <= 5000

    track_id = "a"

    position_to_set_in_millisec = 20000
    position_to_set_in_microsec = position_to_set_in_millisec * 1000

    player.SetPosition(track_id, position_to_set_in_microsec)

    after_set_position = server.core.playback.get_time_position().get()
    assert before_set_position <= after_set_position
    assert after_set_position < position_to_set_in_millisec


def test_set_position_sets_the_current_track_position_in_microsecs(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    add_to_tracklist(Track(uri="dummy:a", length=40000))
    server.core.playback.play().get()

    before_set_position = server.core.playback.get_time_position().get()
    assert before_set_position <= 5000
    assert server.core.playback.get_state().get() == PLAYING

    track_id = "/com/mopidy/track/1"

    position_to_set_in_millisec = 20000
    position_to_set_in_microsec = position_to_set_in_millisec * 1000

    player.SetPosition(track_id, position_to_set_in_microsec)

    assert server.core.playback.get_state().get() == PLAYING

    after_set_position = server.core.playback.get_time_position().get()
    assert after_set_position >= position_to_set_in_millisec


def test_set_position_does_nothing_if_the_position_is_negative(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    add_to_tracklist(Track(uri="dummy:a", length=40000))
    server.core.playback.play().get()
    server.core.playback.seek(20000)

    before_set_position = server.core.playback.get_time_position().get()
    assert before_set_position >= 20000
    assert before_set_position <= 25000
    assert server.core.playback.get_state().get() == PLAYING
    assert server.core.playback.get_current_track().get().uri == "dummy:a"

    track_id = "/com/mopidy/track/1"

    position_to_set_in_millisec = -1000
    position_to_set_in_microsec = position_to_set_in_millisec * 1000

    player.SetPosition(track_id, position_to_set_in_microsec)

    after_set_position = server.core.playback.get_time_position().get()
    assert after_set_position >= before_set_position
    assert server.core.playback.get_state().get() == PLAYING
    assert server.core.playback.get_current_track().get().uri == "dummy:a"


def test_set_position_does_nothing_if_position_is_gt_track_length(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    add_to_tracklist(Track(uri="dummy:a", length=40000))
    server.core.playback.play().get()
    server.core.playback.seek(20000)

    before_set_position = server.core.playback.get_time_position().get()
    assert before_set_position >= 20000
    assert before_set_position <= 25000
    assert server.core.playback.get_state().get() == PLAYING
    assert server.core.playback.get_current_track().get().uri == "dummy:a"

    track_id = "a"

    position_to_set_in_millisec = 50000
    position_to_set_in_microsec = position_to_set_in_millisec * 1000

    player.SetPosition(track_id, position_to_set_in_microsec)

    after_set_position = server.core.playback.get_time_position().get()
    assert after_set_position >= before_set_position
    assert server.core.playback.get_state().get() == PLAYING
    assert server.core.playback.get_current_track().get().uri == "dummy:a"


def test_set_position_is_noop_if_track_id_isnt_current_track(
    add_to_tracklist: AddToTracklist, server: DummyServer, player: Player
) -> None:
    add_to_tracklist(Track(uri="dummy:a", length=40000))
    server.core.playback.play().get()
    server.core.playback.seek(20000)

    before_set_position = server.core.playback.get_time_position().get()
    assert before_set_position >= 20000
    assert before_set_position <= 25000
    assert server.core.playback.get_state().get() == PLAYING
    assert server.core.playback.get_current_track().get().uri == "dummy:a"

    track_id = "b"

    position_to_set_in_millisec = 0
    position_to_set_in_microsec = position_to_set_in_millisec * 1000

    player.SetPosition(track_id, position_to_set_in_microsec)

    after_set_position = server.core.playback.get_time_position().get()
    assert after_set_position >= before_set_position
    assert server.core.playback.get_state().get() == PLAYING
    assert server.core.playback.get_current_track().get().uri == "dummy:a"


def test_open_uri_is_ignored_if_can_control_is_false(
    server: DummyServer, player: Player
) -> None:
    player._CanControl = False
    server.backend.add_tracks(Track(uri="dummy:/test/uri")).get()

    player.OpenUri("dummy:/test/uri")

    assert server.core.tracklist.get_length().get() == 0


def test_open_uri_ignores_uris_with_unknown_uri_scheme(
    server: DummyServer, player: Player
) -> None:
    assert server.core.get_uri_schemes().get() == ["dummy"]
    server.backend.add_tracks(Track(uri="notdummy:/test/uri")).get()

    player.OpenUri("notdummy:/test/uri")

    assert server.core.tracklist.get_length().get() == 0


def test_open_uri_adds_uri_to_tracklist(server: DummyServer, player: Player) -> None:
    server.backend.add_tracks(Track(uri="dummy:/test/uri")).get()

    player.OpenUri("dummy:/test/uri")

    assert server.core.tracklist.get_length().get() == 1
    assert server.core.tracklist.get_tracks().get()[0].uri == "dummy:/test/uri"


def test_open_uri_starts_playback_of_new_track_if_stopped(
    add_to_tracklist: AddToTracklist,
    server: DummyServer,
    player: Player,
) -> None:
    server.backend.add_tracks(Track(uri="dummy:/test/uri")).get()
    add_to_tracklist(Track(uri="dummy:a"), Track(uri="dummy:b"))
    assert server.core.playback.get_state().get() == STOPPED

    player.OpenUri("dummy:/test/uri")

    assert server.core.playback.get_state().get() == PLAYING
    assert server.core.playback.get_current_track().get().uri == "dummy:/test/uri"


def test_open_uri_starts_playback_of_new_track_if_paused(
    add_to_tracklist: AddToTracklist,
    server: DummyServer,
    player: Player,
) -> None:
    server.backend.add_tracks(Track(uri="dummy:/test/uri")).get()
    add_to_tracklist(Track(uri="dummy:a"), Track(uri="dummy:b"))
    server.core.playback.play().get()
    server.core.playback.pause().get()
    assert server.core.playback.get_state().get() == PAUSED
    assert server.core.playback.get_current_track().get().uri == "dummy:a"

    player.OpenUri("dummy:/test/uri")

    assert server.core.playback.get_state().get() == PLAYING
    assert server.core.playback.get_current_track().get().uri == "dummy:/test/uri"


def test_open_uri_starts_playback_of_new_track_if_playing(
    add_to_tracklist: AddToTracklist,
    server: DummyServer,
    player: Player,
) -> None:
    server.backend.add_tracks(Track(uri="dummy:/test/uri")).get()
    add_to_tracklist(Track(uri="dummy:a"), Track(uri="dummy:b"))
    server.core.playback.play().get()
    assert server.core.playback.get_state().get() == PLAYING
    assert server.core.playback.get_current_track().get().uri == "dummy:a"

    player.OpenUri("dummy:/test/uri")

    assert server.core.playback.get_state().get() == PLAYING
    assert server.core.playback.get_current_track().get().uri == "dummy:/test/uri"
