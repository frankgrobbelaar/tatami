"""Shrink's and the Jobs screen's routes, as the screens call them: the sources, the tree and its
ticks, the choices, the plan, making a job, the job now with its nights, the actions, and
forgetting records. The worker isn't running here (tests/test_jobs.py runs it)."""

import json
import sqlite3
from datetime import datetime, time, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tatami import hardware, library
from tatami.core import timeline
from tatami.core.facts import Facts, facts_to_json
from tatami.hardware import Facts as PcFacts
from tests.test_jobs import CHECKED, DAY, MB, NVIDIA

HEVC = Facts("HEVC · 1080p", "hevc", 1920, 1080, 25.0, "none", 600.0, False,
             {"hevc": ("small", "Already small: it's HEVC."), "av1": None})  # fmt: skip
H264 = Facts("H.264 · 1080p", "h264", 1920, 1080, 25.0, "none", 600.0, False,
             {"hevc": None, "av1": None})  # fmt: skip


def read(conn: sqlite3.Connection, folder: Path) -> None:
    """What the background reader does: the videos found and their facts kept."""
    library.index(conn, str(folder), DAY)
    with conn:
        for row in conn.execute("SELECT id, path FROM files").fetchall():
            facts = HEVC if row["path"].endswith("Phone 2.mp4") else H264
            conn.execute(
                "UPDATE files SET facts = ? WHERE id = ?",
                (json.dumps(facts_to_json(facts)), row["id"]),
            )


def a_job(client: TestClient, conn: sqlite3.Connection, folder: Path, when: str) -> int:
    """A job made from four made-up videos, read and ticked."""
    (folder / "Holidays").mkdir(parents=True)
    for name in ("Concert 2018.mkv", "Holidays/Beach.mkv", "Part 10.mkv", "Part 2.mkv"):
        (folder / name).write_bytes(b"\0" * 2 * MB)
    hardware.keep(conn, PcFacts((NVIDIA,), "Intel Core i5-9600K", 6, 24 * 2**30), CHECKED)
    client.post("/sources", json={"paths": [str(folder)]})
    read(conn, folder)
    client.post("/ticks/all")
    return int(client.post("/jobs", json={"when": when}).json()["id"])


def test_the_job_now_says_why_its_finish_moved(
    client: TestClient, conn: sqlite3.Connection, tmp_path: Path
):
    job_id = a_job(client, conn, tmp_path / "Videos", "now")
    assert client.get("/jobs").json()["now"]["why"] is None  # nothing has moved it yet

    began = datetime.now().astimezone() - timedelta(minutes=30)
    with conn:
        conn.execute(
            "UPDATE jobs SET state = 'running', started_at = ?, paused_for = 1200 WHERE id = ?",
            (began.isoformat(), job_id),
        )
    now = client.get("/jobs").json()["now"]
    assert now["why"] == "Paused for 20 min"
    assert now["lastNight"] is None  # a job for now has no nights


def test_a_job_for_tonight_says_how_last_nights_estimate_went(
    client: TestClient, conn: sqlite3.Connection, tmp_path: Path
):
    job_id = a_job(client, conn, tmp_path / "Videos", "tonight")
    moment = datetime.now().astimezone()
    hours = timeline.Hours(time(23, 0), time(7, 0))
    night = timeline.night_begin(moment, hours)
    if timeline.at_night(moment, hours):
        night -= timedelta(days=1)
    steps = {
        "measuring": {"estimate": 10.0, "took": 12.0},
        "shrinking": {"estimate": 100.0, "took": 150.0},
        "checking": {"estimate": 20.0, "took": 30.0},
        "swapping": {"estimate": 0.0, "took": 0.0},
    }
    with conn:
        conn.execute(
            "UPDATE jobs SET state = 'running', started_at = ? WHERE id = ?",
            (night.isoformat(), job_id),
        )
        conn.execute(
            "UPDATE job_files SET state = 'done', steps = ?, ended_at = ? WHERE id = "
            "(SELECT MIN(id) FROM job_files WHERE job_id = ?)",
            (json.dumps(steps), (night + timedelta(hours=2)).isoformat(), job_id),
        )

    last = client.get("/jobs").json()["now"]["lastNight"]
    assert last == {"said": pytest.approx(130.0), "took": pytest.approx(192.0)}


