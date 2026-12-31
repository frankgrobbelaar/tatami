"""ffprobe's reports, made up for tests: the parts Tatami reads, with made-up values."""

from typing import Any

from tatami.core.decide import READ_AS
from tatami.core.media import Media, media_from_ffprobe

MASTERING_HEVC = {
    "side_data_type": "Mastering display metadata",
    "red_x": "34000/50000",
    "red_y": "16000/50000",
    "green_x": "13250/50000",
    "green_y": "34500/50000",
    "blue_x": "7500/50000",
    "blue_y": "3000/50000",
    "white_point_x": "15635/50000",
    "white_point_y": "16450/50000",
    "min_luminance": "1/10000",
    "max_luminance": "10000000/10000",
}
MASTERING_AV1 = {
    "side_data_type": "Mastering display metadata",
    "red_x": "44564/65536",
    "red_y": "20972/65536",
    "green_x": "17367/65536",
    "green_y": "45220/65536",
    "blue_x": "9830/65536",
    "blue_y": "3932/65536",
    "white_point_x": "20493/65536",
    "white_point_y": "21561/65536",
    "min_luminance": "2/16384",
    "max_luminance": "256000/256",
}
LIGHT = {"side_data_type": "Content light level metadata", "max_content": 1000, "max_average": 400}


def video(index: int = 0, **changes: Any) -> dict[str, Any]:
    stream: dict[str, Any] = {
        "index": index,
        "codec_type": "video",
        "codec_name": "h264",
        "profile": "High",
        "width": 1920,
        "height": 1080,
        "r_frame_rate": "24000/1001",
        "avg_frame_rate": "24000/1001",
        "pix_fmt": "yuv420p",
        "field_order": "progressive",
        "color_primaries": "bt709",
        "color_transfer": "bt709",
        "color_space": "bt709",
        "color_range": "tv",
        "time_base": "1/1000",
        "start_time": "0.000000",
        "disposition": {"default": 1},
        "tags": {"language": "und"},
    }
    stream.update(changes)
    return stream


def audio(index: int, codec: str = "aac", **changes: Any) -> dict[str, Any]:
    stream: dict[str, Any] = {
        "index": index,
        "codec_type": "audio",
        "codec_name": codec,
        "channels": 2,
        "sample_rate": "48000",
        "start_time": "0.000000",
        "disposition": {"default": 1},
        "tags": {"language": "eng"},
    }
    stream.update(changes)
    return stream


def subtitle(index: int, codec: str = "subrip", **changes: Any) -> dict[str, Any]:
    stream: dict[str, Any] = {
        "index": index,
        "codec_type": "subtitle",
        "codec_name": codec,
        "disposition": {},
        "tags": {"language": "eng"},
    }
    stream.update(changes)
    return stream


def attachment(index: int, name: str = "Made Up Sans.ttf") -> dict[str, Any]:
    return {
        "index": index,
        "codec_type": "attachment",
        "codec_name": "ttf",
        "disposition": {},
        "tags": {"filename": name, "mimetype": "font/ttf"},
    }


def report(
    *streams: dict[str, Any],
    duration: str = "1200.000000",
    size: int = 2_400_000_000,
    format_name: str = "matroska,webm",
    tags: dict[str, str] | None = None,
    chapters: list[dict[str, Any]] | None = None,
    frames: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    found: dict[str, Any] = {
        "format": {
            "format_name": format_name,
            "duration": duration,
            "size": str(size),
            "start_time": "0.000000",
            "bit_rate": str(round(size * 8 / float(duration))),
            "tags": tags or {},
        },
        "streams": list(streams) or [video(), audio(1)],
        "chapters": chapters or [],
    }
    if frames is not None:
        found["frames"] = frames
    return found


def media(container: str = "mkv", *streams: dict[str, Any], **changes: Any) -> Media:
    """What a file named .`container` holds, and the kind of file its name says unless
    `format_name` says another."""
    changes.setdefault("format_name", READ_AS.get(container, container))
    return media_from_ffprobe(report(*streams, **changes), container)
