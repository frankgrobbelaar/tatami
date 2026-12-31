"""Shrink's From: the folders and files the owner added (sources), the videos found under them, read
in the background, and what's ticked (docs/stack/jobs.md).

The reader walks each source (a video by its extension), keeps each video's path, size and
modified time in the file index (`files`), and reads each new or changed one with ffprobe at low
priority, one at a time (tatami/probe.py keeps the report, so a video read before isn't read
again), keeping what the tree and the plan need (tatami/core/facts.py). A folder is read again
when the tree asks for it, and every source when Shrink or Jobs asks and they're a minute old.
What it finds it tells of (`on_change`), so the jobs in line follow it (tatami/following.py).
Between readings it measures a spread of the ticked videos for the plan (tatami/planning.py),
never while a job has the card.

A video's state (worth it, small, left alone, shrunk) comes from its facts with the choices as
they are now (or a job's own), then from what was tried of it: a trial of its copy that refused it,
or its quality search, once one has run (`Snapshot`).
"""

import json
import logging
import os
import sqlite3
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import closing
from copy import copy
from dataclasses import dataclass, replace
from datetime import datetime
from fractions import Fraction
from pathlib import Path, PureWindowsPath
from typing import cast

from tatami import db, hardware, preferences, probe, search, speeds, system, trial
from tatami.config import DataPaths
from tatami.core import ticks as rules
from tatami.core.choices import TARGETS, Format, Originals, Quality
from tatami.core.decide import best_fails, not_worth, stands
from tatami.core.encode import ENCODERS, Encoder, recipe
from tatami.core.facts import VERSION as FACTS_VERSION
from tatami.core.facts import Facts, State, facts_from_json, facts_of, facts_to_json, state_of
from tatami.core.hardware import (
    Checked,
    best_card,
    chosen,
    encoder_for,
    guesses_for,
    keeps_hdr10,
)
from tatami.core.languages import chosen as chosen_languages
from tatami.core.languages import name_of
from tatami.core.plan import Item
from tatami.core.progress import Step
from tatami.core.sizes import in_copy
from tatami.core.speeds import EXPECTED_PROBES, Speed, kind_of, work_of
from tatami.core.ticks import key
from tatami.ffmpeg import FfmpegError, Programs

log = logging.getLogger(__name__)

VIDEOS = frozenset(
    {
        "mkv", "mp4", "m4v", "mov", "ts", "m2ts", "mts", "webm", "avi", "wmv", "flv", "mpg",
        "mpeg", "vob", "3gp", "asf", "ogv", "divx", "mxf",
    }
)  # fmt: skip
_SKIPPED = frozenset(
    {".tatami-work", ".tatami-quarantine", "$recycle.bin", "system volume information"}
)
STALE = 60.0  # seconds after which Shrink or Jobs asking reads every source again
TELL_EVERY = 2.0  # seconds between the reader's words of what it read, while it reads on
_REST = 5.0  # seconds the reader rests with nothing to do; a change wakes it at once
_DEBOUNCE = 2.0  # seconds after the ticks or choices change before the plan's search starts
# Seconds the reader trusts which drives and folders are there while it reads on: an unplugged
# network share can take a while to answer, so they aren't asked after for every video.
_ASK_EVERY = 30.0
CHOICES = "choices"


@dataclass(frozen=True)
class Choices:
    to: str  # replace or folder
    originals: Originals
    folder: str | None
    quality: Quality
    format: Format
    # Sound and subtitles: the languages "Only these languages" keeps ("eng"); None keeps all.
    languages: tuple[str, ...] | None = None
    volume: str | None = None  # of the drive `folder` is on (system.volumes), once it's known


def choices(conn: sqlite3.Connection) -> Choices:
    """Shrink's choices: as kept, else Settings > Shrinking's defaults."""
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (CHOICES,)).fetchone()
    kept: dict[str, object] = {}
    if row is not None:
        try:
            found: object = json.loads(row["value"])
        except ValueError:
            found = None
        if isinstance(found, dict):
            kept = cast("dict[str, object]", found)
    to = kept.get("to")
    originals = kept.get("originals")
    folder = kept.get("folder")
    quality = kept.get("quality")
    format_ = kept.get("format")
    volume = kept.get("volume")
    return Choices(
        to="folder" if to == "folder" else "replace",
        originals=originals if originals in ("keep", "delete") else preferences.originals(conn),
        folder=folder if isinstance(folder, str) and folder else None,
        quality=quality if quality in ("same", "closer", "smaller") else preferences.quality(conn),
        format=format_ if format_ in ("hevc", "av1") else preferences.chosen_format(conn),
        languages=chosen_languages(kept.get("languages")),
        volume=volume if isinstance(volume, str) else None,
    )