def test_jobs_in_line_move_and_one_runs_now_in_place_of_the_job_now(
    client: TestClient, conn: sqlite3.Connection, tmp_path: Path
):
    first = a_job(client, conn, tmp_path / "Videos", "now")
    second, third = (client.post("/jobs", json={"when": "tonight"}).json()["id"] for _ in range(2))

    def order() -> list[int]:
        screen = client.get("/jobs").json()
        return [screen["now"]["id"], *(job["id"] for job in screen["next"])]

    assert order() == [first, second, third]
    assert client.post(f"/jobs/{third}/move", json={"to": 0}).status_code == 200
    assert order() == [first, third, second]
    assert client.post(f"/jobs/{first}/move", json={"to": 1}).status_code == 409

    moved = client.post(f"/jobs/{second}/run-now").json()
    assert (moved["id"], moved["when"]) == (second, "now")
    assert order() == [second, first, third]
    assert client.get("/jobs").json()["swappedFrom"] == first
    assert client.post("/jobs/swap-back").json()["id"] == first
    assert order() == [first, second, third]
    assert client.get("/jobs").json()["swappedFrom"] is None
    assert client.post("/jobs/swap-back").status_code == 409
    client.post(f"/jobs/{second}/run-now")
    assert client.post("/jobs/99/run-now").status_code == 404

    client.post(f"/jobs/{third}/cancel")
    assert client.post(f"/jobs/{third}/run-now").status_code == 409
    over = client.get("/jobs").json()["done"][0]["jobs"][0]
    assert over["id"] == third
    assert over["bytesAfter"] == over["bytesBefore"]  # cancelled before any was shrunk


