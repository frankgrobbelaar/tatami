"""What Shrink's tree keeps of a video (its facts), and its state: a Dolby Vision or HDR10+ video
is worth shrinking now, and facts an older Tatami worked out are worked out again."""

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

from tatami import library
from tatami.core.facts import (
    HDR10_WORDS,
    VERSION,
    facts_from_json,
    facts_of,
    facts_to_json,
    state_of,
)
from tatami.ffmpeg import Programs
from tests.core.reports import audio, media, report, video
from tests.core.test_layers import HDR10_PLUS, dovi_record

PQ: dict[str, Any] = {
    "codec_name": "hevc",
    "pix_fmt": "yuv420p10le",
    "color_transfer": "smpte2084",
}
DAY = datetime(2026, 12, 23, 12, 0).astimezone()


def test_a_dolby_vision_video_is_worth_shrinking_into_hevc_and_says_why_not_av1():
    found = facts_of(media("mkv", video(**PQ, side_data_list=[dovi_record()]), audio(1)))

    assert found.hdr == "dolby_vision"
    assert found.pq
    assert state_of(found, "hevc", keeps_hdr10=True) == ("worth", None)
    assert state_of(found, "av1", keeps_hdr10=True) == (
        "left",
        "It's Dolby Vision, which Tatami keeps in HEVC copies: choose HEVC for it.",
    )
    assert state_of(found, "hevc", keeps_hdr10=False) == ("left", HDR10_WORDS)


def test_the_facts_say_which_tatami_worked_them_out_and_whether_the_picture_is_pq():
    plus = facts_of(media("mkv", video(**PQ), audio(1), frames=HDR10_PLUS))

    kept = facts_to_json(plus)

    assert kept["version"] == VERSION
    assert kept["pq"] is True
    assert facts_from_json(kept) == plus


def test_an_older_tatamis_facts_read_their_pq_from_their_hdr():
    old = facts_to_json(facts_of(media("mkv", video(**PQ), audio(1))))
    del old["pq"], old["version"]

    found = facts_from_json(old)

    assert found is not None
    assert found.hdr == "hdr10"
    assert found.pq
    assert state_of(found, "hevc", keeps_hdr10=False) == ("left", HDR10_WORDS)


def test_facts_an_older_tatami_worked_out_are_worked_out_again(
    conn: sqlite3.Connection, tmp_path: Path
):
    folder = tmp_path / "Films"
    folder.mkdir()
    film = folder / "Aurora 2024.mkv"
    film.write_bytes(b"\0" * 1000)
    library.add_sources(conn, [str(folder)], DAY)
    library.index(conn, str(folder), lambda: DAY)
    probe = report(video(**PQ, side_data_list=[dovi_record()]), audio(1))
    stat = film.stat()
    older = facts_to_json(facts_of(media("mkv", video(**PQ), audio(1))))
    older["left"] = {"hevc": ["dolby_vision", "It's Dolby Vision: a re-encode would lose it."]}
    del older["version"]
    with conn:
        conn.execute(
            "INSERT INTO videos (path, size, modified, probe, read_at) VALUES (?, ?, ?, ?, ?)",
            (str(film), stat.st_size, stat.st_mtime_ns, json.dumps(probe), DAY.isoformat()),
        )
        conn.execute("UPDATE files SET facts = ?", (json.dumps(older),))
    never = Programs(("no-ffmpeg",), ("no-ffprobe",))  # read before: ffprobe isn't asked again

    assert library.read_one(conn, never, DAY)
    assert not library.read_one(conn, never, DAY)  # once is enough

    (kept,) = conn.execute("SELECT facts FROM files").fetchone()
    found = facts_from_json(json.loads(kept))
    assert found is not None
    assert found.hdr == "dolby_vision"
    assert found.left["hevc"] is None
    assert json.loads(kept)["version"] == VERSION