def choices_json(chosen_: Choices) -> dict[str, object]:
    """Choices as Shrink and each job keep them."""
    return {
        "to": chosen_.to,
        "originals": chosen_.originals,
        "folder": chosen_.folder,
        "quality": chosen_.quality,
        "format": chosen_.format,
        "languages": list(chosen_.languages) if chosen_.languages is not None else None,
        "volume": chosen_.volume,
    }


def keep_choices(conn: sqlite3.Connection, chosen_: Choices) -> None:
    value = choices_json(chosen_)
    with conn:
        conn.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) "
            "ON CONFLICT (key) DO UPDATE SET value = excluded.value",
            (CHOICES, json.dumps(value)),
        )


class SourceError(Exception):
    """A folder that can't be added as things are, in plain words."""


@dataclass(frozen=True)
class Source:
    """A folder or a video the owner added, and the volume of the drive it's on
    (system.volumes), as a letter can come to hold another drive; None till it's known. One a
    job keeps (`sources_of`) may have been taken off the list since."""

    path: str
    volume: str | None
    listed: bool = True

    @property
    def home(self) -> str:
        """The folder itself, or the one a single video is in."""
        return parent_of(self.path) if _is_video(self.path) else self.path


def sources(conn: sqlite3.Connection) -> list[Source]:
    rows = conn.execute("SELECT path, volume FROM sources ORDER BY id")
    return [Source(row["path"], row["volume"]) for row in rows]


def sources_of(conn: sqlite3.Connection, job_id: int) -> list[Source]:
    """The folders a job's videos are under, on the drives they were on as the job was made: as
    the list has them now, or `listed` False when it hasn't (another drive's folder may be there
    instead). A job from before Tatami 0.6.0 kept none, so the list's are its own."""
    listed = sources(conn)
    row = conn.execute("SELECT sources FROM jobs WHERE id = ?", (job_id,)).fetchone()
    if row is None or row["sources"] is None:
        return listed
    found: list[Source] = []
    for path, volume in cast("dict[str, str | None]", json.loads(row["sources"])).items():
        now = next((each for each in listed if rules.at_or_inside(path, each.path)), None)
        if now is None or not system.same_volume(now.volume, volume):
            found.append(Source(path, volume, listed=False))
        else:
            found.append(Source(now.path, now.volume or volume))
    return found


def of_another_drive(listed: Sequence[Source], own: Sequence[Source]) -> list[str]:
    """The folders on the list where a job's own were (`sources_of`), but on another drive: they
    were added since, and what's in them isn't the job's."""
    return [
        each.path
        for each in listed
        if any(
            rules.touch(each.path, mine.path) and not system.same_volume(each.volume, mine.volume)
            for mine in own
        )
    ]


def roots(conn: sqlite3.Connection) -> list[str]:
    return [each.path for each in sources(conn)]


def add_sources(conn: sqlite3.Connection, paths: list[str], now: datetime) -> None:
    """Adds folders or files, each with its drive's volume: one inside a source already isn't
    added again, and a folder holding sources takes them in. Raises SourceError, adding none,
    when one is where a source of another drive was: that drive isn't connected and this one
    has its letter, so its videos would be taken for the other's."""
    drives = system.volumes()
    with db.writing(conn):
        for path in [os.path.normpath(each) for each in paths]:
            existing = sources(conn)
            for each in existing:
                if (
                    rules.touch(path, each.path)
                    and system.volume_at(path, drives) is not None
                    and not system.same_drive(each.path, each.volume, drives)
                ):
                    raise SourceError(
                        f"{each.path} was added from another drive that was {drive_of(path)} "
                        "then. Take it off the list to add folders from the drive that's "
                        f"{drive_of(path)} now."
                    )
            if any(rules.at_or_inside(path, each.path) for each in existing):
                continue
            for each in existing:
                if rules.inside(each.path, path):
                    conn.execute("DELETE FROM sources WHERE path = ?", (each.path,))
            conn.execute(
                "INSERT INTO sources (path, added_at, volume) VALUES (?, ?, ?)",
                (path, now.isoformat(), system.volume_at(path, drives)),
            )


