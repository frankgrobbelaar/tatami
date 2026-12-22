"""What the owner chooses for a shrink: how close the copy looks to the original, its format, what
does the work, how much a copy must save and what becomes of the original. Settings > Shrinking
keeps the defaults (tatami/api/settings.py; tatami/preferences.py reads them for the engine).

The quality is judged on each video's worst moment, not its average (VMAF's 1-second means, see
tatami/core/search.py): "Looks the same" is the default.
"""

from typing import Literal

type Quality = Literal["same", "closer", "smaller"]
type Format = Literal["hevc", "av1"]
# What does the work: the graphics card where it can (HEVC on its encoder, AV1 on its AV1 encoder
# if it has one, else SVT-AV1), or everything on the processor (SVT-AV1, whatever the format:
# Tatami's ffmpeg has no x265, which is GPL).
type Worker = Literal["card", "processor"]
# What becomes of an original a copy replaces: kept for `DAYS_KEPT` days, or deleted once the
# copy is checked and in place.
type Originals = Literal["keep", "delete"]

QUALITIES: tuple[Quality, ...] = ("same", "closer", "smaller")
FORMATS: tuple[Format, ...] = ("hevc", "av1")
WORKERS: tuple[Worker, ...] = ("card", "processor")
ORIGINALS: tuple[Originals, ...] = ("keep", "delete")
LEAST_SAVING = 10  # the least a copy must save to be worth it, a whole percent
LEAST_SAVINGS = range(1, 51)  # the least savings that can be chosen
DAYS_KEPT = 7  # the days a replaced original is kept before the daily clear-out deletes it
# The least VMAF a copy's worst moment may score, by quality.
TARGETS: dict[Quality, float] = {"same": 93.0, "closer": 95.0, "smaller": 90.0}
QUALITY_WORDS: dict[Quality, str] = {
    "same": "Looks the same",
    "closer": "Even closer",
    "smaller": "Smaller",
}
FORMAT_NAMES: dict[Format, str] = {"hevc": "HEVC", "av1": "AV1"}
