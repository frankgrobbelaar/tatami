"""Whisper on this PC (tatami/core/whisper.py holds the pure parts): ONNX Runtime with DirectML on
the graphics card, the processor when the card can't, hearing a window of sound and saying what
language it thinks it's in. As Kura's English subtitles run it (kura/speech.py), for one step.

Whisper is a download (downloads.json, "whisper-small"): Tatami fetches it once the owner turns on
"Name sound tracks that have no language". Its encoder hears the window; its decoder's first step
scores the language tokens. Every model call takes its turn under LOCK: two threads on DirectML at
once crash the graphics driver (Kura found it, kura/directml.py), and the reader and a job may
both want Whisper.
"""

import json
import logging
import threading
from pathlib import Path
from typing import Literal, Protocol, cast

import numpy as np

from tatami.core.whisper import log_mel, mel_filters, shares

log = logging.getLogger(__name__)

# The PC's high-performance card: on a laptop with two, its own rather than the processor's
# graphics that drive the screen.
_DIRECTML = ("DmlExecutionProvider", {"performance_preference": "high_performance"})
LOCK = threading.RLock()


class WhisperError(Exception):
    """Whisper couldn't load or hear: why, in words."""


class _Port(Protocol):
    """One of a model's inputs or outputs."""

    @property
    def name(self) -> str: ...

    @property
    def type(self) -> str: ...


class _Session(Protocol):
    """A model loaded in ONNX Runtime: the parts of InferenceSession Tatami uses."""

    def get_inputs(self) -> list[_Port]: ...

    def get_providers(self) -> list[str]: ...

    def run(
        self, outputs: list[str] | None, feeds: dict[str, np.ndarray], /
    ) -> list[np.ndarray]: ...


class Hearing(Protocol):
    """What names a window's language: Whisper (`Whisper`), or a test's stand-in."""

    def shares(self, audio: np.ndarray) -> dict[str, float]: ...


class Whisper:
    """Whisper loaded and ready: `shares` says what language a window of sound is in."""

    def __init__(self, folder: Path, *, graphics: bool = True) -> None:
        """Whisper from its folder, on the graphics card unless `graphics` is False or the card
        can't run it: the processor then."""
        try:
            config = json.loads((folder / "generation_config.json").read_text("utf-8"))
            model = json.loads((folder / "config.json").read_text("utf-8"))
        except (OSError, ValueError) as error:
            raise WhisperError(f"Whisper's files can't be read ({error}).") from error
        try:
            self._languages = {
                str(name).strip("<|>"): int(token) for name, token in config["lang_to_id"].items()
            }
            self._start = int(config["decoder_start_token_id"])
            self._filters = mel_filters(int(model["num_mel_bins"]))
            heads = int(model["decoder_attention_heads"])
            size = int(model["d_model"]) // heads
        except (KeyError, TypeError, ValueError, AttributeError) as error:
            raise WhisperError(f"Whisper's settings aren't as Tatami expects ({error}).") from error
        encoder = _model_file(folder, "encoder_model")
        self._encoder = _session(encoder, graphics=graphics)
        self._decoder = _session(
            _model_file(folder, "decoder_model_merged"), graphics=_on_card(self._encoder)
        )
        if _on_card(self._encoder) and not _on_card(self._decoder):
            self._encoder = _session(encoder, graphics=False)  # each half where the other runs
        inputs = {each.name: each for each in self._decoder.get_inputs()}
        self._past = [name for name in inputs if name.startswith("past_key_values")]
        self._input = self._encoder.get_inputs()[0].name
        self._float = np.float16 if "float16" in self._encoder.get_inputs()[0].type else np.float32
        cache = np.float16 if any("float16" in inputs[n].type for n in self._past) else np.float32
        self._empty = np.zeros((1, heads, 0, size), cache)

    @property
    def place(self) -> Literal["card", "processor"]:
        return "card" if _on_card(self._decoder) else "processor"

    def shares(self, audio: np.ndarray) -> dict[str, float]:
        """Each language's share of Whisper's guess at a window of sound (16 kHz, one channel,
        up to 30 seconds), by its code ("ja")."""
        spectrum = log_mel(audio, self._filters)[None].astype(self._float)
        try:
            with LOCK:
                hidden = self._encoder.run(None, {self._input: spectrum})[0]
                feeds: dict[str, np.ndarray] = {
                    "input_ids": np.array([[self._start]], np.int64),
                    "encoder_hidden_states": hidden,
                    "use_cache_branch": np.array([False]),
                }
                for name in self._past:
                    feeds[name] = self._empty  # unused on the first step
                logits = self._decoder.run(["logits"], feeds)[0]
        except Exception as error:  # ONNX Runtime raises plain Exceptions
            raise WhisperError(f"Whisper couldn't hear it ({error}).") from error
        return shares(np.asarray(logits, np.float32)[0, -1], self._languages)


def _session(path: Path, *, graphics: bool) -> _Session:
    try:
        import onnxruntime as ort  # loaded when first needed: most engines never need it
    except ImportError as error:
        raise WhisperError(f"Tatami couldn't load ONNX Runtime ({error}).") from error
    ort.disable_telemetry_events()  # its Windows builds report use to Microsoft unless told not to
    levels = ort.GraphOptimizationLevel

    def options(level: ort.GraphOptimizationLevel) -> ort.SessionOptions:
        made = ort.SessionOptions()
        made.graph_optimization_level = level
        made.enable_mem_pattern = False  # DirectML asks for both of these
        made.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        made.log_severity_level = 3  # its warnings aren't the owner's business
        return made

    try:
        if graphics:
            try:
                with LOCK:
                    session = ort.InferenceSession(
                        str(path),
                        options(levels.ORT_ENABLE_ALL),
                        providers=[_DIRECTML, "CPUExecutionProvider"],
                    )
                return cast("_Session", session)
            except Exception:  # ONNX Runtime raises plain Exceptions: the card can't, so the CPU
                log.warning("The graphics card couldn't load %s; the processor runs it", path.name)
        # On the processor, the highest level's rewrites break Whisper's half-precision layer
        # norms (ONNX Runtime 1.24 won't load it: Kura found it), so the one below.
        with LOCK:
            session = ort.InferenceSession(
                str(path), options(levels.ORT_ENABLE_EXTENDED), providers=["CPUExecutionProvider"]
            )
        return cast("_Session", session)
    except Exception as error:
        raise WhisperError(f"Tatami couldn't load Whisper ({error}).") from error


def _on_card(session: _Session) -> bool:
    """Whether a model runs on the graphics card, rather than the processor."""
    return "DmlExecutionProvider" in session.get_providers()


def _model_file(folder: Path, part: str) -> Path:
    """Whisper's encoder or merged decoder in its folder, in whichever precision it came."""
    for name in (f"{part}_fp16.onnx", f"{part}.onnx"):
        if (folder / name).is_file():
            return folder / name
    raise WhisperError(f"Whisper in {folder} is missing its {part.split('_')[0]}.")
