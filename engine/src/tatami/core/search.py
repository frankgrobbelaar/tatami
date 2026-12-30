"""The quality search: the most compressed setting whose copy still looks like the original at its
worst moment. It works like ab-av1's crf-search (MIT, https://github.com/alexheretic/ab-av1): a
few short windows spread across the video are encoded at a setting and scored against the same
frames of the original with VMAF, and the setting moves till the windows' worst second just meets
the target. The windows' size then predicts the copy's. Pure: tatami/search.py runs the commands
built here, and tatami/verify.py runs them again on fresh windows to check a copy.

How a probe is scored:
- each window is read from its start (`-ss`, which decodes from the keyframe before it, so the
  frames are exact) for a fixed count of frames (`trim`), and the windows are joined (`concat`);
- the encoded windows and the original's are lined up frame by frame (`setpts=N/TB`), so the
  encoder's rounding of times can't pair a frame with its neighbour;
- VMAF (libvmaf, the 4K model above 1080p) scores every few frames (`n_subsample`, an odd step so
  it never falls in step with a pattern of frame types), and each window's scores become 1-second
  moving means. The worst moment is the lowest of those; the quality is the mean of every score.
"""

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from pathlib import PurePath

from tatami.core import fields
from tatami.core.encode import Encoder, on_grid, setting_words
from tatami.core.fields import Json
from tatami.core.media import Video

SAMPLE_SECONDS = 8  # each window's length
EDGE = Fraction(3, 100)  # the first and last 3% (titles, credits) aren't sampled
FEWEST, MOST = 4, 10  # windows in a video, by its length
EVERY = 720  # seconds of video each window stands for, about: 4 up to 48 minutes, 10 from 2 hours
WHOLE = 40  # seconds: a video this short is measured whole, in one window
MOST_PROBES = 6
MOST_JUMP = 8  # notches a probe moves at most from the nearest tried
MARGIN = 0.3  # VMAF points the next notch must be predicted to miss by, to stop a probe early
AGAIN_UNDER = 0.5  # a copy made again aims its check's worst moment this close under the target
FLOOR = 0.5  # added to 100 - worst before its log, so a perfect score has one
SEARCH_SHIFT = Fraction(1, 2)  # where in its share of the video each search window sits
CHECK_SHIFT = Fraction(1, 4)  # and each of the check's fresh windows, apart from the search's
SCORED_PER_SECOND = 5  # frames a second VMAF scores, about
MODEL = "vmaf_v0.6.1"
MODEL_4K = "vmaf_4k_v0.6.1"
VMAF_LOG = "vmaf.json"  # written in the work folder, which is ffmpeg's own folder as it scores
_SAME = 1e-9


@dataclass(frozen=True)
class Window:
    """A stretch of the video: from `start` seconds after the file's start, `frames` frames (or
    to its end when None)."""

    start: Fraction
    frames: int | None


@dataclass(frozen=True)
class Score:
    mean: float  # every scored frame's VMAF, averaged
    worst: float  # the lowest 1-second moving mean
    scored: int  # frames scored
    worst_frame: float | None = None  # the middle of that second, among the windows' frames


@dataclass(frozen=True)
class Probe:
    """One setting tried: what its windows scored, and their encoded size."""

    setting: float
    mean: float
    worst: float
    bytes: int  # the windows' picture, encoded
    seconds: float  # the windows' length

    @property
    def bits_per_second(self) -> float:
        return self.bytes * 8 / self.seconds if self.seconds > 0 else 0.0


