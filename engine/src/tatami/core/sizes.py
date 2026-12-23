"""How many bytes each part of a video takes: the picture's bit rate, and everything else (sound,
subtitles, fonts), from what the file says or, where it doesn't, from what such a track usually
takes. The quality search predicts a copy's size from these, and "already small" reads the
picture's bit rate. Pure.
"""

from collections.abc import Collection
from fractions import Fraction

from tatami.core.media import Media, Stream

FLAC_SHARE = 0.6  # FLAC's size beside the PCM it holds, about
# Bits a second a sound track of each kind usually takes, per channel, when the file doesn't say.
_PER_CHANNEL = {
    "aac": 64_000,
    "opus": 48_000,
    "vorbis": 64_000,
    "mp3": 96_000,
    "mp2": 96_000,
    "ac3": 96_000,
    "eac3": 128_000,
    "dts": 256_000,
    "truehd": 600_000,
    "mlp": 600_000,
    "flac": 400_000,
    "alac": 400_000,
}
_IMAGE_SUBTITLES = frozenset({"hdmv_pgs_subtitle", "dvd_subtitle", "dvb_subtitle", "xsub"})
_IMAGE_SUBTITLE_RATE = 30_000  # bits a second: a film's PGS subtitles are tens of megabytes
_TEXT_SUBTITLE_RATE = 200
# What a container adds over its tracks, as a share of the whole: a transport stream's packets
# carry headers every 188 bytes; MKV and MP4 add little.
OVERHEAD = {"ts": 0.05, "m2ts": 0.05, "mts": 0.05}
_OTHER_OVERHEAD = 0.004


def video_bit_rate(media: Media) -> int | None:
    """The picture's bits a second: as the file says, else the file's own rate less what its
    other tracks take. None when neither can be told."""
    video = media.video
    if video is None:
        return None
    if video.bit_rate:
        return video.bit_rate
    if not media.size or not media.duration:
        return None
    whole = media.size * 8 / media.duration
    others = sum(_rate(stream) for stream in media.streams if stream.index != video.index)
    rest = whole * (1 - _overhead(media.container)) - others
    return round(rest) if rest > 0 else None


def other_bytes(media: Media, *, flac: bool, without: Collection[int] = ()) -> int:
    """What the tracks other than the picture take in a copy: each as it is, PCM as FLAC when
    `flac` (the container takes FLAC), fonts and covers as they are; the tracks `without` (by
    index) left out."""
    video = media.video
    total = Fraction(0)
    for stream in media.streams:
        if (video is not None and stream.index == video.index) or stream.index in without:
            continue
        total += _bytes(media, stream, flac=flac)
    return round(total)


def track_bytes(media: Media, stream: Stream, *, flac: bool) -> int:
    """What one track other than the picture takes in a copy, as `other_bytes` counts it."""
    return round(_bytes(media, stream, flac=flac))


def in_copy(bytes_: int, container: str) -> int:
    """Tracks' bytes as a copy in `container` takes them, its own share added."""
    return round(bytes_ / (1 - _overhead(container)))


def _bytes(media: Media, stream: Stream, *, flac: bool) -> Fraction:
    seconds = media.duration or Fraction(0)
    size = Fraction(stream.size) if stream.size else _rate(stream) * seconds / 8
    if flac and stream.integer_pcm:
        size *= Fraction(FLAC_SHARE)
    return size


def predict_size(media: Media, video_bits_per_second: float, *, flac: bool) -> int:
    """A copy's size: the picture at `video_bits_per_second` for the whole length, the other
    tracks as `other_bytes` says, and the container's own share."""
    seconds = float(media.duration or 0)
    tracks = video_bits_per_second * seconds / 8 + other_bytes(media, flac=flac)
    return round(tracks / (1 - _overhead(media.container)))


def _rate(stream: Stream) -> Fraction:
    """Bits a second a track other than the picture takes, as the file says or usually."""
    if stream.bit_rate:
        return Fraction(stream.bit_rate)
    match stream.kind:
        case "audio":
            return Fraction(_audio_rate(stream))
        case "subtitle":
            images = stream.codec in _IMAGE_SUBTITLES
            return Fraction(_IMAGE_SUBTITLE_RATE if images else _TEXT_SUBTITLE_RATE)
        case _:
            return Fraction(0)


def _audio_rate(stream: Stream) -> int:
    channels = stream.channels or 2
    if stream.codec.startswith("pcm_") and stream.sample_rate and stream.bits:
        return stream.sample_rate * channels * stream.bits
    return _PER_CHANNEL.get(stream.codec, 96_000) * channels


def _overhead(container: str) -> float:
    return OVERHEAD.get(container, _OTHER_OVERHEAD)