def remove_source(conn: sqlite3.Connection, path: str) -> None:
    """Takes a source away, with its ticks and the videos found under it."""
    with db.writing(conn):
        found = next((each for each in roots(conn) if key(each) == key(path)), None)
        if found is None:
            return
        conn.execute("DELETE FROM sources WHERE path = ?", (found,))
        for each in [row["path"] for row in conn.execute("SELECT path FROM ticks")]:
            if rules.at_or_inside(each, found):
                conn.execute("DELETE FROM ticks WHERE path = ?", (each,))
        for row in conn.execute("SELECT id, path FROM files").fetchall():
            if rules.at_or_inside(row["path"], found):
                conn.execute("DELETE FROM files WHERE id = ?", (row["id"],))


def connected(path: str) -> bool:
    """Whether a path's drive is there now: an unplugged drive's letter is gone."""
    anchor = PureWindowsPath(path).anchor or Path(path).anchor
    return not anchor or Path(anchor).exists()


class Reach:
    """What can be reached now of the folders the owner added, each drive and each folder asked
    after once (an unplugged network share can take a while to answer).

    A letter isn't a drive. It can come to hold another one (drives swapped, or given new
    letters), and the folder added can go from its own (moved or renamed): everything under it
    is then missing whole, which isn't its videos being moved or deleted. So they wait for it,
    as for a drive that isn't connected, and nothing is forgotten of them."""

    def __init__(
        self, sources_: Sequence[Source], drive_there: Callable[[str], bool] | None = None
    ) -> None:
        """`drive_there` says whether a path's letter is there (`connected`)."""
        self.sources = sources_
        self._drive_there = drive_there or connected
        self.volumes = system.volumes()
        self._drives: dict[str, bool] = {}
        self._homes: dict[str, bool] = {}

    def of(self, sources_: Sequence[Source]) -> Reach:
        """The same for a job's own folders (`sources_of`), no drive asked after twice."""
        found = copy(self)
        found.sources, found._homes = sources_, {}
        return found

    def drive(self, path: str) -> bool:
        """Whether something has the path's letter now."""
        drive = drive_of(path)
        if drive not in self._drives:
            self._drives[drive] = self._drive_there(path)
        return self._drives[drive]

    def another(self, path: str) -> bool:
        """Whether what has the path's letter is another drive than its folder was added on."""
        source = self.source(path)
        return source is not None and not system.same_drive(path, source.volume, self.volumes)

    def missing(self, path: str) -> str | None:
        """For a path whose letter is there: the folder the owner added that it's under, when
        that isn't there (another drive has the letter, or it's gone from its own); else None.
        One gone from its own drive isn't waited for once it's off the list: that's how the
        owner says it's gone for good."""
        source = self.source(path)
        if source is None:
            return None
        home = source.home
        if home not in self._homes:
            self._homes[home] = not self.another(path) and (not source.listed or _is_dir(home))
        return None if self._homes[home] else home

    def there(self, path: str) -> bool:
        """Whether a video's place is there: its drive, and on it the folder it's under."""
        return self.drive(path) and self.missing(path) is None

    def source(self, path: str) -> Source | None:
        """What the owner added that a path is, or is under."""
        return next((each for each in self.sources if rules.at_or_inside(path, each.path)), None)


def _is_dir(path: str) -> bool:
    try:
        return Path(path).is_dir()
    except OSError:
        return False


def drive_of(path: str) -> str:
    """A path's drive as Windows names it: "D:", or a share's "\\\\server\\share"."""
    drive = PureWindowsPath(path).drive
    return drive.upper() if drive else (Path(path).anchor or path)


def walk(root: str, unseen: list[str] | None = None) -> Iterator[tuple[str, int, int]]:
    """Each video under a folder (or the file itself): its path, size and modified time. A
    folder that's there but couldn't be listed (it's locked, or its share dropped a moment) is
    added to `unseen`: what's in it isn't known, which isn't the same as nothing."""
    if Path(root).is_file():
        if _is_video(root):
            stat = Path(root).stat()
            yield root, stat.st_size, stat.st_mtime_ns
        return
    try:
        entries = list(os.scandir(root))
    except FileNotFoundError, NotADirectoryError:
        return  # gone: nothing is under it
    except OSError:
        if unseen is not None:
            unseen.append(root)
        return
    for entry in entries:
        try:
            if entry.is_dir(follow_symlinks=False):
                if entry.name.casefold() not in _SKIPPED:
                    yield from walk(entry.path, unseen)
            elif entry.is_file() and _is_video(entry.name):
                stat = entry.stat()
                yield entry.path, stat.st_size, stat.st_mtime_ns
        except OSError:
            continue


