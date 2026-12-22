"""
ArtistRadio Engine
CLI Entry Point
"""

from pathlib import Path
import os
import sys
from src.config import DEFAULT_ARTIST, MUSIC_ROOT
import time
from src.library.library import Library

from src.playlist.history import PlaylistHistory
from src.playlist.randomizer import PlaylistRandomizer
from src.playlist.engine import PlaylistEngine

from src.station.station import Station

from src.radio.engine import RadioEngine
from src.radio.session import RadioSession
from src.radio.storage import RadioStorage
from src.radio.history import PlaybackHistory

from src.audio.player import AudioPlayer
from src.config import (
    AUDIO_DEVICE,
    STREAM_ENABLED,
    STREAM_AUDIO_DEVICE,
    ICECAST_HOST,
    ICECAST_PORT,
    ICECAST_MOUNT,
    ICECAST_PASSWORD,
    ICECAST_NAME,
    ICECAST_GENRE,
    STREAM_SAMPLE_RATE,
    STREAM_CHANNELS,
    BITRATE,
)
from src.streaming.icecast import IcecastConfig, IcecastStreamer

from src.cli.app import RadioCLI


def format_time(seconds: float) -> str:

    seconds = int(seconds)

    minutes = seconds // 60

    seconds = seconds % 60

    return f"{minutes:02d}:{seconds:02d}"


def playback_delta(
    previous_time: float,
    current_time: float,
) -> float:

    return max(
        0.0,
        current_time - previous_time,
    )


def playback_step(
    session,
    previous_time: float,
    current_time: float,
) -> float:

    delta = playback_delta(
        previous_time,
        current_time,
    )
    session.check_playback(
        delta=delta,
    )
    return current_time


def create_session():

    library = Library(Path("database"))

    playlist_history = PlaylistHistory()

    randomizer = PlaylistRandomizer(playlist_history)

    playlist = PlaylistEngine(
        randomizer,
        playlist_history,
    )

    artist = os.getenv("AR_ARTIST", DEFAULT_ARTIST)
    station = Station(
        name=f"{artist} Radio",
        artist=artist,
        library=library,
        playlist=playlist,
    )

    radio = RadioEngine(station)

    storage = RadioStorage(Path("radio_state.json"))

    history = PlaybackHistory(Path("radio_history.json"))

    player = AudioPlayer(audio_device=AUDIO_DEVICE)

    return RadioSession(
        radio,
        storage,
        player,
        history,
    )


