"""What this PC can do for Tatami, from what it has and what checking it found (tatami/hardware.py
looks, tatami/pc_check.py tests): its graphics cards and processor, each encoder that started on
it (and whether it keeps HDR10's details), which one each format uses, and how fast each goes.
From Kura's (kura/core/hardware.py). Pure.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from typing import Literal

from tatami.core.choices import FORMATS, Format, Worker
from tatami.core.encode import ENCODERS, ORDER, PROCESSOR
from tatami.core.media import Media
from tatami.core.progress import Step
from tatami.core.search import CHECK_SHIFT, window_seconds, windows
from tatami.core.speeds import (
    COPY_SPEED,
    MAKING,
    TEST_PIXELS,
    TEST_RATE,
    Speed,
    kind_of,
    prior,
    work_of,
)

type CardMaker = Literal["nvidia", "amd", "intel", "other"]
type Place = Literal["card", "processor"]

GIB = 1024**3
_INTEGRATED = 2 * GIB  # Intel's and AMD's graphics with less of their own are the processor's
# Windows' listing tells a card's memory only up to this (4 GB less a megabyte): one at it has
# 4 GB or more.
_LISTING_CAP = 0xFFF00000
_VENDORS: dict[str, CardMaker] = {"10de": "nvidia", "1002": "amd", "1022": "amd", "8086": "intel"}


@dataclass(frozen=True)
class Card:
    """A graphics card, or the processor's graphics."""

    name: str  # "NVIDIA GeForce GTX 1660 SUPER"
    maker: CardMaker
    memory: int | None  # bytes of its own; None when Windows doesn't say
    integrated: bool  # the processor's graphics, sharing the PC's memory
    driver: str | None  # its driver's version, as its maker writes it: "617.42"


@dataclass(frozen=True)
class Tried:
    """One encoder, tried on this PC."""

    name: str  # ffmpeg's: "hevc_nvenc"
    works: bool
    problem: str | None  # what it said when it didn't start
    hdr10: bool | None  # it kept HDR10's details; None when that couldn't be tried
    fps: float | None  # frames a second making 1080p; None until it's timed


@dataclass(frozen=True)
class Checked:
    """What checking this PC found."""

    at: str  # when, ISO
    tried: tuple[Tried, ...]
    decode_fps: float | None = None  # a 1080p HEVC 10-bit decode, as the checks decode
    vmaf_fps: float | None = None  # VMAF scoring 1080p, as the search scores
    timed_at: str | None = None  # when it was last timed

    def get(self, name: str) -> Tried | None:
        return next((each for each in self.tried if each.name == name), None)


@dataclass(frozen=True)
class Guesses:
    """The PC check's speeds for one video, before its kind is measured here (in
    tatami/core/speeds.py's units). None where the PC check didn't time what it needs."""

    measuring: float | None = None
    shrinking: float | None = None
    checking: float | None = None

    def of(self, step: Step) -> float | None:
        match step:
            case "measuring":
                return self.measuring
            case "shrinking":
                return self.shrinking
            case "checking":
                return self.checking
            case "swapping":
                return COPY_SPEED


def maker_of(name: str, vendor: str | None = None) -> CardMaker:
    """Who made a card, by its PCI vendor id ("10de") or else its name."""
    if vendor and vendor.casefold() in _VENDORS:
        return _VENDORS[vendor.casefold()]
    lowered = name.casefold()
    if any(word in lowered for word in ("nvidia", "geforce", "quadro")):
        return "nvidia"
    if any(word in lowered for word in ("amd", "radeon")):
        return "amd"
    if "intel" in lowered:
        return "intel"
    return "other"


def is_integrated(maker: CardMaker, memory: int | None) -> bool:
    """Whether a card is the processor's graphics: Intel's and AMD's have little memory of their
    own (dedicated ones have 2 GB or more)."""
    return maker in ("intel", "amd") and (memory is None or memory < _INTEGRATED)