def parent_of(path: str) -> str:
    """The folder a path is in."""
    return str(PureWindowsPath(path).parent)


def _is_video(name: str) -> bool:
    return name.rsplit(".", 1)[-1].casefold() in VIDEOS if "." in name else False


# What a look at a folder found is kept, and a job is made, one at a time. So two looks at once
# (the reader's and the jobs' worker's) don't both add what's new; and a video is either there as
# a job is made, and in it if it's the job's to shrink, or found after it, and so the job's to
# take in (tatami/following.py).
arriving = threading.Lock()


def index(conn: sqlite3.Connection, folder: str, clock: Callable[[], datetime]) -> int:
    """The file index brought up to date under a folder (or a source file): new videos added
    (found at the moment `clock` says once the folder's been looked through), changed ones to
    be read again, gone ones dropped. Nothing is dropped while its place isn't there (`Reach`),
    nor under a folder that couldn't be listed, and nothing is kept of one that isn't under a
    source any more. Returns how many are new, changed or gone."""
    if not Reach(sources(conn)).there(folder):
        return 0
    unseen: list[str] = []
    found = {key(path): (path, size, modified) for path, size, modified in walk(folder, unseen)}
    if not Reach(sources(conn)).there(folder):
        return 0  # its drive went while it was looked through: nothing's known of it
    changed = 0
    with arriving:
        if not any(rules.at_or_inside(folder, each) for each in roots(conn)):
            return 0  # taken off the list, or its drive has another letter, since it was asked
        now = clock().isoformat()
        known = {
            key(row["path"]): row
            for row in conn.execute("SELECT id, path, size, modified FROM files").fetchall()
            if rules.at_or_inside(row["path"], folder)
        }
        with conn:
            for each, row in known.items():
                if each not in found and not any(
                    rules.at_or_inside(row["path"], kept) for kept in unseen
                ):
                    conn.execute("DELETE FROM files WHERE id = ?", (row["id"],))
                    changed += 1
            for each, (path, size, modified) in found.items():
                row = known.get(each)
                if row is None:
                    conn.execute(
                        "INSERT INTO files (path, folder, size, modified, seen_at) "
                        "VALUES (?, ?, ?, ?, ?)",
                        (path, parent_of(path), size, modified, now),
                    )
                    changed += 1
                elif row["size"] != size or row["modified"] != modified:
                    conn.execute(
                        "UPDATE files SET size = ?, modified = ?, video_id = NULL, "
                        "facts = NULL, problem = NULL WHERE id = ?",
                        (size, modified, row["id"]),
                    )
                    changed += 1
    return changed


def read_again(conn: sqlite3.Connection, path: str) -> None:
    """A video Tatami just changed (shrunk in its place, or put back): its size and time as they
    are now, at once, and read again by the reader, so the tree tells of it as it is."""
    try:
        stat = Path(path).stat()
    except OSError:
        return
    with conn:
        conn.execute(
            "UPDATE files SET size = ?, modified = ?, video_id = NULL, facts = NULL, "
            "problem = NULL WHERE path = ?",
            (stat.st_size, stat.st_mtime_ns, path),
        )


def read_one(
    conn: sqlite3.Connection,
    programs: Programs,
    now: datetime,
    *,
    is_there: Callable[[str], bool] | None = None,
) -> bool:
    """Reads the next video not yet read with ffprobe, or whose facts an older Tatami worked out
    (from what was read then, unless the file changed). False when none waits that can be
    reached now: one whose place isn't there (`Reach`) waits for it, and is never taken for
    deleted. `is_there` is what the caller knows of which places are there, when it asked a
    moment ago."""
    is_there = is_there or Reach(sources(conn)).there
    waiting = conn.execute(
        "SELECT id, path FROM files WHERE problem IS NULL AND (facts IS NULL OR "
        "COALESCE(json_extract(facts, '$.version'), 1) < ?) ORDER BY id",
        (FACTS_VERSION,),
    )
    row = next((each for each in waiting if is_there(each["path"])), None)
    waiting.close()
    if row is None:
        return False
    path = Path(row["path"])
    try:
        video_id, media = probe.remembered(conn, programs, path, now)
    except FfmpegError as error:
        with conn:
            conn.execute("UPDATE files SET problem = ? WHERE id = ?", (str(error), row["id"]))
        return True
    except OSError:
        if not Reach(sources(conn)).there(row["path"]):
            return False  # its place went a moment ago: it waits, till the places are asked after
        with conn:  # gone, while its place is there
            conn.execute("DELETE FROM files WHERE id = ?", (row["id"],))
        return True
    stat = path.stat()
    with conn:
        conn.execute(
            "UPDATE files SET video_id = ?, facts = ?, size = ?, modified = ? WHERE id = ?",
            (
                video_id,
                json.dumps(facts_to_json(facts_of(media))),
                stat.st_size,
                stat.st_mtime_ns,
                row["id"],
            ),
        )
    return True


