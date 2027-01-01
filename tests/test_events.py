from unittest import mock

import pytest
from gi.repository import Gio
from mopidy.models import Playlist, TlTrack, Track
from mopidy.types import DurationMs, PlaybackState, TracklistId, Uri
from pydbus.registration import ObjectWrapper

from mopidy_mpris import player, playlists, root, server
from mopidy_mpris.frontend import MprisFrontend


@pytest.fixture
def frontend() -> MprisFrontend:
    # As a plain class, not an actor:
    result = MprisFrontend(config=None, core=None)
    result.mpris = mock.Mock(spec=server.Server)
    result.mpris.root = mock.Mock(spec=root.Root)
    result.mpris.root.INTERFACE = root.Root.INTERFACE
    result.mpris.player = mock.Mock(spec=player.Player)
    result.mpris.player.INTERFACE = player.Player.INTERFACE
    result.mpris.playlists = mock.Mock(spec=playlists.Playlists)
    result.mpris.playlists.INTERFACE = playlists.Playlists.INTERFACE
    return result


def test_track_playback_paused_event_changes_playback_status(
    frontend: MprisFrontend,
) -> None:
    frontend.mpris.player.PlaybackStatus = "Paused"

    frontend.track_playback_paused(
        tl_track=TlTrack(tlid=TracklistId(1), track=Track(uri=Uri("test:foo"))),
        time_position=0,
    )

    frontend.mpris.player.PropertiesChanged.assert_called_with(
        player.Player.INTERFACE, {"PlaybackStatus": "Paused"}, []
    )


def test_track_playback_resumed_event_changes_playback_status(
    frontend: MprisFrontend,
) -> None:
    frontend.mpris.player.PlaybackStatus = "Playing"

    frontend.track_playback_resumed(
        tl_track=TlTrack(tlid=TracklistId(1), track=Track(uri=Uri("test:foo"))),
        time_position=0,
    )

    frontend.mpris.player.PropertiesChanged.assert_called_with(
        player.Player.INTERFACE, {"PlaybackStatus": "Playing"}, []
    )


def test_track_playback_started_changes_playback_properties(
    frontend: MprisFrontend,
) -> None:
    frontend.mpris.player.Metadata = "..."
    frontend.mpris.player.PlaybackStatus = "Playing"
    frontend.mpris.player.CanGoNext = True
    frontend.mpris.player.CanGoPrevious = True
    frontend.mpris.player.CanPlay = True

    frontend.track_playback_started(
        tl_track=TlTrack(tlid=TracklistId(1), track=Track(uri=Uri("test:foo")))
    )

    frontend.mpris.player.PropertiesChanged.assert_called_with(
        player.Player.INTERFACE,
        {
            "PlaybackStatus": "Playing",
            "Metadata": "...",
            "CanGoNext": True,
            "CanGoPrevious": True,
            "CanPlay": True,
        },
        [],
    )


def test_track_playback_ended_changes_playback_properties(
    frontend: MprisFrontend,
) -> None:
    frontend.mpris.player.Metadata = "..."
    frontend.mpris.player.PlaybackStatus = "Stopped"
    frontend.mpris.player.CanGoNext = True
    frontend.mpris.player.CanGoPrevious = True
    frontend.mpris.player.CanPlay = True

    frontend.track_playback_ended(
        tl_track=TlTrack(tlid=TracklistId(1), track=Track(uri=Uri("test:foo"))),
        time_position=DurationMs(0),
    )

    frontend.mpris.player.PropertiesChanged.assert_called_with(
        player.Player.INTERFACE,
        {
            "PlaybackStatus": "Stopped",
            "Metadata": "...",
            "CanGoNext": True,
            "CanGoPrevious": True,
            "CanPlay": True,
        },
        [],
    )


def test_playback_state_changed_changes_playback_properties(
    frontend: MprisFrontend,
) -> None:
    frontend.mpris.player.Metadata = "..."
    frontend.mpris.player.PlaybackStatus = "Stopped"
    frontend.mpris.player.CanGoNext = True
    frontend.mpris.player.CanGoPrevious = True
    frontend.mpris.player.CanPlay = True

    frontend.playback_state_changed(PlaybackState.PLAYING, PlaybackState.STOPPED)

    frontend.mpris.player.PropertiesChanged.assert_called_with(
        player.Player.INTERFACE,
        {
            "PlaybackStatus": "Stopped",
            "Metadata": "...",
            "CanGoNext": True,
            "CanGoPrevious": True,
            "CanPlay": True,
        },
        [],
    )


