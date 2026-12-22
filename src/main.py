"""
ArtistRadio Engine
Main
"""

import sys
from pathlib import Path

from src import config

from src.library.manager import LibraryManager
from src.library.library import Library

from src.playlist.history import PlaylistHistory
from src.playlist.randomizer import PlaylistRandomizer
from src.playlist.engine import PlaylistEngine
from src.playlist.mode import PlaylistMode

from src.station.manager import StationManager
from src.station.generator import StationGenerator

from src.radio.engine import RadioEngine
from src.radio.session import RadioSession
from src.radio.storage import RadioStorage
from src.radio.history import PlaybackHistory

from src.audio.player import AudioPlayer

from src.console.app import ConsoleApp


VERSION = "1.0.0rc1"


RADIO_STATE_FILE = Path(
    "radio_state.json"
)

RADIO_HISTORY_FILE = Path(
    "radio_history.json"
)


def show_help():

    print(
        """
ArtistRadio

Usage:

  python -m src.main
      Start radio

  python -m src.main --scan
      Rebuild music library

  python -m src.main --info
      Show library information

  python -m src.main --help
      Show help

  python -m src.main --version
      Show version
"""
    )


def show_info():

    library = Library(
        config.DATABASE_FOLDER
    )

    stations = StationManager(
        library,
        None,
    )

    generator = StationGenerator(
        library,
        None,
    )

    for station in generator.generate():

        stations.add(
            station
        )

    print()
    print(
        f"ArtistRadio v{VERSION}"
    )

    print()
    print("Library:")
    print(
        f"  Artists: {len(library.get_artists())}"
    )
    print(
        f"  Tracks: {library.count_tracks()}"
    )

    print()
    print("Stations:")

    for station in stations.all():

        print(
            f"  {station.name}"
        )

    library.close()


def handle_cli():

    if "--help" in sys.argv:

        show_help()
        return True


    if "--version" in sys.argv:

        print(
            f"ArtistRadio v{VERSION}"
        )
        return True


    if "--info" in sys.argv:

        show_info()
        return True


    return False


def select_station(
    stations: StationManager,
):

    available = stations.all()

    print()
    print("Available stations:")

    for index, station in enumerate(
        available,
        start=1,
    ):

        print(
            f"{index}. {station.name}"
        )


    while True:

        choice = input(
            "Select station: "
        ).strip()

        try:

            return available[
                int(choice) - 1
            ]

        except (
            ValueError,
            IndexError,
        ):

            print(
                "Invalid selection"
            )


def restore_station(
    stations: StationManager,
    storage: RadioStorage,
):

    state = storage.load()

    if not state.station:
        return None


    station = stations.get(
        state.station
    )

    if station is None:
        return None


    try:

        station.set_mode(
            PlaylistMode(state.mode)
        )

    except ValueError:

        station.set_mode(
            PlaylistMode.RANDOM
        )

    print()
    print(
        f"Last station: {station.name}"
    )
    print(
        f"Mode: {station.get_mode().name.title()}"
    )
    print(
        "1. Continue"
    )
    print(
        "2. Choose another"
    )


    choice = input(
        "> "
    ).strip()


    if choice == "1":

        return station


    return None


def rebuild_library():

    database = (
        config.DATABASE_FOLDER
        / "library.db"
    )

    if database.exists():

        database.unlink()


    manager = LibraryManager(
        music_root=config.MUSIC_ROOT,
        database_folder=config.DATABASE_FOLDER,
    )

    try:

        manager.build()

    finally:

        manager.close()


def main():

    if handle_cli():

        return


    if "--scan" in sys.argv:

        print(
            "Rebuilding library..."
        )

        rebuild_library()

        print(
            "Library rebuild complete."
        )

        return


    manager = LibraryManager(
        music_root=config.MUSIC_ROOT,
        database_folder=config.DATABASE_FOLDER,
    )


    try:

        manager.build()


        library = Library(
            config.DATABASE_FOLDER
        )


        playlist_history = PlaylistHistory()


        randomizer = PlaylistRandomizer(
            playlist_history
        )


        playlist = PlaylistEngine(
            randomizer,
            playlist_history,
        )


        stations = StationManager(
            library,
            playlist,
        )


        generator = StationGenerator(
            library,
            playlist,
        )


        for station in generator.generate():

            stations.add(
                station
            )


        print(
            f"Loaded stations: {stations.count}"
        )


        storage = RadioStorage(
            RADIO_STATE_FILE
        )


        playback_history = PlaybackHistory(
            RADIO_HISTORY_FILE
        )


        restored = False


        station = restore_station(
            stations,
            storage,
        )


        if station is not None:

            restored = True

        else:

            station = select_station(
                stations
            )


        radio = RadioEngine(
            station
        )


        player = AudioPlayer()


        session = RadioSession(
            radio,
            storage,
            player,
            playback_history,
        )


        session.start()


        if restored:

            track = session.resume_playback()

            if track:

                print(
                    f"Now playing: {track.title}"
                )


        console = ConsoleApp(
            session,
            stations,
        )


        console.run()


    finally:

        manager.close()


if __name__ == "__main__":

    main()