def ticked_paths(conn: sqlite3.Connection) -> frozenset[str]:
    return frozenset(row["path"] for row in conn.execute("SELECT path FROM ticks"))


def keep_ticks(conn: sqlite3.Connection, found: frozenset[str]) -> None:
    with conn:
        conn.execute("DELETE FROM ticks")
        conn.executemany("INSERT INTO ticks (path) VALUES (?)", [(each,) for each in found])


@dataclass(frozen=True)
class Video:
    """A video under the sources, as the tree, the plan and a job see it."""

    id: int
    path: str
    folder: str
    bytes: int
    video_id: int | None
    facts: Facts | None
    state: State
    reason: str | None
    ticked: bool
    after: int | None  # its copy, as its quality search predicted
    measured: bool
    seen_at: str = ""  # when the index first found it

    @property
    def tickable(self) -> bool:
        return self.state in ("worth", "unknown")


@dataclass(frozen=True)
class Machine:
    """The encoder the choices use on this PC, what checking it found, and the card's name."""

    encoder: Encoder | None
    checked: Checked | None
    keeps_hdr10: bool
    card: str | None = None


def machine(conn: sqlite3.Connection, format_: Format) -> Machine:
    facts, checked = hardware.stored(conn)
    worker = preferences.worker(conn)
    card = best_card(facts.cards) if facts is not None else None
    name = encoder_for(chosen(checked, card, worker), format_, worker)
    encoder = ENCODERS[name] if name is not None else None
    hdr10 = keeps_hdr10(checked, name) if name is not None else False
    return Machine(encoder, checked, hdr10, card.name if card is not None else None)


class Snapshot:
    """Every video under the sources with its state and tick, as things are now: by Shrink's
    choices, or by `chosen` (a job's own, for the job)."""

    def __init__(self, conn: sqlite3.Connection, chosen_: Choices | None = None) -> None:
        self.choices = chosen_ or choices(conn)
        self.machine = machine(conn, self.choices.format)
        self.sources = sources(conn)
        self.roots = [each.path for each in self.sources]
        self.ticks = ticked_paths(conn)
        encoder = self.machine.encoder
        format_ = encoder.format if encoder is not None else self.choices.format
        least = preferences.least_saving(conn)
        searches: dict[int, sqlite3.Row] = {}
        if encoder is not None:
            for row in conn.execute(
                "SELECT video_id, setting, predicted_size, tried, tried_words, tried_size, "
                "tried_by FROM searches WHERE encoder = ? AND quality = ? AND recipe = ?",
                (encoder.name, self.choices.quality, recipe(encoder)),
            ):
                searches[row["video_id"]] = row
        made = {
            (key(row["target"]), row["copy_size"])
            for row in conn.execute(
                "SELECT target, copy_size FROM swaps WHERE state IN ('done', 'cleared')"
            )
        }
        self.named = named_tracks(conn)
        self.in_jobs = in_jobs(conn)
        languages = self.choices.languages
        refused = trial.standing(conn)
        self.videos: list[Video] = []
        for row in conn.execute(
            "SELECT id, path, folder, size, video_id, facts, problem, seen_at FROM files "
            "ORDER BY path"
        ):
            facts = facts_from_json(json.loads(row["facts"])) if row["facts"] else None
            found = searches.get(row["video_id"]) if row["video_id"] is not None else None
            named = self.named.get(row["video_id"], {})
            gone = facts.left_out(languages, named) if facts is not None else ()
            # a trial of its copy refused it with every track kept (tatami/trial.py)
            reason = refused.get(row["video_id"]) if not gone else None
            after = None
            if found is not None:
                if found["setting"] is None or found["predicted_size"] is None:
                    reason = reason or best_fails(TARGETS[self.choices.quality])
                else:
                    # what the copy leaves out, as bytes in it
                    left_out = in_copy(sum(track.bytes for track in gone), _container(row["path"]))
                    after = max(int(found["predicted_size"]) - left_out, 0)
                    reason = reason or not_worth(row["size"], after, least)
                    if reason is None and (tried := search.tried_of(found)) is not None:
                        # its copy was made, and left it alone (tatami/search.py)
                        reason = stands(tried, size=row["size"], left_out=left_out, least=least)
            state, why = state_of(
                facts,
                format_,
                keeps_hdr10=self.machine.keeps_hdr10,
                problem=row["problem"],
                searched=(reason.why, reason.words) if reason is not None else None,
                made_here=(key(row["path"]), row["size"]) in made,
            )
            video = Video(
                row["id"], row["path"], row["folder"], row["size"], row["video_id"], facts,
                state, why, False, after, found is not None, row["seen_at"],
            )  # fmt: skip
            ticked = video.tickable and rules.ticked(video.path, self.ticks)
            self.videos.append(replace(video, ticked=True) if ticked else video)

    def under(self, folder: str) -> list[Video]:
        return [each for each in self.videos if rules.at_or_inside(each.path, folder)]

    def ticked(self) -> list[Video]:
        return [each for each in self.videos if each.ticked]

    def to_start(self) -> list[Video]:
        """The ticked videos a job started now would take: those not waiting in one already."""
        return [each for each in self.ticked() if key(each.path) not in self.in_jobs]

    def children(self, folder: str) -> list[str]:
        """A folder's own folders and videos, as the index has them."""
        found: dict[str, str] = {}
        for video in self.videos:
            if not rules.inside(video.path, folder):
                continue
            rest = video.path.replace("/", "\\")[len(folder.rstrip("\\/")) + 1 :]
            first = rest.split("\\", 1)[0]
            child = str(PureWindowsPath(folder) / first)
            found.setdefault(key(child), child)
        return list(found.values())

    def tickable_under(self, folder: str) -> list[str]:
        return [each.path for each in self.under(folder) if each.tickable]

    def ancestors(self, path: str) -> list[str]:
        """The folders above a path, nearest first, up to its source."""
        root = next((each for each in self.roots if rules.at_or_inside(path, each)), None)
        if root is None:
            return []
        found: list[str] = []
        here = parent_of(path)
        while rules.at_or_inside(here, root):
            found.append(here)
            if key(here) == key(root):
                break
            parent = parent_of(here)
            if parent == here:
                break
            here = parent
        return found