def test_tracklist_changed_event_changes_metadata_and_available_actions(
    frontend: MprisFrontend,
) -> None:
    frontend.mpris.player.Metadata = {}
    frontend.mpris.player.CanGoNext = False
    frontend.mpris.player.CanGoPrevious = False
    frontend.mpris.player.CanPlay = True

    frontend.tracklist_changed()

    frontend.mpris.player.PropertiesChanged.assert_called_with(
        player.Player.INTERFACE,
        {
            "Metadata": {},
            "CanGoNext": False,
            "CanGoPrevious": False,
            "CanPlay": True,
        },
        [],
    )


def test_playlists_loaded_event_changes_playlist_count(frontend: MprisFrontend) -> None:
    frontend.mpris.playlists.PlaylistCount = 17

    frontend.playlists_loaded()

    frontend.mpris.playlists.PropertiesChanged.assert_called_with(
        playlists.Playlists.INTERFACE, {"PlaylistCount": 17}, []
    )


def test_playlist_changed_event_causes_mpris_playlist_changed_event(
    frontend: MprisFrontend,
) -> None:
    playlist = Playlist(uri="dummy:foo", name="foo")

    frontend.playlist_changed(playlist=playlist)

    frontend.mpris.playlists.PlaylistChanged.assert_called_with(
        ("/com/mopidy/playlist/MR2W23LZHJTG63Y_", "foo", "")
    )


def test_playlist_changed_signal_has_one_struct_argument(
    frontend: MprisFrontend,
) -> None:
    frontend.mpris.playlists = playlists.Playlists(config=None, core=None)
    node_info = Gio.DBusNodeInfo.new_for_xml(playlists.Playlists.__doc__)
    wrapper = ObjectWrapper(frontend.mpris.playlists, node_info.interfaces)
    on_signal = mock.Mock()
    wrapper.SignalEmitted.connect(on_signal)

    frontend.playlist_changed(playlist=Playlist(uri="dummy:foo", name="foo"))

    _interface, _signal, parameters = on_signal.call_args.args
    assert parameters.get_type_string() == "((oss))"


def test_playlist_changed_event_without_name_uses_empty_string(
    frontend: MprisFrontend,
) -> None:
    frontend.playlist_changed(playlist=Playlist(uri="dummy:foo"))

    frontend.mpris.playlists.PlaylistChanged.assert_called_with(
        ("/com/mopidy/playlist/MR2W23LZHJTG63Y_", "", "")
    )


def test_playlist_deleted_event_changes_playlist_count(frontend: MprisFrontend) -> None:
    frontend.mpris.playlists.PlaylistCount = 17

    frontend.playlist_deleted("dummy:foo")

    frontend.mpris.playlists.PropertiesChanged.assert_called_with(
        playlists.Playlists.INTERFACE, {"PlaylistCount": 17}, []
    )


def test_options_changed_event_changes_options_and_available_actions(
    frontend: MprisFrontend,
) -> None:
    frontend.mpris.player.CanGoPrevious = False
    frontend.mpris.player.CanGoNext = True
    frontend.mpris.player.CanPlay = True
    frontend.mpris.player.LoopStatus = "Track"
    frontend.mpris.player.Shuffle = True

    frontend.options_changed()

    frontend.mpris.player.PropertiesChanged.assert_called_with(
        player.Player.INTERFACE,
        {
            "LoopStatus": "Track",
            "Shuffle": True,
            "CanGoPrevious": False,
            "CanGoNext": True,
            "CanPlay": True,
        },
        [],
    )


def test_volume_changed_event_changes_volume(frontend: MprisFrontend) -> None:
    frontend.mpris.player.Volume = 1.0

    frontend.volume_changed(volume=100)

    frontend.mpris.player.PropertiesChanged.assert_called_with(
        player.Player.INTERFACE, {"Volume": 1.0}, []
    )


def test_mute_changed_event_changes_volume(frontend: MprisFrontend) -> None:
    frontend.mpris.player.Volume = 0.0

    frontend.mute_changed(True)

    frontend.mpris.player.PropertiesChanged.assert_called_with(
        player.Player.INTERFACE, {"Volume": 0.0}, []
    )


def test_seeked_event_causes_mpris_seeked_event(frontend: MprisFrontend) -> None:
    frontend.seeked(time_position=31000)

    frontend.mpris.player.Seeked.assert_called_with(31000000)


def test_stream_title_changed_changes_metadata(frontend: MprisFrontend) -> None:
    frontend.mpris.player.Metadata = "..."

    frontend.stream_title_changed("a new title")

    frontend.mpris.player.PropertiesChanged.assert_called_with(
        player.Player.INTERFACE, {"Metadata": "..."}, []
    )
