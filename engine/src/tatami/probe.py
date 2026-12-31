"""Reading what a video holds (tatami/core/media.py says what it means): ffprobe's report on the
container, every track and the chapters, with the first frames of an HDR picture added, where
HDR10+ shows itself; the picture's packets, for the pieces (tatami/core/pieces.py); idet's look
when the file doesn't say whether it's interlaced; and a trial mux of a data track, which only a
moment's work proves its container takes back.

What's read is kept with the video (the `videos` table), keyed by its path, size and modified
time, so a file that hasn't changed is never read twice. A video that was moved or renamed takes
its row with it (`_moved`), and with the row what was measured of it.
"""

import json
import logging
import sqlite3
from datetime import datetime
from pathlib import Path, PureWindowsPath
from typing import cast

from tatami import system
from tatami.core.fields import Json
from tatami.core.media import Media, container_of, media_from_ffprobe
from tatami.core.pieces import MUXERS, Frames, frames_from_packets
from tatami.core.ticks import key
from tatami.ffmpeg import FfmpegError, Programs, run, run_checked

log = logging.getLogger(__name__)

_FIRST_FRAMES = 5  # frames of an HDR picture read for HDR10+'s dynamic metadata
_IDET_FRAMES = 300  # frames idet looks at, at each of three points
_PQ = "smpte2084"
_TIMEOUT = 120  # seconds ffprobe gets for a report (a slow network drive)


def report(programs: Programs, path: Path) -> Json:
    """ffprobe's JSON report on a file, with the first frames of a PQ (HDR) picture."""
    command = [
        *programs.ffprobe,
        *("-v", "error", "-print_format", "json"),
        *("-show_format", "-show_streams", "-show_chapters", str(path)),
    ]
    ran = run(programs, command, timeout=_TIMEOUT)
    if ran.code != 0:
        raise FfmpegError(f"ffprobe couldn't read it: {_said(ran.said)}", ran.said)
    found = _json(ran.out)
    for stream in cast("list[Json]", found.get("streams") or []):
        if stream.get("codec_type") == "video" and stream.get("color_transfer") == _PQ:
            found = {**found, "frames": _first_frames(programs, path, stream.get("index"))}
            break
    return found


def read(programs: Programs, path: Path) -> Media:
    """What a file holds."""
    return media_from_ffprobe(report(programs, path), container_of(path))


def remembered(
    conn: sqlite3.Connection, programs: Programs, path: Path, now: datetime
) -> tuple[int, Media]:
    """What a file holds, as read before when it hasn't changed since, else read now and kept:
    its row in `videos` and its Media."""
    stat = path.stat()
    row = conn.execute(
        "SELECT id, probe FROM videos WHERE path = ? AND size = ? AND modified = ?",
        (str(path), stat.st_size, stat.st_mtime_ns),
    ).fetchone()
    if row is None:
        row = _moved(conn, path, stat.st_size, stat.st_mtime_ns)
    if row is not None:
        return int(row["id"]), media_from_ffprobe(_json(row["probe"]), container_of(path))
    found = report(programs, path)
    with conn:
        conn.execute(
            "INSERT INTO videos (path, size, modified, probe, read_at) VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT (path) DO UPDATE SET size = excluded.size, "
            "modified = excluded.modified, probe = excluded.probe, read_at = excluded.read_at, "
            "interlaced = NULL, refused = NULL, refused_by = NULL",
            (str(path), stat.st_size, stat.st_mtime_ns, json.dumps(found), now.isoformat()),
        )
    (video_id,) = conn.execute("SELECT id FROM videos WHERE path = ?", (str(path),)).fetchone()
    with conn:  # what was found of the file as it was is gone with it
        conn.execute("DELETE FROM searches WHERE video_id = ?", (video_id,))
        conn.execute("DELETE FROM named WHERE video_id = ?", (video_id,))
    return int(video_id), media_from_ffprobe(found, container_of(path))


def _moved(conn: sqlite3.Connection, path: Path, size: int, modified: int) -> sqlite3.Row | None:
    """The row of a video that was moved or renamed to `path`, which goes with it: a video read
    with this size and modified time, in the same kind of file, that isn't where it was read
    (the one read last, of several). So what was read and measured of it (its quality search,
    the tracks named, how a copy of it ended) is kept. A file's size to the byte and its time
    to a ten-millionth of a second don't meet by chance; one still where it was read has a copy
    here, which is read for itself. So is one whose drive isn't connected: this may be its
    backup."""
    found = next(
        (
            row
            for row in conn.execute(
                "SELECT id, path, probe FROM videos WHERE size = ? AND modified = ? "
                "AND path != ? ORDER BY read_at DESC, id DESC",
                (size, modified, str(path)),
            ).fetchall()
            if PureWindowsPath(row["path"]).suffix.casefold() == path.suffix.casefold()
            and (key(row["path"]) == key(str(path)) or _gone(row["path"]))
        ),
        None,
    )
    if found is None:
        return None
    with conn:
        conn.execute("DELETE FROM videos WHERE path = ?", (str(path),))  # what was here before
        conn.execute("UPDATE videos SET path = ? WHERE id = ?", (str(path), found["id"]))
    log.info("%s was moved or renamed: what was read of it is kept", path.name)
    return found