def languages_ticked(snapshot: Snapshot) -> list[tuple[str | None, int]]:
    """The languages the ticked videos' sound and subtitles are in, each with how many of those
    videos have it, the most first (then by name), and None (no language) last. A sound track
    Whisper named counts as its language. A language chosen that none of them has is listed with
    none."""
    counts: dict[str | None, int] = dict.fromkeys(snapshot.choices.languages or (), 0)
    for video in snapshot.ticked():
        if video.facts is None:
            continue
        named = snapshot.named.get(video.video_id, {}) if video.video_id is not None else {}
        found: set[str | None] = set()
        for track in video.facts.tracks:
            language = track.language
            if language is None and track.kind == "audio":
                language = named.get(track.index)
            found.add(language)
        for language in found:
            counts[language] = counts.get(language, 0) + 1
    return sorted(
        counts.items(),
        key=lambda item: (item[0] is None, -item[1], name_of(item[0])),
    )


def named_tracks(conn: sqlite3.Connection) -> dict[int, dict[int, str | None]]:
    """The languages Whisper named for sound tracks that don't say their own, by video (its
    probe's row) and track; None where it couldn't tell."""
    found: dict[int, dict[int, str | None]] = {}
    for row in conn.execute("SELECT video_id, track, language FROM named"):
        found.setdefault(int(row["video_id"]), {})[int(row["track"])] = row["language"]
    return found


def _container(path: str) -> str:
    return PureWindowsPath(path).suffix.lower().removeprefix(".")


def in_jobs(conn: sqlite3.Connection) -> frozenset[str]:
    """The videos waiting or being worked on in a job in line, as paths compared (`key`): a
    video waits in one job at a time."""
    return frozenset(
        key(row["path"])
        for row in conn.execute(
            "SELECT job_files.path FROM job_files JOIN jobs ON jobs.id = job_files.job_id "
            "WHERE jobs.state IN ('waiting', 'running', 'paused') "
            "AND job_files.state NOT IN ('done', 'left', 'failed', 'put_back')"
        )
    )


