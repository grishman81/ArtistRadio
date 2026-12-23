"""
ArtistRadio Engine
Metadata Reader
"""

from pathlib import Path

from mutagen import File

from .models import Track


def tag_value(tags, *names):
    for name in names:
        try:
            present = name in tags
        except ValueError:  # MP4 keys are illegal in Vorbis comments
            continue
        if present:
            value = tags[name]
            if isinstance(value, list):
                if not value:
                    continue
                return str(value[0])
            return str(value)
    return ""


def album_tag(tags):
    return tag_value(tags, "TALB", "ALBUM", "\xa9alb").strip()


def read_album_tag(filename):
    audio = File(filename)
    return album_tag(audio.tags or {}) if audio is not None else ""


class MetadataReader:

    def read(
        self,
        filename: Path,
    ) -> Track:

        audio = File(filename)

        if audio is None:
            raise ValueError(
                f"Unsupported file: {filename}"
            )

        track = Track()

        track.path = filename
        track.format = (
            filename.suffix.lower()
            .lstrip(".")
        )

        stat = filename.stat()

        track.size = stat.st_size
        track.modified = stat.st_mtime

        tags = audio.tags or {}

        def get_tag(*names):
            return tag_value(tags, *names)

        def number(*names):
            # MP4 stores pairs, ID3 and Vorbis commonly use "3/12".
            raw = get_tag(*names).strip().lstrip("(")
            try:
                return max(0, int(raw.split("/")[0].split(",")[0]))
            except ValueError:
                return 0

        track.track = number("TRCK", "TRACKNUMBER", "trkn")
        track.disc = number("TPOS", "DISCNUMBER", "disk") or 1

        #
        # Artist from folder structure
        #
        # D:\TestLibrary\Artist\Album\Track.mp3
        # D:\TestLibrary\Artist\Track.mp3
        #

        parts = filename.parts

        try:
            root_index = parts.index("TestLibrary")
            if len(parts) <= root_index + 2:
                raise ValueError
            track.artist = parts[root_index + 1]

        except ValueError:

            track.artist = get_tag(
                "TPE1",
                "ARTIST",
                "\xa9ART",
            )


        #
        # Album
        #

        track.album_tag = album_tag(tags)
        track.album = track.album_tag

        if not track.album:

            if len(filename.parts) >= 2:
                track.album = filename.parent.name


        #
        # Title
        #

        track.title = (
            get_tag(
                "TIT2",
                "TITLE",
                "\xa9nam",
            )
            or filename.stem
        )


        #
        # Genre
        #

        track.genre = get_tag(
            "TCON",
            "GENRE",
            "\xa9gen",
        )


        #
        # Year
        #

        year = get_tag(
            "TDRC",
            "DATE",
            "\xa9day",
        )

        if year:

            try:
                track.year = int(
                    year[:4]
                )

            except ValueError:
                track.year = None


        #
        # Audio info
        #

        if hasattr(audio, "info"):

            info = audio.info

            track.duration = round(
                getattr(
                    info,
                    "length",
                    0.0,
                ),
                2,
            )

            track.bitrate = int(
                getattr(
                    info,
                    "bitrate",
                    0,
                )
                / 1000
            )

            track.sample_rate = getattr(
                info,
                "sample_rate",
                0,
            )


        return track
