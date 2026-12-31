"""What's ticked on Shrink's tree, by its rules (docs/stack/jobs.md). Pure.

The ticks are a set of paths, folders or videos, none under another: a video is ticked when it or a
folder above it is in the set, and it's worth shrinking (a video already small, left alone or
shrunk is never ticked). So a decision on a path holds for everything under it, and the deepest
decision wins:

- Ticking a path drops the ticks under it and adds it; a folder whose every video that may be
  ticked now is, is ticked whole, in their place (`tick`).
- Unticking a path under a ticked folder splits that folder: everything beside the path, at each
  level down to it, is ticked on its own instead (`untick`).

A ticked folder takes in videos added to it later; a folder part ticked keeps exactly what was
ticked, as nothing above its videos is in the set.
"""

from collections.abc import Callable, Collection, Iterable, Sequence
from typing import Literal

type Tick = Literal["all", "some", "none"]


def key(path: str) -> str:
    """A path as compared: Windows' separators, no separator at its end, any case."""
    return path.replace("/", "\\").rstrip("\\").casefold()


def inside(path: str, folder: str) -> bool:
    """Whether `path` is under `folder` (not the folder itself)."""
    return key(path).startswith(key(folder) + "\\")


def at_or_inside(path: str, folder: str) -> bool:
    return key(path) == key(folder) or inside(path, folder)


def touch(one: str, other: str) -> bool:
    """Whether two paths are the same, or one is under the other."""
    return at_or_inside(one, other) or inside(other, one)


def ticked(path: str, ticks: Collection[str]) -> bool:
    """Whether a path is ticked: it, or a folder above it, is in the set."""
    return any(at_or_inside(path, each) for each in ticks)


def tick(
    ticks: Collection[str],
    path: str,
    ancestors: Sequence[str],
    tickable_under: Callable[[str], Sequence[str]],
) -> frozenset[str]:
    """The ticks with `path` ticked, and everything under it. `ancestors` are the folders above
    it, nearest first, up to its root; `tickable_under` gives the videos under a folder that may
    be ticked. A folder whose every such video is ticked now is ticked whole."""
    if ticked(path, ticks):
        return frozenset(ticks)
    found = {each for each in ticks if not at_or_inside(each, path)} | {path}
    for folder in ancestors:
        videos = tickable_under(folder)
        if not videos or not all(ticked(video, found) for video in videos):
            break
        found = {each for each in found if not at_or_inside(each, folder)} | {folder}
    return frozenset(found)


def untick(
    ticks: Collection[str], path: str, children: Callable[[str], Iterable[str]]
) -> frozenset[str]:
    """The ticks with `path` unticked, and everything under it. A ticked folder above it is
    split: what's beside the path at each level down to it (`children` gives a folder's own
    folders and videos) is ticked on its own instead."""
    found = {each for each in ticks if not at_or_inside(each, path)}
    above = next((each for each in found if inside(path, each)), None)
    if above is None:
        return frozenset(found)
    found.discard(above)
    folder = above
    while key(folder) != key(path):
        step = None
        for child in children(folder):
            if at_or_inside(path, child):
                step = child
            else:
                found.add(child)
        if step is None:
            break
        folder = step
    return frozenset(found)


def state(ticked_count: int, tickable: int) -> Tick:
    """A folder's tick: all of the videos under it that may be ticked, some, or none."""
    if ticked_count <= 0:
        return "none"
    return "all" if ticked_count >= tickable else "some"