def set_tick(conn: sqlite3.Connection, path: str, ticked: bool) -> None:
    """Ticks or unticks a folder (all under it) or a video, by the tick rules."""
    path = os.path.normpath(path)
    with db.writing(conn):
        snapshot = Snapshot(conn)
        if ticked:
            above = snapshot.ancestors(path)
            found = rules.tick(snapshot.ticks, path, above, snapshot.tickable_under)
        else:
            found = rules.untick(snapshot.ticks, path, snapshot.children)
        keep_ticks(conn, found)


def tick_all(conn: sqlite3.Connection) -> None:
    with db.writing(conn):
        keep_ticks(conn, frozenset(roots(conn)))


def tick_none(conn: sqlite3.Connection) -> None:
    keep_ticks(conn, frozenset())


def tick_worth(conn: sqlite3.Connection) -> None:
    """Exactly the videos worth shrinking, each folder whose every video may be ticked and is
    taking them in whole."""
    with db.writing(conn):
        snapshot = Snapshot(conn)
        found: frozenset[str] = frozenset()
        for video in snapshot.videos:
            if video.state == "worth":
                above = snapshot.ancestors(video.path)
                found = rules.tick(found, video.path, above, snapshot.tickable_under)
        keep_ticks(conn, found)


def estimate(
    machine_: Machine,
    kept: dict[str, Speed],
    facts: Facts | None,
    *,
    measured: bool,
) -> tuple[dict[Step, float], bool]:
    """A video's seconds for each step on this PC (measuring only when it hasn't been), and
    whether they're the PC check's guess: its kind's speed as this PC measured it, else the PC
    check's for its size."""
    encoder = machine_.encoder
    if encoder is None or facts is None or facts.duration <= 0 or facts.rate <= 0:
        return {}, True
    rate = Fraction(facts.rate).limit_denominator(1001000)
    duration = Fraction(facts.duration).limit_denominator(1000)
    guessed = guesses_for(machine_.checked, encoder.name, facts.width, facts.height, rate, duration)
    found: dict[Step, float] = {}
    guess = False
    steps: tuple[Step, ...] = ("shrinking", "checking") if measured else (
        "measuring", "shrinking", "checking")  # fmt: skip
    for step in steps:
        kind = kind_of(
            encoder.name, encoder.format, facts.width, facts.height, facts.rate,
            facts.hdr != "none", step,
        )  # fmt: skip
        speed = kept.get(kind.key)
        value = speed.value if speed is not None and speed.measured > 0 else guessed.of(step)
        if speed is None or speed.measured == 0:
            guess = True
        work = work_of(step, duration, rate, probes=EXPECTED_PROBES)
        found[step] = work / value if value else work  # no speed known: a second a second
    found["swapping"] = 0.0
    return found, guess


def items(conn: sqlite3.Connection, snapshot: Snapshot) -> list[Item]:
    """The ticked videos a job started now would take, as the plan sees them."""
    kept = speeds.kept(conn)
    found: list[Item] = []
    for video in snapshot.to_start():
        steps, guess = estimate(snapshot.machine, kept, video.facts, measured=video.measured)
        facts = video.facts
        kind = (
            (facts.codec, facts.height_class, facts.hdr != "none")
            if facts is not None
            else ("", 0, False)
        )
        found.append(
            Item(
                video.path,
                video.bytes,
                drive_of(video.path),
                kind,
                sum(steps.values()),
                guess,
                video.after,
                video.measured,
                facts is not None and facts.hdr in ("dolby_vision", "hdr10plus"),
            )
        )
    return found


