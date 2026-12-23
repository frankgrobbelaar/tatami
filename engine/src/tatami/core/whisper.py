"""Naming a sound track's language with Whisper, OpenAI's speech model (tatami/whisper.py runs it):
where in the track it listens, the sound as Whisper hears it, and what its answers come to. Pure:
numpy, and nothing read or written.

Whisper hears 30 seconds at a time as a log-mel spectrogram. Its decoder's first step, from
<|startoftranscript|>, scores the token that comes next, and its language tokens (<|en|>, <|ja|>…)
are its guess at the language: their scores, made into shares that add up to one, say how sure it
is. A track is heard in three windows, at a quarter, half and three quarters of its length (fewer
when it's short), and the shares averaged: a language holding at least `SURE` of them names it;
otherwise Whisper couldn't tell, and the track is kept as it is. From Kura's English subtitles
(kura/core/speech.py), which hear the same way.
"""

from collections.abc import Mapping, Sequence

import numpy as np

SAMPLE_RATE = 16_000
WINDOW = 30  # seconds Whisper hears at once
N_FFT = 400
HOP = 160
FRAMES = WINDOW * SAMPLE_RATE // HOP  # 3000 spectrogram frames to a window
WINDOWS = 3  # windows a track is heard in, at most
SURE = 0.7  # the share of Whisper's answers a language must hold to name a track


def windows(length: float) -> list[float]:
    """Where each window starts, in seconds, for a track `length` seconds long: three, centred
    at a quarter, half and three quarters of it; fewer for a short one (one a whole 30 seconds
    each), and one from its start when it's no longer than a window."""
    if length <= WINDOW:
        return [0.0]
    count = min(WINDOWS, int(length // WINDOW))
    found: list[float] = []
    for number in range(1, count + 1):
        middle = length * number / (count + 1)
        found.append(round(min(max(middle - WINDOW / 2, 0.0), length - WINDOW), 3))
    return found


def mel_filters(n_mels: int) -> np.ndarray:
    """The mel filter bank Whisper was trained with (librosa's, Slaney's scale and areas)."""
    freqs = np.linspace(0, SAMPLE_RATE / 2, N_FFT // 2 + 1)
    f_sp, min_log_hz = 200.0 / 3, 1000.0
    min_log_mel = min_log_hz / f_sp
    logstep = np.log(6.4) / 27.0

    def to_mel(hz: float) -> float:
        return float(
            min_log_mel + np.log(hz / min_log_hz) / logstep if hz >= min_log_hz else hz / f_sp
        )

    mels = np.linspace(to_mel(0.0), to_mel(SAMPLE_RATE / 2), n_mels + 2)
    points = np.where(
        mels >= min_log_mel, min_log_hz * np.exp(logstep * (mels - min_log_mel)), f_sp * mels
    )
    gaps = np.diff(points)
    ramps = points[:, None] - freqs[None, :]
    weights = np.zeros((n_mels, len(freqs)))
    for i in range(n_mels):
        weights[i] = np.maximum(0, np.minimum(-ramps[i] / gaps[i], ramps[i + 2] / gaps[i + 1]))
    weights *= (2.0 / (points[2 : n_mels + 2] - points[:n_mels]))[:, None]
    return weights.astype(np.float32)


def log_mel(audio: np.ndarray, filters: np.ndarray) -> np.ndarray:
    """A window of sound as Whisper hears it: its log-mel spectrogram, 100 frames a second, a
    whole window's (`FRAMES` frames), with silence after the sound as Whisper pads it."""
    sound = np.zeros(2 * WINDOW * SAMPLE_RATE, np.float32)
    heard = audio[: WINDOW * SAMPLE_RATE].astype(np.float32)
    sound[: len(heard)] = heard
    window = np.hanning(N_FFT + 1)[:-1].astype(np.float32)  # periodic, as Whisper's
    padded = np.pad(sound, (N_FFT // 2, N_FFT // 2), mode="reflect")
    index = np.arange(N_FFT)[None, :] + HOP * np.arange(FRAMES)[:, None]
    power = np.abs(np.fft.rfft(padded[index] * window, axis=1)) ** 2
    spectrum = np.log10(np.maximum(filters @ power.T.astype(np.float32), 1e-10))
    spectrum = np.maximum(spectrum, spectrum.max() - 8.0)
    return ((spectrum + 4.0) / 4.0).astype(np.float32)


def shares(logits: np.ndarray, languages: Mapping[str, int]) -> dict[str, float]:
    """What Whisper's first step makes of a window: each language's share of its guess, from the
    scores of the tokens that come next (`logits`, a row of the vocabulary) and each language's
    token ("ja": its number)."""
    codes = list(languages)
    scores = np.array([float(logits[languages[code]]) for code in codes], np.float64)
    weights = np.exp(scores - scores.max())
    total = float(weights.sum())
    return {code: float(weight) / total for code, weight in zip(codes, weights, strict=True)}


def verdict(heard: Sequence[Mapping[str, float]]) -> tuple[str | None, float]:
    """The language the windows' shares name (Whisper's code, "ja"), with its average share; None
    when no language holds at least `SURE` of them, or nothing was heard."""
    if not heard:
        return None, 0.0
    totals: dict[str, float] = {}
    for each in heard:
        for code, share in each.items():
            totals[code] = totals.get(code, 0.0) + share
    code, total = max(totals.items(), key=lambda item: item[1])
    share = total / len(heard)
    return (code if share >= SURE else None), share