def windows(
    duration: Fraction | None,
    rate: Fraction,
    *,
    shift: Fraction = SEARCH_SHIFT,
    length: int = SAMPLE_SECONDS,
) -> tuple[Window, ...]:
    """The windows a video is measured in: one window over the whole of a short video; else 4 to
    10 (one for each 12 minutes) of `length` seconds, evenly spread over the video less its first
    and last 3%, each at `shift` through its share."""
    if duration is None or duration <= WHOLE:
        return (Window(Fraction(0), None),)
    count = min(max(math.ceil(duration / EVERY), FEWEST), MOST)
    first = duration * EDGE
    gap = duration * (1 - 2 * EDGE) / count
    frames = max(math.floor(length * rate), 1)
    found: list[Window] = []
    for number in range(count):
        middle = first + (number + shift) * gap
        start = min(max(middle - Fraction(length, 2), Fraction(0)), duration - length)
        found.append(Window(start, frames))
    return tuple(found)


def window_seconds(chosen: Sequence[Window], duration: Fraction | None, rate: Fraction) -> float:
    """How long the windows last, together."""
    total = Fraction(0)
    for window in chosen:
        if window.frames is None:
            total += duration or 0
        else:
            total += window.frames / rate
    return float(total)


def subsample(rate: Fraction) -> int:
    """VMAF's n_subsample: score every n-th frame, about 5 a second, n odd."""
    step = max(round(rate / SCORED_PER_SECOND), 1)
    return step if step % 2 else step - 1 or 1


def model_for(video: Video) -> str:
    """The 4K model for a picture bigger than 1080p, else the usual one."""
    long, short = max(video.width, video.height), min(video.width, video.height)
    return MODEL_4K if long > 1920 or short > 1080 else MODEL


def scores_from(log: Json) -> list[tuple[int, float]]:
    """Each scored frame's number and VMAF from libvmaf's JSON log."""
    found: list[tuple[int, float]] = []
    for frame in fields.mappings(log, "frames"):
        number = fields.whole(frame, "frameNum")
        score = fields.decimal(fields.mapping(frame, "metrics"), "vmaf")
        if number is not None and score is not None:
            found.append((number, score))
    return found


def score(
    scores: Sequence[tuple[int, float]], rate: Fraction, sizes: Sequence[int] | None = None
) -> Score:
    """The mean and the worst 1-second moving mean of a probe's scores. `sizes` are the windows'
    frame counts, in order, so no second spans two windows; None treats them as one."""
    if not scores:
        return Score(0.0, 0.0, 0)
    ordered = sorted(scores)
    mean = sum(value for _, value in ordered) / len(ordered)
    second = max(round(rate), 1)
    worst, middle = math.inf, None
    for part in _parts(ordered, sizes):
        found, where = _worst_second(part, second)
        if found < worst:
            worst, middle = found, where
    if worst == math.inf:
        return Score(mean, mean, len(ordered))
    return Score(mean, worst, len(ordered), middle)


def seconds_at(frame: float, chosen: Sequence[Window], rate: Fraction) -> float:
    """Where a frame of the windows joined (as VMAF numbers them) is in the video, in seconds
    after its start: past the last window, that window's end."""
    passed = 0
    for window in chosen:
        if window.frames is None or frame < passed + window.frames:
            return float(window.start + Fraction(max(frame - passed, 0)) / rate)
        passed += window.frames
    last = chosen[-1]
    return float(last.start + Fraction(last.frames or 0) / rate)


def _parts(
    scores: Sequence[tuple[int, float]], sizes: Sequence[int] | None
) -> list[list[tuple[int, float]]]:
    if not sizes:
        return [list(scores)]
    edges: list[int] = []
    total = 0
    for size in sizes:
        total += size
        edges.append(total)
    parts: list[list[tuple[int, float]]] = [[] for _ in edges]
    which = 0
    for number, value in scores:
        while which < len(edges) - 1 and number >= edges[which]:
            which += 1
        parts[which].append((number, value))
    return [part for part in parts if part]