class Reader:
    """The background reader, on a thread of its own: walks what's asked, reads what's new, then
    measures for the plan (`sample`, from tatami/planning.py) while nothing else waits."""

    def __init__(
        self,
        paths: DataPaths,
        programs: Callable[[], Programs | None],
        *,
        now: Callable[[], datetime],
        sample: Callable[[Callable[[], bool]], bool] = lambda _stop: False,
        on_change: Callable[[], object] = lambda: None,
        find_drives: Callable[[sqlite3.Connection], bool] = lambda _conn: False,
    ) -> None:
        """`on_change` is told when the index changed or videos were read (while it reads on,
        every couple of seconds), so the jobs in line follow. `find_drives` looks for drives
        that have another letter now (tatami/drives.py) before every source is read."""
        self._paths = paths
        self._programs = programs
        self._now = now
        self._sample = sample
        self._on_change = on_change
        self._find_drives = find_drives
        self._untold = False  # something changed that `on_change` hasn't been told of
        self._told_at = 0.0
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._stopping = threading.Event()
        self._idle = threading.Event()
        self._idle.set()
        self._asked: set[str] = set()
        self._all = False
        self._read_at = 0.0
        self._volumes: dict[str, str] | None = None  # the drives there, as all was last read
        self._places: tuple[float, Callable[[str], bool]] | None = None  # which are there
        self._busy: set[str] = set()  # folders being walked or read
        self._reading = False
        self._changed_at: float | None = None
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._loop, name="reader", daemon=True)
        self._thread.start()
        self.ask()

    def stop(self) -> None:
        self._stopping.set()
        self._wake.set()
        if self._thread is not None:
            self._thread.join(timeout=10)

    def ask(self, folder: str | None = None) -> None:
        """Reads a folder again, or every source."""
        with self._lock:
            if folder is None:
                self._all = True
            else:
                self._asked.add(folder)
            self._idle.clear()
            self._reading = True
        self._wake.set()

    def stale(self) -> None:
        """Reads every source again when the last reading is a minute old."""
        if time.monotonic() - self._read_at > STALE:
            self._read_at = time.monotonic()  # asked: not again till it's a minute old
            self.ask()

    def drives_changed(self) -> None:
        """Reads every source again at once when a drive came or went, or has another letter,
        since the last reading. Windows says which are there, so no drive is woken to ask."""
        if self._volumes is not None and system.volumes() != self._volumes:
            self.ask()

    def changed(self) -> None:
        """The ticks or choices changed: the plan's measuring starts again in a moment."""
        with self._lock:
            self._changed_at = time.monotonic()
            self._idle.clear()
        self._wake.set()

    def reading(self, path: str | None = None) -> bool:
        with self._lock:
            if path is None:
                return self._reading
            return self._reading and (
                self._all
                or any(rules.at_or_inside(path, each) for each in self._busy)
                or any(rules.at_or_inside(each, path) for each in self._busy)
            )

    def wait(self, timeout: float | None = None) -> bool:
        """Till nothing's left to read or measure now (tests)."""
        return self._idle.wait(timeout)

    def _loop(self) -> None:
        while not self._stopping.is_set():
            try:
                worked = self._next()
            except Exception:  # the reader must outlive any one problem
                log.exception("Reading the sources hit a problem")
                worked = False
            if not worked:
                with self._lock:
                    waiting = self._all or bool(self._asked)
                    if not waiting:
                        self._reading = False
                        self._busy.clear()
                        self._idle.set()
                self._wake.wait(_REST)
                self._wake.clear()

    def _next(self) -> bool:
        with self._lock:
            everything, asked = self._all, set(self._asked)
            self._all, self._asked = False, set()
        with closing(db.connect(self._paths.database)) as conn:
            if everything:
                self._volumes = system.volumes()
                self._untold |= self._find_drives(conn)
            folders = roots(conn) if everything else sorted(asked)
            if folders:
                with self._lock:
                    self._busy.update(folders)
                found = sum(index(conn, folder, self._now) for folder in folders)
                self._places = None  # looked through just now: asked after again
                if everything:
                    self._read_at = time.monotonic()
                if found:
                    self._tell()
            programs = self._programs()
            if programs is not None and read_one(
                conn, programs, self._now(), is_there=self._is_there(conn)
            ):
                with self._lock:
                    self._reading = True
                self._tell(soon=True)
                return True
            if self._untold:
                self._tell()  # the last of what was read
            with self._lock:
                self._reading = False
                self._busy.clear()
                changed = self._changed_at
            if folders:
                return True
        if changed is not None and time.monotonic() - changed < _DEBOUNCE:
            self._wake.wait(_DEBOUNCE)
            return True
        if self._sample(self._stopping.is_set):
            self._tell(soon=True)  # a video measured, or a track named: jobs reckon by it
            return True
        if self._untold:
            self._tell()
        return False

    def _is_there(self, conn: sqlite3.Connection) -> Callable[[str], bool]:
        """Which places are there (`Reach`), asked after once for a while of reading."""
        kept = self._places
        if kept is None or time.monotonic() - kept[0] > _ASK_EVERY:
            kept = (time.monotonic(), Reach(sources(conn)).there)
            self._places = kept
        return kept[1]

    def _tell(self, *, soon: bool = False) -> None:
        """Tells of what was found or read: at once, or with `soon` (a video read, more to
        come) when the last word is a couple of seconds old."""
        if soon and time.monotonic() - self._told_at < TELL_EVERY:
            self._untold = True
            return
        self._untold = False
        self._told_at = time.monotonic()
        try:
            self._on_change()
        except Exception:  # reading goes on whatever became of the word
            log.exception("Telling of what was read hit a problem")