def driver_name(version: str | None, maker: CardMaker) -> str | None:
    """A driver's version as its maker writes it: NVIDIA's "617.42" from Windows'
    "32.0.16.1742"; others' as Windows has it."""
    if version is None:
        return None
    if maker == "nvidia":
        digits = version.replace(".", "")[-5:]
        if len(digits) == 5 and digits.isdigit():
            return f"{int(digits[:3])}.{digits[3:]}"
    return version


def best_card(cards: Sequence[Card]) -> Card | None:
    """The card Tatami works on: the dedicated one with the most memory, else the processor's
    graphics."""
    dedicated = [card for card in cards if not card.integrated]
    if dedicated:
        return max(dedicated, key=lambda card: card.memory or 0)
    return cards[0] if cards else None


def processor_name(name: str | None) -> str | None:
    """A processor as people say it: "Intel Core i5-9600K" for Windows' "Intel(R) Core(TM)
    i5-9600K CPU @ 3.70GHz"."""
    if not name:
        return None
    cleaned = name.replace("(R)", "").replace("(TM)", "").replace("(tm)", "")
    cleaned = cleaned.split(" CPU @")[0].split(" @ ")[0]
    for word in (" Processor", " CPU", " with Radeon Graphics"):
        cleaned = cleaned.replace(word, "")
    return " ".join(cleaned.split()) or None


def cards_from(listed: Sequence[dict[str, object]], memories: dict[str, int]) -> tuple[Card, ...]:
    """The cards Windows lists (Win32_VideoController: its Name, PNPDeviceID, DriverVersion and
    AdapterRAM), each with its own memory as the registry has it (`memories`, by name: the
    listing stops at 4 GB). Only cards on the PC's bus: not Windows' basic or remote display,
    nor a virtual one."""
    found: list[Card] = []
    for entry in listed:
        name = str(entry.get("Name") or "").strip()
        device = str(entry.get("PNPDeviceID") or "")
        if not name or not device.upper().startswith("PCI\\"):
            continue
        vendor = device.upper().split("VEN_")[1][:4] if "VEN_" in device.upper() else None
        maker = maker_of(name, vendor)
        listed_ram = entry.get("AdapterRAM")
        reported = listed_ram if isinstance(listed_ram, int) and listed_ram > 0 else None
        if reported is not None and reported >= _LISTING_CAP:
            reported = max(reported, 4 * GIB)  # at least: the listing can't say more
        memory = memories.get(name) or reported
        driver = entry.get("DriverVersion")
        found.append(
            Card(
                name,
                maker,
                memory,
                is_integrated(maker, memory),
                driver_name(str(driver) if driver else None, maker),
            )
        )
    return tuple(found)


def trying_order(card: Card | None) -> list[str]:
    """Every encoder, in the order the PC check tries them: the best card's own maker's first,
    then the other cards' makers', the processor's last."""
    own = card.maker if card is not None else None
    names = [name for format_ in FORMATS for name in ORDER[format_]]
    return sorted(
        names,
        key=lambda name: (ENCODERS[name].maker == "processor", ENCODERS[name].maker != own),
    )


def chosen(
    checked: Checked | None, card: Card | None, worker: Worker = "card"
) -> dict[Format, str | None]:
    """The encoder each format uses on this PC. With the graphics card doing the work: the best
    card's own maker's when it started, else another card encoder that did, and AV1 on the
    processor (SVT-AV1) when no card's AV1 encoder started. With the processor doing it all:
    SVT-AV1 for AV1 and nothing for HEVC. HEVC has no processor encoder (Tatami's ffmpeg has no
    x265, which is GPL), so it's None on a PC whose card has none too."""
    found: dict[Format, str | None] = {}
    for format_ in FORMATS:
        working = [
            name
            for name in trying_order(card)
            if ENCODERS[name].format == format_ and _works(checked, name)
        ]
        if worker == "processor":
            working = [name for name in working if name == PROCESSOR]
        found[format_] = working[0] if working else None
    return found