def _worst_second(part: Sequence[tuple[int, float]], second: int) -> tuple[float, float]:
    """The lowest mean of the scores in any `second` frames running, within one window, and the
    frame in the middle of them; a window shorter than that is one mean, about its middle."""
    numbers = [number for number, _ in part]
    values = [value for _, value in part]
    if numbers[-1] - numbers[0] < second - 1 or len(part) == 1:
        return sum(values) / len(values), (numbers[0] + numbers[-1]) / 2
    worst, middle = math.inf, (numbers[0] + numbers[-1]) / 2
    total = 0.0
    low = 0
    for high, number in enumerate(numbers):
        total += values[high]
        while number - numbers[low] >= second:
            total -= values[low]
            low += 1
        if number - numbers[0] >= second - 1:
            mean = total / (high - low + 1)
            if mean < worst:
                worst, middle = mean, (numbers[low] + number) / 2
    return worst, middle


def found(probes: Iterable[Probe], target: float) -> Probe | None:
    """The answer so far: the most compressed setting that met the target, below every setting
    that didn't (so a lucky pass above a failure is never taken)."""
    tried = list(probes)
    failed = [probe.setting for probe in tried if probe.worst < target]
    lowest_fail = min(failed, default=math.inf)
    passed = [p for p in tried if p.worst >= target and p.setting < lowest_fail]
    return max(passed, key=lambda probe: probe.setting, default=None)


def next_setting(
    encoder: Encoder, target: float, probes: Sequence[Probe], start: float | None = None
) -> float | None:
    """The setting to try next, or None once the search has its answer (or knows there's none).

    VMAF's shortfall from 100 grows about evenly in proportion with each notch of a setting, so
    the search reads settings off a straight line through log(100 - worst): the first try is
    `start` (what similar videos needed) or the encoder's own; one try steps by the encoder's
    usual slope; two or more by the line through the nearest (the secant), jumping at most
    `MOST_JUMP` notches, inside the bracket a pass and a failure make. It ends with a pass next
    to a failure, a pass whose next notch the line says misses by `MARGIN`, the encoder's
    smallest setting passing or its best failing, or `MOST_PROBES` tried."""
    if not probes:
        return on_grid(encoder, start if start is not None else encoder.starts["same"])
    answer = found(probes, target)
    failed = [probe.setting for probe in probes if probe.worst < target]
    lowest_fail = min(failed, default=None)
    low = answer.setting + encoder.notch if answer is not None else encoder.lowest
    high = lowest_fail - encoder.notch if lowest_fail is not None else encoder.highest
    if len(probes) >= MOST_PROBES or low > high + _SAME:
        return None
    if answer is None and lowest_fail is not None and lowest_fail <= encoder.lowest + _SAME:
        return None  # even the best setting fails
    if answer is not None and answer.setting >= encoder.highest - _SAME:
        return None  # the smallest setting passes
    line = _line(encoder, probes, answer, lowest_fail)
    if answer is not None and line.measured:
        after = line.worst_at(answer.setting + encoder.notch)
        if after < target - MARGIN:
            return None  # the next notch would miss: this pass is the answer
    crossing = line.setting_for(target)
    nearest = min(probes, key=lambda probe: abs(probe.setting - crossing)).setting
    jump = MOST_JUMP * encoder.notch
    crossing = min(max(crossing, nearest - jump), nearest + jump)
    steps = math.floor((crossing - encoder.lowest) / encoder.notch + _SAME)
    pick = min(max(encoder.lowest + steps * encoder.notch, low), high)
    if any(abs(probe.setting - pick) < _SAME for probe in probes):
        pick = on_grid(encoder, (low + high) / 2)
    return pick


@dataclass(frozen=True)
class _Line:
    """log(100 - worst + FLOOR) against the setting: a point and a slope."""

    setting: float
    level: float
    slope: float  # per unit of the setting
    measured: bool  # the slope is from two tries, not the encoder's usual

    def setting_for(self, worst: float) -> float:
        return self.setting + (_level(worst) - self.level) / self.slope

    def worst_at(self, setting: float) -> float:
        return 100.0 + FLOOR - math.exp(self.level + (setting - self.setting) * self.slope)


