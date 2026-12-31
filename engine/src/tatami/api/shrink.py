"""Shrink: its choices, its From (the sources, the tree and the ticks) and the numbers under it
(docs/stack/jobs.md)."""

import re
import shutil
from dataclasses import replace
from datetime import datetime
from pathlib import Path, PureWindowsPath
from typing import Annotated, Any, Literal, TypedDict

from fastapi import APIRouter, HTTPException, status
from pydantic import Field

from tatami import db, jobs, library, system
from tatami.api.common import ApiModel, Database, Reading, Sampling, Working
from tatami.api.jobs import line_ends
from tatami.core import plan as rules
from tatami.core import ticks
from tatami.core.choices import Format, Originals, Quality
from tatami.core.facts import State
from tatami.core.languages import chosen as chosen_languages
from tatami.core.languages import name_of
from tatami.core.ticks import Tick
from tatami.core.timeline import give_or_take, lay
from tatami.planning import in_reach

router = APIRouter(tags=["shrink"])


class Choices(ApiModel):
    to: Literal["replace", "folder"]
    originals: Originals
    folder: str | None
    quality: Quality
    format: Format
    # Sound and subtitles: the languages "Only these languages" keeps, as ISO 639-2 codes ("eng";
    # "en" and "fre" are taken too); None keeps every track.
    languages: list[str] | None = None


class ChoicesMade(TypedDict, total=False):
    """The choices the owner made just now. One that isn't sent stays as it's kept."""

    to: Literal["replace", "folder"]
    originals: Originals
    folder: str | None
    quality: Quality
    format: Format
    languages: list[str] | None


class Folder(ApiModel):
    kind: Literal["folder"] = "folder"
    path: str
    name: str  # a root's is its whole path
    videos: int
    bytes: int
    ticked: int
    ticked_bytes: int
    tick: Tick
    connected: bool  # its drive is there: the one it was added on, not another with its letter
    found: bool  # on a drive that's there: the folder the owner added, which it is or is under
    reading: bool


class Video(ApiModel):
    kind: Literal["video"] = "video"
    path: str
    name: str
    bytes: int
    label: str | None
    state: State
    reason: str | None
    ticked: bool


type Node = Annotated[Folder | Video, Field(discriminator="kind")]


class Sources(ApiModel):
    roots: list[Node]
    videos: int
    ticked: int
    ticked_bytes: int
    left_alone: int
    already_small: int  # of those: small as they are, or shrunk by Tatami
    reading: bool


class Tree(ApiModel):
    path: str
    children: list[Node]


class Adding(ApiModel):
    paths: list[str]


class Ticking(ApiModel):
    path: str
    ticked: bool


class EncoderUsed(ApiModel):
    name: str
    label: str
    place: Literal["card", "processor"]


class Drive(ApiModel):
    drive: str
    size: int
    free: int
    comes_back: int
    needs: int
    fits: bool


class Spoken(ApiModel):
    """A language the ticked videos' sound or subtitles are in: its code ("eng"; None for tracks
    that don't say), its name, and how many of the ticked videos have it."""

    code: str | None
    name: str
    videos: int


class Plan(ApiModel):
    """The numbers for the ticked videos a job started now would take: those waiting in a job
    already (`in_jobs`) aren't in them. While some are still being read (`reading`) their time
    isn't known, so there's no `work` and no finish. `away` is what Shrink waits for: each folder
    or video added that isn't there now, and the folder copies go to when its drive isn't."""

    videos: int
    reading: int
    in_jobs: int
    bytes: int
    after: int | None
    saves: int | None
    saves_percent: int | None
    work: float | None
    measured: int
    measuring: bool
    guess: bool
    encoder: EncoderUsed | None
    drives: list[Drive]
    away: list[str]
    finish_tonight: str | None
    finish_now: str | None
    give_or_take: float | None
    fits: bool
    problem: str | None
    languages: list[Spoken]


@router.get("/choices")
def get_choices(conn: Database) -> Choices:
    found = library.choices(conn)
    return Choices(
        to="folder" if found.to == "folder" else "replace",
        originals=found.originals,
        folder=found.folder,
        quality=found.quality,
        format=found.format,
        languages=list(found.languages) if found.languages is not None else None,
    )


