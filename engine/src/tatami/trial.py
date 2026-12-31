"""A copy tried before any of the work: a moment's made-up picture is put together with everything
else the original holds, by the command that puts the real copy together (`mux_command`), and
read back as the check reads it (tatami/core/checks.py's `unkept`). What a container won't take
back, or gives back changed (a subtitle track that's off, which an MP4 copy turns on), is known
within a second then, not after the hours the copy takes (docs/stack/shrinking.md).

The first trial reads only the original's last second, so it takes no longer for a film than for
a clip. That can be wrong about a video (a track that ended sooner has nothing in it, and an MP4
leaves such a track out), so it only ever lets one by: a video it finds fault with is tried again
with the whole of the original, and only what's wrong then counts. A trial that can't be made or
read (the card is busy, the drive went, there's no room) says nothing of the video: its copy is
checked once it's made, as ever.

What refused a video is kept with it (`videos.refused`), so the tree says so and no job takes it.
It stands for the Tatami that tried, as a newer one may carry more over, and while every track is
kept: "Only these languages" may leave out the one refused.
"""

import logging
import shutil
import sqlite3
from collections.abc import Callable
from fractions import Fraction
from pathlib import Path

from tatami import __version__, probe
from tatami.core import checks
from tatami.core import pieces as cut
from tatami.core.decide import LeftAlone, turned_on, unheld, unkept
from tatami.core.encode import Encoder, picture_options
from tatami.core.media import Media
from tatami.core.pieces import Keeping, Piece
from tatami.ffmpeg import FfmpegError, Programs, Ran, last_words, run, run_checked

log = logging.getLogger(__name__)

_ENDING = 1.0  # seconds of the original the first trial reads: its last
_TIMEOUT = 60  # seconds a step gets, but for the whole original's (a slow network drive)
_RATE, _FRAMES = 24, 12  # the made-up picture: half a second…
_PICTURE = f"testsrc2=size=1280x720:rate={_RATE}"  # …of what the PC check tried the encoder on
_PIECE, _JOINED = "piece.nut", "pieces.txt"


def remembered(
    conn: sqlite3.Connection,
    programs: Programs,
    video_id: int,
    path: Path,
    media: Media,
    encoder: Encoder,
    keep: Keeping,
    work: Path,
    stop: Callable[[], bool] = lambda: False,
) -> LeftAlone | None:
    """Why the video's own container couldn't give back what it holds, or None when a copy could
    keep it: as found before, else tried now and kept."""
    whole = not keep.left_out
    if whole and (known := standing(conn).get(video_id)) is not None:
        return known
    found = refused(programs, path, media, encoder, keep, work, stop)
    if whole and found is not None:
        with conn:
            conn.execute(
                "UPDATE videos SET refused = ?, refused_by = ? WHERE id = ?",
                (found.words, __version__, video_id),
            )
    return found


def standing(conn: sqlite3.Connection) -> dict[int, LeftAlone]:
    """The videos a trial refused with every track kept, by their rows in `videos`, each with
    why: those this Tatami tried."""
    return {
        int(row["id"]): LeftAlone("trial", row["refused"])
        for row in conn.execute(
            "SELECT id, refused FROM videos WHERE refused IS NOT NULL AND refused_by = ?",
            (__version__,),
        )
    }


def refused(
    programs: Programs,
    path: Path,
    media: Media,
    encoder: Encoder,
    keep: Keeping,
    work: Path,
    stop: Callable[[], bool] = lambda: False,
) -> LeftAlone | None:
    """Tries the video's copy in `work` (gone after), with the tracks `keep` says. Raises Stopped
    when asked to stop."""
    video = media.video
    if video is None:
        return None
    out = work / f"trial.{media.container}"

    def muxed(tracks: Keeping, ending: float | None) -> Ran:
        command = cut.mux_command(
            programs.ffmpeg, work / _JOINED, path, media, encoder, out,
            first=video.start or Fraction(0), tag=f"Tatami {__version__}; a trial",
            keeping=tracks, ending=ending,
        )  # fmt: skip
        return run(programs, command, stop=stop, timeout=_TIMEOUT if ending is not None else None)

    def tried(ending: float | None) -> LeftAlone | None:
        ran = muxed(keep, ending)
        if ran.code != 0:
            return unheld(media.container, last_words(ran.said, ran.code))
        copy = probe.read(programs, out)
        found = checks.unkept(media, copy, keep)
        if not found:
            return None
        kind = checks.turned_on(media, copy, keep)
        if kind is not None:
            return turned_on(media.container, kind)
        return unkept(media.container, found[0])

    def picture_alone() -> bool:
        """Whether the made-up picture goes in by itself: if it doesn't, or the original can't
        be opened now, a mux that failed says nothing of the video."""
        only = Keeping(tuple(each for each in keep.tracks if each.index == video.index))
        return muxed(only, _ENDING).code == 0

    try:
        work.mkdir(parents=True, exist_ok=True)
        _make_picture(programs, encoder, work, stop)
        if tried(_ENDING) is None:
            return None
        if shutil.disk_usage(work).free < (media.size or 0):
            log.info("There's no room to try the whole of %s's copy first", path.name)
            return None
        found = tried(None)
        if found is not None and not picture_alone():
            log.warning("Couldn't try %s's copy first: no picture goes in now", path.name)
            return None
    except (FfmpegError, OSError) as error:
        log.warning("Couldn't try %s's copy first: %s", path.name, error)
        return None
    finally:
        shutil.rmtree(work, ignore_errors=True)
    if found is not None:
        log.info("%s is left as it is, by a trial of its copy: %s", path.name, found.words)
    return found


def _make_picture(
    programs: Programs, encoder: Encoder, work: Path, stop: Callable[[], bool]
) -> None:
    """The made-up picture, as a piece of a copy is made, listed as the pieces are to be joined."""
    command = [
        *programs.ffmpeg,
        *("-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i", _PICTURE),
        *("-frames:v", str(_FRAMES), "-output_ts_offset", str(cut.OFFSET)),
        *picture_options(encoder, encoder.starts["same"]),
        *("-f", "nut", str(work / _PIECE)),
    ]
    run_checked(programs, command, "Making a picture to try", stop=stop, timeout=_TIMEOUT)
    piece = Piece(0, 0, _FRAMES, Fraction(0), None, Fraction(_FRAMES, _RATE))
    listed = cut.concat_list([piece], [_PIECE], Fraction(1, _RATE))
    (work / _JOINED).write_text(listed, encoding="utf-8", newline="\n")