def _gone(path: str) -> bool:
    """Whether a file isn't there any more, though its drive is."""
    return not Path(path).exists() and Path(system.top_of(path)).exists()


def frames(programs: Programs, path: Path, media: Media) -> Frames:
    """The picture's frames from its packets: each one's time and which are keyframes. This
    reads the whole file once (the encoder reads it again right after, mostly from the PC's
    cache)."""
    video = media.video
    if video is None or video.time_base is None:
        raise FfmpegError("It has no picture with times to read.")
    command = [
        *programs.ffprobe,
        *("-v", "error", "-select_streams", str(video.index)),
        *("-show_entries", "packet=pts,duration,flags", "-of", "csv=p=0", str(path)),
    ]
    ran = run(programs, command)
    if ran.code != 0:
        raise FfmpegError(f"ffprobe couldn't read its picture: {_said(ran.said)}", ran.said)
    return frames_from_packets(ran.out.splitlines(), video.time_base)


def interlaced(programs: Programs, path: Path, media: Media) -> bool:
    """idet's look at three stretches of the picture, when the file doesn't say: interlaced
    when more of its frames look it than look progressive."""
    video = media.video
    if video is None:
        return False
    total = {"TFF": 0, "BFF": 0, "Progressive": 0}
    length = float(media.duration or 0)
    for share in (0.25, 0.5, 0.75):
        command = [
            *programs.ffmpeg,
            *("-nostdin", "-v", "info", "-nostats", "-ss", f"{length * share:.3f}"),
            *("-i", str(path), "-map", f"0:{video.index}", "-frames:v", str(_IDET_FRAMES)),
            *("-vf", "idet", "-an", "-sn", "-dn", "-f", "null", "-"),
        ]
        ran = run(programs, command, timeout=_TIMEOUT)
        for line in ran.said:
            if "Multi frame detection" in line:
                for name, value in _counts(line).items():
                    if name in total:
                        total[name] += value
    return total["TFF"] + total["BFF"] > total["Progressive"]


def remembered_interlaced(
    conn: sqlite3.Connection, programs: Programs, video_id: int, path: Path, media: Media
) -> bool:
    """idet's answer, kept with the video once it's asked."""
    row = conn.execute("SELECT interlaced FROM videos WHERE id = ?", (video_id,)).fetchone()
    if row is not None and row["interlaced"] is not None:
        return bool(row["interlaced"])
    answer = interlaced(programs, path, media)
    with conn:
        conn.execute("UPDATE videos SET interlaced = ? WHERE id = ?", (int(answer), video_id))
    return answer


def data_refused(programs: Programs, path: Path, media: Media, work: Path) -> str | None:
    """A data track (a timecode, GPS) the file's own container won't take back, by a trial
    mux of a moment of it into `work`: its codec's or tag's name, or None when all go back."""
    if not media.data:
        return None
    work.mkdir(parents=True, exist_ok=True)
    trial = work / f"trial.{media.container}"
    command = [
        *programs.ffmpeg,
        *("-nostdin", "-v", "error", "-y", "-i", str(path), "-t", "1"),
        *(option for stream in media.data for option in ("-map", f"0:{stream.index}")),
        *("-c", "copy", "-f", MUXERS[media.container], str(trial)),
    ]
    try:
        ran = run(programs, command, timeout=_TIMEOUT)
    finally:
        trial.unlink(missing_ok=True)
    if ran.code == 0:
        return None
    first = media.data[0]
    return first.tags.get("handler_name") or first.codec


def _first_frames(programs: Programs, path: Path, index: object) -> list[object]:
    command = [
        *programs.ffprobe,
        *("-v", "error", "-print_format", "json", "-select_streams", str(index)),
        *("-read_intervals", f"%+#{_FIRST_FRAMES}", "-show_frames"),
        *("-show_entries", "frame=side_data_list", str(path)),
    ]
    ran = run_checked(programs, command, "Reading its first frames", timeout=_TIMEOUT)
    frames = _json(ran.out).get("frames")
    return cast("list[object]", frames) if isinstance(frames, list) else []


def _json(text: str) -> Json:
    try:
        found: object = json.loads(text)
    except ValueError:
        return {}
    return cast("Json", found) if isinstance(found, dict) else {}


def _said(said: list[str]) -> str:
    return said[-1] if said else "it said nothing."


def _counts(line: str) -> dict[str, int]:
    """idet's "Multi frame detection: TFF: 420 BFF: 2 Progressive: 150 Undetermined: 8"."""
    words = line.split("detection:", 1)[-1].replace(":", " ").split()
    found: dict[str, int] = {}
    for name, value in zip(words[::2], words[1::2], strict=False):
        if value.isdigit():
            found[name] = int(value)
    return found