@router.put("/choices")
def put_choices(body: ChoicesMade, conn: Database, reader: Reading) -> Choices:
    """Keeps the choices sent, and no other: the screen they were made on may still show the
    folder copies go to under a letter its drive had."""
    made: dict[str, Any] = {**body}
    if "languages" in body:
        made["languages"] = chosen_languages(body["languages"])
    if "folder" in body:  # picked, the same one again too: it's on the drive that's there now
        folder = body["folder"]
        made["volume"] = system.volume_at(folder, system.volumes()) if folder else None
    with db.writing(conn):
        library.keep_choices(conn, replace(library.choices(conn), **made))
    reader.changed()
    return get_choices(conn)


@router.get("/sources")
def get_sources(conn: Database, reader: Reading) -> Sources:
    reader.stale()
    return _sources(conn, reader)


@router.post("/sources")
def add_sources(body: Adding, conn: Database, reader: Reading) -> Sources:
    try:
        library.add_sources(conn, body.paths, _now())
    except library.SourceError as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from error
    for path in body.paths:
        reader.ask(path)
    return _sources(conn, reader)


@router.delete("/sources")
def remove_source(path: str, conn: Database, reader: Reading) -> Sources:
    library.remove_source(conn, path)
    reader.changed()
    return _sources(conn, reader)


@router.get("/tree")
def tree(path: str, conn: Database, reader: Reading) -> Tree:
    reader.stale()
    snapshot = library.Snapshot(conn)
    if not any(ticks.at_or_inside(path, root) for root in snapshot.roots):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "That folder isn't under Shrink's From.")
    by_path = {ticks.key(each.path): each for each in snapshot.videos}
    reach = library.Reach(snapshot.sources)
    folders: list[Node] = []
    videos: list[Node] = []
    for child in snapshot.children(path):
        video = by_path.get(ticks.key(child))
        if video is not None:
            videos.append(_video(video, PureWindowsPath(child).name))
        else:
            folders.append(_folder(snapshot, reader, reach, child, PureWindowsPath(child).name))
    folders.sort(key=lambda node: _natural(node.name))
    videos.sort(key=lambda node: _natural(node.name))
    return Tree(path=path, children=folders + videos)


@router.post("/ticks")
def tick(body: Ticking, conn: Database, reader: Reading) -> Sources:
    if not any(ticks.at_or_inside(body.path, root) for root in library.roots(conn)):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "That isn't under Shrink's From.")
    library.set_tick(conn, body.path, body.ticked)
    reader.changed()
    return _sources(conn, reader)


@router.post("/ticks/all")
def tick_all(conn: Database, reader: Reading) -> Sources:
    library.tick_all(conn)
    reader.changed()
    return _sources(conn, reader)


@router.post("/ticks/none")
def tick_none(conn: Database, reader: Reading) -> Sources:
    library.tick_none(conn)
    reader.changed()
    return _sources(conn, reader)


@router.post("/ticks/worth")
def tick_worth(conn: Database, reader: Reading) -> Sources:
    library.tick_worth(conn)
    reader.changed()
    return _sources(conn, reader)


