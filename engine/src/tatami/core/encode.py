"""The encoders Tatami shrinks with, and the ffmpeg options that make the picture with each.

HEVC is 10-bit Main10 on the graphics card's own encoder: NVIDIA's NVENC, AMD's AMF or Intel's
Quick Sync, whichever the PC check found working. AV1 ("Smallest") is the card's own AV1 encoder
where it has one, else SVT-AV1 on the processor. Every picture is made 10-bit, 8-bit sources
too. Each encoder has one quality setting the search moves (NVENC's constant quality, AMF's
constant P-frame quantiser, Quick Sync's global quality, SVT-AV1's CRF): lower is a better
picture, higher a smaller one. AMF runs on constant quantisers, as Kura's did, because their
direction is certain: its QVBR level couldn't be proven to run the same way without an AMD card,
and the search needs higher to mean smaller. AV1's quantisers run from 0 to 255, four steps for
each of HEVC's. Neither AMF nor Quick Sync could be tried on the PC Tatami was built on, so their
options are as Kura's and AMD's and Intel's documents give them, and the PC check is what proves
them. Kura's tuned NVENC, AMF and Quick Sync options are where these started. Pure.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

from tatami.core.choices import Format, Quality

type Maker = Literal["nvidia", "amd", "intel", "processor"]

SVT_PRESET = 8  # SVT-AV1's: about twice real time at 1080p on six cores (docs/stack/shrinking.md)
# NVENC's constant quality stops at a ceiling of its own (about 12 Mbps at 1080p) unless it's
# given one: a grainy video then never reaches its look, however low the setting. This one is
# never what limits it.
NVENC_CEILING = ("-maxrate", "400M", "-bufsize", "800M")
# The graphics card decodes the original where it can, and ffmpeg uses the processor where it
# can't: at 4K the processor's decoding is what holds the encoder back (2.5 times as slow on the
# owner's PC, docs/stack/shrinking.md).
CARD_DECODING = ("-hwaccel", "auto")
# What a graphics card may decode: the formats it reads frame for frame as the processor does
# (compared on the owner's PC, 2026-12-31). MPEG-4 with B-frames came out of the card wrong in
# places (moving parts drawn where the frame before had them, 14 frames of 180), and a copy made
# from that reading, checked against the same reading, passed. Everything else is read on the
# processor, which is quick at the sizes such videos have.
CARD_DECODES = frozenset({"h264", "hevc", "vp9", "av1"})
_DECODER_BYTES = 20  # a decoder's memory on the card for each pixel of its picture, about
_DECODERS_BUDGET = 2 * 1024**3  # what one command's decoders may take of the card's memory


@dataclass(frozen=True)
class Encoder:
    """One of ffmpeg's encoders, as Tatami drives it."""

    name: str  # ffmpeg's: "hevc_nvenc"
    format: Format
    maker: Maker
    label: str  # as people know it: "NVIDIA's encoder (NVENC)"
    knob: str  # its quality setting's name, as the tag says: "cq"
    lowest: float  # the best picture the search tries
    highest: float  # the smallest
    notch: float  # one step of the setting
    starts: Mapping[Quality, float]  # where a search starts without a better guess
    # How much a notch raises log(100 - VMAF) of a worst moment, about: how far a search's
    # second try steps (tatami/core/search.py)
    slope: float

    @property
    def on_card(self) -> bool:
        return self.maker != "processor"


def _starts(same: float, closer: float, smaller: float) -> dict[Quality, float]:
    return {"same": same, "closer": closer, "smaller": smaller}


