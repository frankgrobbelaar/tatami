"""Naming a sound track's language with Whisper: where it listens, the sound as Whisper hears it,
and what its answers come to."""

import numpy as np
import pytest

from tatami.core.whisper import (
    FRAMES,
    SAMPLE_RATE,
    SURE,
    WINDOW,
    log_mel,
    mel_filters,
    shares,
    verdict,
    windows,
)


def test_a_long_track_is_heard_at_a_quarter_half_and_three_quarters():
    found = windows(3600)

    assert found == [885.0, 1785.0, 2685.0]  # each 30 s window centred on its point


@pytest.mark.parametrize(
    ("length", "starts"),
    [(10, [0.0]), (30, [0.0]), (45, [7.5]), (60, [5.0, 25.0]), (95, [8.75, 32.5, 56.25])],
)
def test_a_short_track_is_heard_in_fewer_windows_inside_it(length: float, starts: list[float]):
    found = windows(length)

    assert found == starts
    assert all(start >= 0 and (start + WINDOW <= length or start == 0) for start in found)


def test_the_sound_becomes_whispers_spectrogram():
    seconds = 2
    tone = np.sin(2 * np.pi * 440 * np.arange(seconds * SAMPLE_RATE) / SAMPLE_RATE)

    heard = log_mel(tone.astype(np.float32), mel_filters(80))

    assert heard.shape == (80, FRAMES)
    assert heard.dtype == np.float32
    assert float(heard.max()) <= 2.0  # Whisper's scale: log10, at most 8 below the loudest
    assert float(heard[:, : seconds * 100].mean()) > float(heard[:, -100:].mean())  # then quiet


def test_whispers_guess_becomes_each_languages_share():
    logits = np.full(51865, -5.0, np.float32)
    logits[50259] = 4.0  # <|en|>
    logits[50266] = 2.0  # <|ja|>
    logits[100] = 50.0  # a word, which isn't a language

    found = shares(logits, {"en": 50259, "ja": 50266, "de": 50261})

    assert sum(found.values()) == pytest.approx(1.0)
    assert found["en"] > found["ja"] > found["de"]
    assert found["en"] == pytest.approx(np.exp(4) / (np.exp(4) + np.exp(2) + np.exp(-5)))


def test_a_language_names_the_track_when_it_holds_enough_of_the_windows():
    sure = [{"ja": 0.95, "en": 0.05}, {"ja": 0.9, "en": 0.1}, {"ja": 0.4, "en": 0.6}]
    unsure = [{"ja": 0.6, "en": 0.4}, {"ja": 0.5, "en": 0.5}]

    assert verdict(sure) == ("ja", pytest.approx((0.95 + 0.9 + 0.4) / 3))
    assert verdict(unsure)[0] is None  # under SURE: Whisper couldn't tell
    assert verdict(unsure)[1] == pytest.approx(0.55)
    assert verdict([]) == (None, 0.0)
    assert SURE == 0.7