@router.get("/plan")
def get_plan(conn: Database, reader: Reading, sampler: Sampling, worker: Working) -> Plan:
    reader.drives_changed()  # Shrink asks every few seconds while it's open
    snapshot = library.Snapshot(conn)
    chosen = snapshot.choices
    items = library.items(conn, snapshot)
    into = library.drive_of(chosen.folder) if chosen.to == "folder" and chosen.folder else None
    drives = {item.drive for item in items} | ({into} if into else set[str]())
    # A drive another has the letter of isn't here: the room on that one isn't its own.
    reach = library.Reach(snapshot.sources)
    here = {item.drive for item in items if not reach.another(item.path)}
    away = [root for root in snapshot.roots if not reach.there(root)]
    if into and chosen.folder:
        if system.same_drive(chosen.folder, chosen.volume, reach.volumes):
            here.add(into)
        if into not in here or not reach.drive(chosen.folder):
            away.append(chosen.folder)
    numbers = rules.numbers(
        items,
        to="folder" if chosen.to == "folder" else "replace",
        originals=chosen.originals,
        into=into,
        disks={drive: _disk(drive) if drive in here else (0, 0) for drive in drives},
    )
    machine = snapshot.machine
    encoder = machine.encoder
    now = _now()
    hours = jobs.night_hours(conn)
    to_start = snapshot.to_start()
    reading = sum(1 for video in to_start if video.state == "unknown")
    work = numbers.work if not reading else None
    # Start tonight goes behind the jobs in line, so it begins as the last of them ends; Start
    # now goes ahead of them all.
    in_line, ends = line_ends(conn, worker)
    behind = ends if in_line else now
    problem = None
    if encoder is None:
        problem = (
            "This PC has no encoder that works for that format yet: Settings > This PC says why."
        )
    elif chosen.to == "folder" and not chosen.folder:
        problem = "Choose the folder the copies go to."
    elif not numbers.fits:
        short = next(room for room in numbers.rooms if not room.fits)
        if short.size:
            problem = (
                f"{short.drive} needs {jobs.size_words(short.needs)} free at a time and has "
                f"{jobs.size_words(short.free)}. Make room there, or save the copies to a folder "
                "on another drive."
            )
        else:
            instead = "choose a folder on another drive" if into else "untick its videos"
            problem = f"{short.drive} isn't connected. Connect it, or {instead}."
    return Plan(
        videos=numbers.videos,
        reading=reading,
        in_jobs=len(snapshot.ticked()) - len(to_start),
        bytes=numbers.bytes,
        after=numbers.after,
        saves=numbers.saves,
        saves_percent=numbers.saves_percent,
        work=work,
        measured=numbers.measured,
        measuring=sampler.going(in_reach(items, reach), worker.has_card()),
        guess=numbers.guess,
        encoder=EncoderUsed(
            name=encoder.name,
            label=machine.card or encoder.label if encoder.on_card else encoder.label,
            place="card" if encoder.on_card else "processor",
        )
        if encoder is not None
        else None,
        drives=[
            Drive(
                drive=room.drive,
                size=room.size,
                free=room.free,
                comes_back=room.comes_back,
                needs=room.needs,
                fits=room.fits,
            )
            for room in numbers.rooms
        ],
        away=away,
        finish_tonight=lay(work, behind, "tonight", hours).isoformat()
        if work and behind is not None
        else None,
        finish_now=lay(work, now, "now", hours).isoformat() if work else None,
        give_or_take=give_or_take(work, numbers.guess) if work else None,
        fits=numbers.fits and problem is None,
        problem=problem,
        languages=[
            Spoken(code=code, name=name_of(code), videos=count)
            for code, count in library.languages_ticked(snapshot)
        ],
    )


def _sources(conn: Database, reader: Reading) -> Sources:
    snapshot = library.Snapshot(conn)
    roots: list[Node] = []
    by_path = {ticks.key(each.path): each for each in snapshot.videos}
    reach = library.Reach(snapshot.sources)
    for root in snapshot.roots:
        video = by_path.get(ticks.key(root))
        if video is not None:
            roots.append(_video(video, root))
        else:
            roots.append(_folder(snapshot, reader, reach, root, root))
    chosen = snapshot.ticked()
    return Sources(
        roots=roots,
        videos=len(snapshot.videos),
        ticked=len(chosen),
        ticked_bytes=sum(each.bytes for each in chosen),
        left_alone=sum(1 for each in snapshot.videos if each.state in ("small", "left", "shrunk")),
        already_small=sum(1 for each in snapshot.videos if each.state in ("small", "shrunk")),
        reading=reader.reading(),
    )


def _folder(
    snapshot: library.Snapshot, reader: Reading, reach: library.Reach, path: str, name: str
) -> Folder:
    under = snapshot.under(path)
    chosen = [each for each in under if each.ticked]
    connected = reach.drive(path) and not reach.another(path)
    return Folder(
        path=path,
        name=name,
        videos=len(under),
        bytes=sum(each.bytes for each in under),
        ticked=len(chosen),
        ticked_bytes=sum(each.bytes for each in chosen),
        tick=ticks.state(len(chosen), sum(1 for each in under if each.tickable)),
        connected=connected,
        found=not connected or reach.missing(path) is None,
        reading=reader.reading(path),
    )


def _video(video: library.Video, name: str) -> Video:
    return Video(
        path=video.path,
        name=name,
        bytes=video.bytes,
        label=video.facts.label if video.facts is not None else None,
        state=video.state,
        reason=video.reason,
        ticked=video.ticked,
    )


def _natural(name: str) -> list[str | int]:
    """Names in the order people expect: "Part 2" before "Part 10", any case."""
    return [int(part) if part.isdigit() else part for part in re.split(r"(\d+)", name.casefold())]


def _disk(drive: str) -> tuple[int, int]:
    """A drive's size and free bytes; nothing when it isn't there."""
    try:
        usage = shutil.disk_usage(Path(drive + "\\") if drive.endswith(":") else Path(drive))
    except OSError:
        return 0, 0
    return usage.total, usage.free


def _now() -> datetime:
    return datetime.now().astimezone()