ENCODERS: dict[str, Encoder] = {
    each.name: each
    for each in (
        Encoder(
            "hevc_nvenc", "hevc", "nvidia", "NVIDIA's encoder (NVENC)", "cq",
            12, 40, 1, _starts(26, 24, 29), 0.12,
        ),
        Encoder(
            "hevc_amf", "hevc", "amd", "AMD's encoder (AMF)", "qp",
            12, 40, 1, _starts(26, 24, 29), 0.12,
        ),
        Encoder(
            "hevc_qsv", "hevc", "intel", "Intel Quick Sync", "global_quality",
            12, 40, 1, _starts(26, 24, 29), 0.12,
        ),
        Encoder(
            "av1_nvenc", "av1", "nvidia", "NVIDIA's encoder (NVENC)", "cq",
            16, 50, 1, _starts(34, 31, 38), 0.10,
        ),
        Encoder(
            "av1_amf", "av1", "amd", "AMD's encoder (AMF)", "qp",
            48, 220, 4, _starts(136, 124, 152), 0.07,
        ),
        Encoder(
            "av1_qsv", "av1", "intel", "Intel Quick Sync", "global_quality",
            12, 45, 1, _starts(28, 26, 32), 0.10,
        ),
        Encoder(
            "libsvtav1", "av1", "processor", "SVT-AV1 on the processor", "crf",
            16, 55, 1, _starts(34, 31, 38), 0.07,
        ),
    )
}  # fmt: skip
# Each format's encoders, the graphics cards' first: the first this PC starts is the one it uses.
ORDER: dict[Format, tuple[str, ...]] = {
    "hevc": ("hevc_nvenc", "hevc_amf", "hevc_qsv"),
    "av1": ("av1_nvenc", "av1_amf", "av1_qsv", "libsvtav1"),
}
PROCESSOR = "libsvtav1"  # what makes AV1 on a PC without an encoder on its card


def setting_words(setting: float) -> str:
    """A setting as ffmpeg takes it: 24, or 24.5."""
    return f"{setting:g}"


def picture_options(encoder: Encoder, setting: float) -> list[str]:
    """The output options that make the picture with `encoder` at `setting`, 10-bit."""
    value = setting_words(setting)
    whole = round(setting)
    match encoder.name:
        case "hevc_nvenc" | "av1_nvenc":
            profile = ["-profile:v", "main10"] if encoder.format == "hevc" else []
            return [
                *("-c:v", encoder.name, "-preset", "p5", "-tune", "hq", "-rc", "vbr"),
                *("-cq", value, "-b:v", "0", *NVENC_CEILING, "-spatial-aq", "1", *profile),
                *("-pix_fmt", "p010le"),
            ]
        case "hevc_amf" | "av1_amf":
            profile = ["-profile:v", "main10"] if encoder.format == "hevc" else []
            keyframes = max(round(setting - 2 * encoder.notch), 0)  # a little finer, as Kura's
            return [
                *("-c:v", encoder.name, "-usage", "transcoding", "-quality", "quality"),
                *("-rc", "cqp", "-qp_i", str(keyframes), "-qp_p", str(whole), *profile),
                *("-pix_fmt", "p010le"),
            ]
        case "hevc_qsv" | "av1_qsv":
            profile = ["-profile:v", "main10"] if encoder.format == "hevc" else []
            return [
                *("-c:v", encoder.name, "-preset", "slower", "-global_quality", str(whole)),
                *profile,
                *("-pix_fmt", "p010le"),
            ]
        case "libsvtav1":
            return [
                *("-c:v", "libsvtav1", "-preset", str(SVT_PRESET), "-crf", str(whole)),
                *("-pix_fmt", "yuv420p10le"),
            ]
        case _:
            raise ValueError(f"Tatami has no encoder called {encoder.name}.")


def decoding(inputs: int, width: int, height: int, codec: str) -> tuple[str, ...]:
    """How a command reading a video `inputs` times (a window each) decodes it: on the graphics
    card when its format is one the card reads as the processor does (`CARD_DECODES`) and that
    many decoders of this picture fit the budget (ten windows of 4K do, twenty don't), else on
    the processor."""
    fits = inputs * max(width * height, 1) * _DECODER_BYTES <= _DECODERS_BUDGET
    return CARD_DECODING if fits and codec in CARD_DECODES else ()


def on_grid(encoder: Encoder, setting: float) -> float:
    """A setting on the encoder's notches, within the range the search tries."""
    steps = round((setting - encoder.lowest) / encoder.notch)
    snapped = encoder.lowest + steps * encoder.notch
    return min(max(snapped, encoder.lowest), encoder.highest)


def recipe(encoder: Encoder) -> str:
    """How an encoder is driven, its setting aside: a search made another way is made again."""
    return " ".join(picture_options(encoder, 0))