def encoder_for(uses: Mapping[Format, str | None], format_: Format, worker: Worker) -> str | None:
    """The encoder a shrink uses for the format chosen (`uses`, from `chosen`): with the processor
    doing the work, SVT-AV1 whatever the format, as the processor can't make HEVC."""
    return uses["av1"] if worker == "processor" else uses[format_]


def keeps_hdr10(checked: Checked | None, encoder: str) -> bool:
    """Whether an encoder was seen to keep HDR10's details here: one that wasn't, or couldn't be
    tried, leaves HDR10 videos alone."""
    tried = checked.get(encoder) if checked is not None else None
    return tried is not None and tried.hdr10 is True


def guesses(checked: Checked | None, encoder: str, media: Media) -> Guesses:
    """How fast each step should go for this video, from the PC check's timings at 1080p scaled
    by the video's pixels a second: a probe encodes its samples, then scores them; a check
    decodes the copy whole, then scores its fresh windows."""
    video = media.video
    if video is None:
        return Guesses()
    return guesses_for(checked, encoder, video.width, video.height, video.rate, media.duration)


def guesses_for(
    checked: Checked | None,
    encoder: str,
    width: int,
    height: int,
    rate: Fraction,
    duration: Fraction | None,
) -> Guesses:
    """`guesses` for a picture this size, at this frame rate, this long."""
    tried = checked.get(encoder) if checked is not None else None
    if checked is None or tried is None or tried.fps is None:
        return Guesses()

    def scaled(fps: float | None, smaller: float = 1.0) -> float | None:
        return prior(fps, width, height, float(rate), smaller=smaller) if fps else None

    # A card's encoder gains only the square root of a smaller picture's pixels; the processor's
    # goes by pixels, as near as matters.
    on_card = ENCODERS[encoder].maker != "processor" if encoder in ENCODERS else True
    making = scaled(tried.fps, MAKING if on_card else 1.0)
    decoding, scoring = scaled(checked.decode_fps, MAKING), scaled(checked.vmaf_fps)
    if making is None or decoding is None or scoring is None:
        return Guesses(shrinking=making)
    measuring = 1 / (1 / making + 1 / scoring)
    fresh = windows(duration, rate, shift=CHECK_SHIFT)
    took = float(duration or 0) / decoding + window_seconds(fresh, duration, rate) / scoring
    checking = work_of("checking", duration, rate) / took if took > 0 else None
    return Guesses(measuring, making, checking)


_HOUR = Fraction(3600)
_TIMED: tuple[Step, ...] = ("measuring", "shrinking", "checking")


@dataclass(frozen=True)
class Hour:
    """How long an hour of 1080p takes an encoder to shrink here."""

    seconds: float | None  # None till the PC check has timed it
    measured_on: int  # the videos that measured it here: 0 while it's the PC check's guess


def hour_of_1080p(checked: Checked | None, encoder: str, speeds: Mapping[str, Speed]) -> Hour:
    """The seconds an hour of 1080p at 24 frames a second (SDR) takes to shrink with `encoder`:
    measuring, shrinking and checking it, each at this PC's speed for 1080p once a video has
    measured it (`speeds`, as tatami/speeds.py keeps them), else the PC check's guess."""
    format_ = ENCODERS[encoder].format
    width, height = 1920, TEST_PIXELS // 1920
    rate = Fraction(TEST_RATE)
    guessed = guesses_for(checked, encoder, width, height, rate, _HOUR)
    seconds = 0.0
    measured_on = 0
    for step in _TIMED:
        kind = kind_of(encoder, format_, width, height, float(rate), False, step)
        kept = speeds.get(kind.key)
        measured = kept if kept is not None and kept.measured > 0 else None
        if step == "shrinking" and measured is not None:
            measured_on = measured.measured
        speed = measured.value if measured is not None else guessed.of(step)
        if not speed:
            return Hour(None, measured_on)
        seconds += work_of(step, _HOUR, rate) / speed
    return Hour(seconds, measured_on)


def _works(checked: Checked | None, name: str) -> bool:
    tried = checked.get(name) if checked is not None else None
    return tried is not None and tried.works