def _line(
    encoder: Encoder, probes: Sequence[Probe], answer: Probe | None, lowest_fail: float | None
) -> _Line:
    """The line through the bracket's two ends, else the two latest tries, else the latest
    with the encoder's usual slope."""
    failure = next(
        (p for p in probes if lowest_fail is not None and p.setting == lowest_fail), None
    )
    if answer is not None and failure is not None:
        pair: tuple[Probe, Probe] | None = (answer, failure)
    elif len(probes) >= 2:
        pair = (probes[-2], probes[-1])
    else:
        pair = None
    usual = encoder.slope / encoder.notch
    if pair is not None:
        one, two = pair
        run = two.setting - one.setting
        rise = _level(two.worst) - _level(one.worst)
        if abs(run) > _SAME and rise / run > _SAME:  # rising, as it should
            return _Line(one.setting, _level(one.worst), rise / run, True)
    last = probes[-1]
    return _Line(last.setting, _level(last.worst), usual, False)


def _level(worst: float) -> float:
    return math.log(max(100.0 - worst, 0.0) + FLOOR)


def setting_again(encoder: Encoder, setting: float, worst: float, target: float) -> float:
    """The setting a copy is made again at, once, when its check's fresh windows fell short
    (their worst moment `worst` at `setting`): as many notches better as the encoder's usual
    slope says those windows need to come within `AGAIN_UNDER` of the target, one at least and
    `MOST_JUMP` at most. One notch, as it was, left 6 of the owner's 66 episodes short again
    after two makes (2026-12-22): they were 2 to 7 points short, and a notch gains 1 to 2."""
    need = (_level(worst) - _level(target - AGAIN_UNDER)) / encoder.slope
    notches = min(max(math.ceil(need - _SAME), 1), MOST_JUMP)
    return on_grid(encoder, setting - notches * encoder.notch)


def predicted_bits(answer: Probe) -> float:
    """The picture's bits a second in the copy, from the windows at the setting found."""
    return answer.bits_per_second


def encode_command(
    ffmpeg: Sequence[str],
    source: PurePath,
    video: int,
    chosen: Sequence[Window],
    picture: Sequence[str],
    out: PurePath,
    *,
    decode: Sequence[str] = (),
) -> list[str]:
    """ffmpeg encoding the windows of the original's picture, joined, at a setting (`picture`):
    each from the keyframe before its start."""
    inputs, graph = _windows_graph(
        source, video, chosen, decode=decode, first=0, label="v", exact=False
    )
    return [
        *ffmpeg,
        *("-nostdin", "-v", "error", "-y", *inputs),
        *("-filter_complex", graph, "-map", "[v]", "-fps_mode", "passthrough", *picture),
        *("-progress", "pipe:1", "-nostats", "-f", "matroska", str(out)),
    ]