def test_shrink_and_jobs(client: TestClient, conn: sqlite3.Connection, tmp_path: Path):
    folder = tmp_path / "Videos"
    (folder / "Holidays").mkdir(parents=True)
    for name in ("Concert 2018.mkv", "Holidays/Beach.mkv", "Part 10.mkv", "Part 2.mkv",
                 "Phone 2.mp4"):  # fmt: skip
        (folder / name).write_bytes(b"\0" * 2 * MB)
    hardware.keep(conn, PcFacts((NVIDIA,), "Intel Core i5-9600K", 6, 24 * 2**30), CHECKED)

    added = client.post("/sources", json={"paths": [str(folder)]}).json()
    assert added["roots"][0] | {"reading": False} == {
        "kind": "folder", "path": str(folder), "name": str(folder), "videos": 0, "bytes": 0,
        "ticked": 0, "tickedBytes": 0, "tick": "none", "connected": True, "reading": False,
    }  # fmt: skip
    again = client.post("/sources", json={"paths": [str(folder / "Holidays")]}).json()
    assert len(again["roots"]) == 1  # inside a source already

    read(conn, folder)
    assert client.post("/jobs", json={"when": "now"}).status_code == 409  # nothing ticked
    outside = client.post("/ticks", json={"path": str(tmp_path), "ticked": True})
    assert outside.status_code == 404
    ticked = client.post("/ticks/all").json()
    assert (ticked["videos"], ticked["ticked"], ticked["leftAlone"]) == (5, 4, 1)
    assert ticked["tickedBytes"] == 8 * MB

    beach = str(folder / "Holidays" / "Beach.mkv")
    after = client.post("/ticks", json={"path": beach, "ticked": False}).json()
    assert after["ticked"] == 3
    assert after["roots"][0]["tick"] == "some"
    tree = client.get("/tree", params={"path": str(folder)}).json()
    assert [(node["kind"], node["name"]) for node in tree["children"]] == [
        ("folder", "Holidays"),
        ("video", "Concert 2018.mkv"),
        ("video", "Part 2.mkv"),
        ("video", "Part 10.mkv"),
        ("video", "Phone 2.mp4"),
    ]
    holidays, concert, *_rest, phone = tree["children"]
    assert holidays["tick"] == "none"
    assert concert | {"path": ""} == {
        "kind": "video", "path": "", "name": "Concert 2018.mkv", "bytes": 2 * MB,
        "label": "H.264 · 1080p", "state": "worth", "reason": None, "ticked": True,
    }  # fmt: skip
    assert (phone["state"], phone["reason"], phone["ticked"]) == (
        "small",
        "Already small: it's HEVC.",
        False,
    )
    assert client.post("/ticks/worth").json()["ticked"] == 4

    choices = client.get("/choices").json()
    assert choices == {
        "to": "replace", "originals": "keep", "folder": None, "quality": "same", "format": "hevc",
        "languages": None,
    }  # fmt: skip
    changed = client.put("/choices", json={**choices, "quality": "smaller"}).json()
    assert changed["quality"] == "smaller"
    only = client.put("/choices", json={**changed, "languages": ["en", "fre", "eng", "und"]})
    assert only.json()["languages"] == ["eng", "fra"]  # as Tatami keeps them, each once
    assert client.put("/choices", json={**changed, "languages": []}).json()["languages"] is None

    plan = client.get("/plan").json()
    assert (plan["videos"], plan["bytes"], plan["after"], plan["measured"]) == (4, 8 * MB, None, 0)
    assert plan["guess"] is True
    assert plan["encoder"] == {
        "name": "hevc_nvenc", "label": "NVIDIA GeForce GTX 1660 SUPER", "place": "card",
    }  # fmt: skip
    assert plan["work"] > 0
    assert plan["finishNow"]
    assert plan["finishTonight"]
    assert plan["giveOrTake"] > 0
    assert [drive["drive"] for drive in plan["drives"]] == [library.drive_of(str(folder))]

    job = client.post("/jobs", json={"when": "tonight"}).json()
    assert (job["state"], job["when"], job["videos"], job["bytesBefore"]) == (
        "waiting",
        "tonight",
        4,
        8 * MB,
    )
    screen = client.get("/jobs").json()
    now = screen["now"]
    assert now["id"] == job["id"]
    assert screen["next"] == []
    assert screen["done"] == []
    assert (now["progress"], now["guess"], now["file"], now["lastNight"]) == (0.0, True, None, None)
    assert now["finish"] is not None
    assert now["workLeft"] == now["work"]
    assert now["nights"], "a job for tonight shows its nights"
    blocks = [block for night in now["nights"] for block in night["blocks"]]
    assert {block["kind"] for block in blocks} == {"planned"}
    assert sum(block["length"] for block in blocks) == pytest.approx(now["workLeft"])

    files = client.get(f"/jobs/{job['id']}").json()["files"]
    assert [file["state"] for file in files] == ["waiting"] * 4
    assert all(file["estimate"] and file["took"] is None for file in files)

    assert client.post(f"/jobs/{job['id']}/pause").json()["state"] == "paused"
    assert client.get("/jobs").json()["now"]["finish"] is None
    assert client.post(f"/jobs/{job['id']}/resume").json()["state"] == "waiting"
    assert client.post(f"/jobs/{job['id']}/cancel").json()["state"] == "cancelled"
    screen = client.get("/jobs").json()
    assert screen["now"] is None
    assert screen["done"][0]["jobs"][0]["id"] == job["id"]

    assert client.post("/jobs/clear", json={"keep": "day"}).json() == {"forgotten": 0}
    assert client.post("/jobs/clear", json={"keep": "none"}).json() == {"forgotten": 1}
    assert client.get(f"/jobs/{job['id']}").status_code == 404

    gone = client.delete("/sources", params={"path": str(folder)}).json()
    assert (gone["roots"], gone["videos"], gone["ticked"]) == ([], 0, 0)
