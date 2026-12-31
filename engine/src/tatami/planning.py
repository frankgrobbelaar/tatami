"""The plan's background measuring (docs/stack/jobs.md): when the ticks or choices change, the
quality search runs on a spread of the ticked videos not yet measured (tatami/core/plan.py chooses
them, across kinds), one at a time, at low priority, till 24 of the ticked videos are measured,
and never while a job has the card: a job starting stops it at once. What it finds is kept with
the video (tatami/search.py), so its job doesn't measure it again.
"""

import logging
import threading
from collections.abc import Callable
from contextlib import closing, suppress
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from tatami import db, library, preferences, probe, search, speeds, trial
from tatami.config import DataPaths
from tatami.core import plan
from tatami.core import speeds as speed_rules
from tatami.core.decide import left_alone
from tatami.core.keeping import keeping
from tatami.ffmpeg import FfmpegError, Programs, Stopped
from tatami.places import Places

log = logging.getLogger(__name__)


class Sampler:
    def __init__(
        self,
        paths: DataPaths,
        programs: Callable[[], Programs | None],
        *,
        now: Callable[[], datetime],
        busy: Callable[[], bool],
        places: Places | None = None,
    ) -> None:
        self._paths = paths
        self._programs = programs
        self._now = now
        self._busy = busy
        self._places = places or Places()
        self._tried: set[tuple[str, str, str]] = set()
        self._lock = threading.Lock()
        self._measuring = False

    def measuring(self) -> bool:
        with self._lock:
            return self._measuring

    def going(self, items: list[plan.Item], card_busy: bool) -> bool:
        """Whether the plan's measuring is still going: a video measuring now, or one still to
        measure while no job has the card."""
        if self.measuring():
            return True
        if card_busy or sum(1 for item in items if item.measured) >= plan.SAMPLES:
            return False
        tried = {path for path, _encoder, _quality in self._tried}
        return any(path not in tried for path in plan.samples(items))

    def __call__(self, stopping: Callable[[], bool]) -> bool:
        """Measures the next video for the plan; False when there's none to measure now."""
        if self._busy():
            return False
        programs = self._programs()
        if programs is None:
            return False
        programs = replace(programs, low=True)
        with closing(db.connect(self._paths.database)) as conn:
            snapshot = library.Snapshot(conn)
            encoder = snapshot.machine.encoder
            if encoder is None:
                return False
            found = in_reach(library.items(conn, snapshot), library.Reach(snapshot.sources))
            if sum(1 for item in found if item.measured) >= plan.SAMPLES:
                return False
            quality = snapshot.choices.quality
            path = next(
                (
                    each
                    for each in plan.samples(found)
                    if (each, encoder.name, quality) not in self._tried
                ),
                None,
            )
            if path is None:
                return False
            self._tried.add((path, encoder.name, quality))
            least = preferences.least_saving(conn)
            with self._lock:
                self._measuring = True
            try:
                video_id, media = probe.remembered(conn, programs, Path(path), self._now())
                if left_alone(media, encoder.format, keeps_hdr10=snapshot.machine.keeps_hdr10):
                    return True
                work = self._places.work_folder(Path(path), Path(path)) / "plan"

                def stop() -> bool:
                    return self._busy() or stopping()

                keep = keeping(media, snapshot.choices.languages, snapshot.named.get(video_id, {}))
                if trial.remembered(
                    conn, programs, video_id, Path(path), media, encoder, keep, work, stop
                ):
                    return True  # its container wouldn't give it all back: nothing to measure
                result = search.find(
                    programs, Path(path), media, encoder, quality, work, least=least, stop=stop
                )
                search.keep(conn, video_id, encoder, quality, result, self._now())
                video = media.video
                if video is not None and result.seconds > 0:
                    measured = speed_rules.work("measuring", media, probes=len(result.probes))
                    kind = speed_rules.kind_of(
                        encoder.name, encoder.format, video.width, video.height,
                        float(video.rate), video.hdr != "none", "measuring",
                    )  # fmt: skip
                    speeds.learn(conn, kind, measured / result.seconds)
            except Stopped:
                self._tried.discard((path, encoder.name, quality))  # measured once it's free
                return False
            except (FfmpegError, OSError) as error:
                log.warning("Couldn't measure %s for the plan: %s", path, error)
            finally:
                with self._lock:
                    self._measuring = False
                with suppress(OSError):  # the video's work folder, when nothing else is in it
                    self._places.work_folder(Path(path), Path(path)).rmdir()
        return True


def in_reach(items: list[plan.Item], reach: library.Reach) -> list[plan.Item]:
    """The videos that can be measured now: one whose drive isn't connected waits for it."""
    return [each for each in items if reach.there(each.path)]