def main():

    if len(sys.argv) < 2:

        print("Usage: artist-radio <command>")

        return

    command = sys.argv[1]

    if command == "scan":
        from src.library.manager import LibraryManager
        root = Path(sys.argv[2] if len(sys.argv) > 2 else MUSIC_ROOT).resolve()
        if not root.is_dir():
            raise SystemExit(f"Music folder not found: {root}")
        manager = LibraryManager(root, Path("database"))
        try:
            manager.build()
        finally:
            manager.close()
        return

    stop_file = Path(".artist-radio-stop")
    if command == "stop":
        stop_file.touch()
        print("Stop command sent")
        return

    session = create_session()

    cli = RadioCLI(session)

    if command == "start":

        cli.start()

        print("Radio started")

    elif command == "pause":

        cli.session.state.command = "pause"
        cli.session.save()

        print("Pause command sent")

    elif command == "resume":

        cli.session.state.command = "resume"
        cli.session.save()

        print("Resume command sent")

    elif command == "next":

        cli.session.state.command = "next"
        cli.session.save()

        print("Next command sent")

    elif command == "queue-clear":

        cli.session.state.command = "queue_clear"
        cli.session.save()

        print("Queue clear command sent")

    elif command == "queue-remove":

        if len(sys.argv) < 3:

            print(
                "Usage: queue-remove <number>"
            )

        else:

            try:

                queue_index = int(
                    sys.argv[2]
                )

            except ValueError:

                print(
                    "Queue number must be an integer"
                )

            else:

                cli.session.state.command = (
                    f"queue_remove:{queue_index}"
                )

                cli.session.save()

                print(
                    "Queue remove command sent"
                )    

    elif command == "queue-add":

        if len(sys.argv) < 3:

            print(
                "Usage: queue-add <path>"
            )

        else:

            path = sys.argv[2]

            cli.session.state.command = (
                f"queue_add:{path}"
            )

            cli.session.save()

            print(
                "Queue add command sent"
            )
    elif command == "queue-move":

        if len(sys.argv) < 4:

            print(
                "Usage: queue-move <from> <to>"
            )

        else:

            try:

                from_index = int(
                    sys.argv[2]
                )

                to_index = int(
                    sys.argv[3]
                )

            except ValueError:

                print(
                    "Queue positions must be integers"
                )

            else:

                cli.session.state.command = (
                    f"queue_move:"
                    f"{from_index}:"
                    f"{to_index}"
                )

                cli.session.save()

                print(
                    "Queue move command sent"
                )

    elif command == "queue":

        queue = cli.queue()

        print()
        print("📻 Queue")
        print("--------------------")

        if not queue:

            print("Queue is empty")

        else:

            for index, track in enumerate(
                queue,
                1,
            ):

                track_obj = (
                    cli.session
                    .radio
                    .station
                    .library
                    .tracks
                    .get_by_path(
                        track
                    )
                )

                if track_obj:

                    print(
                        f"{index}. "
                        f"{track_obj.artist} - "
                        f"{track_obj.title}"
                    )

                else:

                    print(
                        f"{index}. {track}"
                    )

    elif command == "history":

        history = cli.history()

        print()
        print("📜 History")
        print("--------------------")

        if not history:

            print("History is empty")

        else:

            for index, item in enumerate(
                history,
                1,
            ):

                print(
                    f"{index}. "
                    f"{item['artist']} - "
                    f"{item['title']} "
                    f"({item['year']})"
                )

    elif command == "status":

        status = cli.status()

        print()
        print("📻 ArtistRadio Status")
        print("--------------------")
        print()

        if status["track"]:

            if status["running"]:
                print("▶ Playing")
            else:
                print("⏸ Paused")

            print()

            track = cli.session.radio.station.library.tracks.get_by_path(
                status["track"]
            )

            if track:

                print("Artist:")
                print(f"   {track.artist}")

                print()

                print("Track:")
                print(f"   {track.title}")

                print()

                print("💿 Album:")
                print(f"   {track.album}")

                print()

                print("📅 Year:")
                print(f"   {track.year}")

                print()

                print("🎵 Genre:")
                print(f"   {track.genre}")

                print()

                print("⏱ Position:")
                print(
                    f"   {format_time(status['position'])} / "
                    f"{format_time(track.duration)}"
                )

                print()

                if status["crossfade_running"]:

                    progress = (
                        status["crossfade_progress"]
                        * 100
                    )

                    print("🎚️ Crossfade:")
                    print(
                        f"   ACTIVE "
                        f"{progress:.0f}%"
                    )

                    if status["next_track"]:

                        print()

                        print("▶ Next:")
                        print(
                            f"   {status['next_track']}"
                        )

                else:

                    print("🎚️ Crossfade:")
                    print("   Inactive")

                print()

                print(
                    f"📋 Queue: "
                    f"{len(status['queue'])} tracks"
                )

        else:

            print("Radio is stopped")

    elif command == "run":

        stop_file.unlink(missing_ok=True)
        if not session.radio.station.library.get_tracks(session.radio.station.artist):
            raise SystemExit("No tracks for this artist. Run scan and check AR_ARTIST.")
        streamer = None
        try:
            cli.start()
            if session.player.current is None:
                session.play_next()
            if STREAM_ENABLED:
                streamer = IcecastStreamer(
                    IcecastConfig(
                        host=ICECAST_HOST,
                        port=ICECAST_PORT,
                        mount=ICECAST_MOUNT,
                        password=ICECAST_PASSWORD,
                        name=ICECAST_NAME,
                        genre=ICECAST_GENRE,
                        audio_device=STREAM_AUDIO_DEVICE,
                        bitrate=BITRATE,
                        sample_rate=STREAM_SAMPLE_RATE,
                        channels=STREAM_CHANNELS,
                    )
                )
                streamer.start()
                print(f"📡 Icecast: {streamer.config.url}")

            previous_time = time.monotonic()

            while session.radio.running and not stop_file.exists():
                if streamer is not None and not streamer.running:
                    raise SystemExit("FFmpeg stopped. Check Icecast and capture device.")
                previous_time = playback_step(session, previous_time, time.monotonic())
                if not session.radio.running:
                    break
                state = cli.session.state

                track = cli.session.current_track

                if track:

                    print("\033[H\033[J", end="")

                    print()
                    print("📻 ArtistRadio Live")
                    print("--------------------")
                    print()

                    print("▶ Now:")
                    print(f"   {track.artist} - {track.title}")

                    print()

                    print("💿 Album:")
                    print(f"   {track.album}")

                    print()

                    print("📅 Year:")
                    print(f"   {track.year}")

                    print()

                    position = cli.session.player.current_position()

                    cli.session.state.position = position

                    cli.session.save()

                    print("⏱ Progress:")

                    print(
                        f"   {format_time(position)} / "
                        f"{format_time(track.duration)}"
                    )

                    bar_size = 20

                    filled = int(
                        bar_size
                        * position
                        / max(track.duration, 1)
                    )

                    bar = (
                        "█" * filled
                        + "░" * (bar_size - filled)
                    )

                    print(f"   {bar}")

                    print()

                    if cli.session.crossfade_running:

                        progress = (
                            cli.session.crossfade.progress()
                            * 100
                        )

                        print("🎚️ Crossfade:")
                        print(
                            f"   ACTIVE "
                            f"{progress:.0f}%"
                        )

                        if cli.session.next_track:

                            print()

                            print("▶ Next:")
                            print(
                                "   "
                                f"{cli.session.next_track.title}"
                            )

                    else:

                        print("🎚️ Crossfade:")
                        print("   Inactive")

                    print()

                    print(
                        f"📋 Queue: "
                        f"{len(state.queue)} tracks"
                    )

                time.sleep(1)

        except KeyboardInterrupt:

            print()
            print("Stopping radio...")

        finally:
            stop_file.unlink(missing_ok=True)
            if streamer is not None:
                streamer.stop()
            cli.stop()

    else:

        print(f"Unknown command: {command}")


if __name__ == "__main__":

    main()
