# Whisper (naming sound tracks' languages)

[Whisper](https://github.com/openai/whisper), OpenAI's speech model (MIT licence), names the
language of sound tracks that don't say theirs, for Shrink's **Only these languages**. It's off
until the owner turns on **Name sound tracks that have no language** in Settings › Shrinking, which
downloads it once. Without it, a track that doesn't say its language is always kept. It's the same
model Kura makes English subtitles with (Fast), run the same way, for one step.

## Which model, and where it comes from

- **Whisper small**, as [onnx-community/whisper-small](https://huggingface.co/onnx-community/whisper-small)
  exports it to ONNX in half precision (486 MB: the encoder, the merged decoder, its settings and
  its vocabulary). `downloads.json` pins the five files at one commit, each with its size and
  SHA-256, exactly as Kura's list has them (`whisper-small`, fetched `when: "asked"`), and
  `tatami/tools.py` saves them to the data folder's `tools\whisper-small`. In development,
  `TATAMI_WHISPER_SMALL_DIR` can point at a copy that's already on the PC.
- **Small, not medium.** Naming a language needs one step of the decoder, not a transcript: small
  names English said by Windows' own speech synthesizer at 99.96% (the test below), loads in about
  4 s, and hears a 30-second window in about 0.7 s on the owner's GTX 1660 Super (the first, 1.2 s)
  and about 3 s on its processor (measured 2026-12-23). Medium (1.5 GB) would be three times the
  download for nothing the owner would see.
- **ONNX Runtime with DirectML** (`onnxruntime-directml`, MIT, with Microsoft's DirectML inside,
  listed apart in the notices) runs it on the PC's graphics card, any make, and on the processor
  where the card can't. On the processor it loads one optimisation level below the highest, as
  Kura found ONNX Runtime 1.24 breaks Whisper's half-precision layer norms there.

## How a track is named

`tatami/naming.py` runs it; the pure parts are `tatami/core/whisper.py`.

1. **Where it listens.** Three windows of 30 seconds, centred at a quarter, half and three
   quarters of the track's length; fewer for a short one, and one from its start when it's no
   longer than a window (`windows`). Each is read by ffmpeg as Whisper hears sound: 16 kHz, one
   channel, as floats (`-ss`, `-t 30`, `-map 0:<track>`, `-f f32le`).
2. **What it hears.** Each window becomes Whisper's log-mel spectrogram (80 bands, 100 frames a
   second, padded with silence to 30 seconds), the encoder hears it, and the decoder's first step,
   from `<|startoftranscript|>`, scores the token that comes next. Its language tokens' scores
   (`lang_to_id` in the model's generation config), made into shares that add up to one, are its
   guess at the language.
3. **What it comes to.** The windows' shares are averaged. A language holding at least 0.7 of them
   names the track (`SURE`); otherwise Whisper couldn't tell, and the track is kept as it is. A
   window of music or quiet spreads its shares thin, so it can't name a track on its own.
4. **Kept.** The answer goes in the `named` table with the video as read (its language, or none,
   and its share), so a track is heard once. A video read anew (its file changed) forgets it.

## When it runs

- **In the background**, between the reader's other work and before the plan's measuring, never
  while a job has the card: one video at a time, the ticked ones first. So Shrink's tree never
  waits, and Only these languages' list shows the languages Whisper found.
- **In a job**, before a video's measuring: any track it still needs is named before Tatami decides
  what to keep (only with Only these languages chosen).
- **One at a time.** Every call to the model takes its turn under one lock: two threads on DirectML
  at once crash the graphics driver (Kura found it). The model is loaded when first needed and let
  go once it hasn't been used for a minute, freeing the card's memory.
- A track Whisper can't hear (the model won't load, the sound can't be read) stays unnamed and is
  kept; a model that won't load is marked to be downloaded again.

## What it changes in a copy

Only with Only these languages chosen (`tatami/core/keeping.py`): a sound track Whisper named is
kept or left out like any other in that language, and a kept one carries the language in the copy,
as its container writes it ("fre" in an MKV, "fra" in an MP4; `tatami/core/languages.py`). The
check (`core/checks.py`) expects that language on it. With Keep all, nothing Whisper named is
written: the copy keeps every track as it is.

## Tests

- `tests/core/test_whisper.py`: the windows, the spectrogram, the shares and the verdict.
- `tests/test_languages.py`: naming with a stand-in for the model and for ffmpeg: what's kept,
  naming off or the model missing, the background's order and waiting for a job, letting the model
  go.
- `tests/media/test_languages.py`: Windows' own speech synthesizer (`System.Speech`) says a few
  English sentences at test time, they're made a video's sound track that doesn't say its
  language, and Whisper names it English. Skipped without the model (`TATAMI_WHISPER_SMALL_DIR`);
  no recording ever goes in the repo.