def vmaf_command(
    ffmpeg: Sequence[str],
    distorted: PurePath,
    distorted_video: int,
    source: PurePath,
    video: int,
    chosen: Sequence[Window],
    *,
    model: str,
    step: int,
    threads: int,
    windowed: bool,
    decode: Sequence[str] = (),
) -> list[str]:
    """ffmpeg scoring `distorted` against the original's windows with VMAF, writing libvmaf's
    log as `VMAF_LOG` in its own folder. `windowed`: the distorted file is the whole copy, read
    in the same windows (the check); otherwise it holds just the windows, encoded (a probe).
    `decode` is how the distorted file is read, and for a probe the original too (as its sample
    was made). The check always reads the original on the processor: it's what stands between a
    wrong copy and an original, so no card's decoder decides what the original looks like."""
    if windowed:
        inputs, graph = _windows_graph(
            distorted, distorted_video, chosen, decode=decode, first=0, label="dist"
        )
        others, reference = _windows_graph(
            source, video, chosen, decode=(), first=len(chosen), label="ref"
        )
        inputs += others
        graph += ";" + reference
    else:  # the probe as made: unturned, as the original's windows are read
        inputs = [*decode, "-noautorotate", "-i", str(distorted)]
        others, reference = _windows_graph(
            source, video, chosen, decode=decode, first=1, label="ref", exact=False
        )
        inputs += others
        graph = f"[0:{distorted_video}]null[dist];{reference}"
    options = ":".join(
        (
            f"model=version={model}",
            f"n_subsample={step}",
            f"n_threads={threads}",
            "log_fmt=json",
            f"log_path={VMAF_LOG}",
        )
    )
    lined_up = "format=yuv420p10le,setpts=N/TB"
    graph += f";[dist]{lined_up}[d];[ref]{lined_up}[r];[d][r]libvmaf={options}[scored]"
    return [
        *ffmpeg,
        *("-nostdin", "-v", "error", *inputs, "-filter_complex", graph, "-map", "[scored]"),
        *("-progress", "pipe:1", "-nostats", "-f", "null", "-"),
    ]


def _windows_graph(
    path: PurePath,
    video: int,
    chosen: Sequence[Window],
    *,
    decode: Sequence[str],
    first: int,
    label: str,
    exact: bool = True,
) -> tuple[list[str], str]:
    """The inputs reading each window of `path`, and the filters joining them as [label]: from
    its start (`exact`), or from the keyframe before it, which needn't decode the frames between
    (the same keyframe however often it's read, so a probe's encode and its scoring see the same
    frames)."""
    inputs: list[str] = []
    parts: list[str] = []
    names: list[str] = []
    for number, window in enumerate(chosen):
        seek = ["-ss", f"{float(window.start):.6f}"] if window.start else []
        if seek and not exact:
            seek = ["-noaccurate_seek", *seek]
        inputs += [*decode, "-noautorotate", *seek, "-i", str(path)]
        name = f"{label}{number}"
        trim = f"trim=end_frame={window.frames}" if window.frames is not None else "null"
        parts.append(f"[{first + number}:{video}]{trim}[{name}]")
        names.append(f"[{name}]")
    if len(names) == 1:
        join = f"{names[0]}null[{label}]"
    else:
        join = f"{''.join(names)}concat=n={len(names)}:v=1:a=0[{label}]"
    return inputs, ";".join([*parts, join])


def window_sizes(chosen: Sequence[Window]) -> list[int] | None:
    """The windows' frame counts, or None for one window over the whole video."""
    sizes = [window.frames for window in chosen]
    if any(size is None for size in sizes):
        return None
    return [size for size in sizes if size is not None]


def tried_words(encoder: Encoder, probes: Sequence[Probe]) -> str:
    """The settings tried, for a log line: "cq 22 → 93.4, cq 25 → 91.0"."""
    return ", ".join(
        f"{encoder.knob} {setting_words(probe.setting)} → {probe.worst:.1f}" for probe in probes
    )


def probes_to_json(probes: Sequence[Probe]) -> list[Mapping[str, float]]:
    return [
        {
            "setting": probe.setting,
            "mean": probe.mean,
            "worst": probe.worst,
            "bytes": probe.bytes,
            "seconds": probe.seconds,
        }
        for probe in probes
    ]


def probes_from_json(data: object) -> list[Probe]:
    """Probes as `probes_to_json` wrote them; anything unreadable is skipped."""
    found_probes: list[Probe] = []
    for each in fields.mappings({"probes": data}, "probes"):
        setting = fields.decimal(each, "setting")
        mean = fields.decimal(each, "mean")
        worst = fields.decimal(each, "worst")
        size = fields.whole(each, "bytes")
        seconds = fields.decimal(each, "seconds")
        if setting is None or mean is None or worst is None or size is None or seconds is None:
            continue
        found_probes.append(Probe(setting, mean, worst, size, seconds))
    return found_probes
