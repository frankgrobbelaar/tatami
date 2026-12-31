"""Shrink's and the Jobs screen's routes, as the screens call them: the sources, the tree and its
ticks, the choices, the plan, making a job, the job now with its nights, the actions, and
forgetting records; and what they say while videos are still being read, or wait in a job
already. The worker isn't running here (tests/test_jobs.py runs it)."""

import json
import sqlite3
from dataclasses import replace
from datetime import datetime, time, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tatami import hardware, library
from tatami.core import timeline
from tatami.core.facts import facts_to_json
from tatami.hardware import Facts as PcFacts
from tests.working import CHECKED, DAY, H264, HEVC, MB, NVIDIA

VIDEOS = ("Concert 2018.mkv", "Holidays/Beach.mkv", "Part 10.mkv", "Part 2.mkv")


def read(conn: sqlite3.Connection, folder: Path) -> None:
    """What the background reader does: the videos found and their facts kept."""
    library.index(conn, str(folder), lambda: DAY)
    with conn:
        for row in conn.execute("SELECT id, path FROM files").fetchall():
            facts = HEVC if row["path"].endswith("Phone 2.mp4") else H264
            conn.execute(
                "UPDATE files SET facts = ? WHERE id = ?",
                (json.dumps(facts_to_json(facts)), row["id"]),
            )


def four_videos(client: TestClient, conn: sqlite3.Connection, folder: Path) -> None:
    """Four made-up videos under a source, found but not read yet."""
    (folder / "Holidays").mkdir(parents=True)
    for name in VIDEOS:
        (folder / name).write_bytes(b"\0" * 2 * MB)
    hardware.keep(conn, PcFacts((NVIDIA,), "Intel Core i5-9600K", 6, 24 * 2**30), CHECKED)
    client.post("/sources", json={"paths": [str(folder)]})


def a_job(client: TestClient, conn: sqlite3.Connection, folder: Path, when: str) -> int:
    """A job made from four made-up videos, read and ticked."""
    four_videos(client, conn, folder)
    read(conn, folder)
    client.post("/ticks/all")
    return int(client.post("/jobs", json={"when": when}).json()["id"])


def a_job_of(client: TestClient, folder: Path, when: str, *names: str) -> int:
    """A job of just these videos, ticked on their own: a video waits in one job at a time."""
    client.post("/ticks/none")
    for name in names:
        client.post("/ticks", json={"path": str(folder / name), "ticked": True})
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
    folder = tmp_path / "Videos"
    four_videos(client, conn, folder)
    read(conn, folder)
    first = a_job_of(client, folder, "now", "Concert 2018.mkv", "Holidays/Beach.mkv")
    second = a_job_of(client, folder, "tonight", "Part 2.mkv")
    third = a_job_of(client, folder, "tonight", "Part 10.mkv")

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


def test_the_job_now_starts_now_when_asked_while_it_waits_for_its_night(
    client: TestClient, conn: sqlite3.Connection, tmp_path: Path
):
    job_id = a_job(client, conn, tmp_path / "Videos", "tonight")
    assert client.get("/jobs").json()["now"]["when"] == "tonight"

    started = client.post(f"/jobs/{job_id}/run-now").json()

    assert (started["id"], started["when"]) == (job_id, "now")
    screen = client.get("/jobs").json()
    assert (screen["now"]["id"], screen["swappedFrom"]) == (job_id, None)


def test_a_job_for_tonight_run_now_doesnt_count_its_days_as_stopped(
    client: TestClient, conn: sqlite3.Connection, tmp_path: Path
):
    """It began two nights ago and worked both nights through; told to run now this minute,
    the days between weren't time it stood still."""
    job_id = a_job(client, conn, tmp_path / "Videos", "tonight")
    moment = datetime.now().astimezone()
    hours = timeline.Hours(time(23, 0), time(7, 0))
    night = timeline.night_begin(moment, hours)  # the night that ended last
    if timeline.at_night(moment, hours):
        night -= timedelta(days=1)
    runs = [
        [each.isoformat(), (each + timedelta(hours=8)).isoformat()]
        for each in (night - timedelta(days=1), night)
    ]
    with conn:
        conn.execute(
            "UPDATE jobs SET state = 'running', started_at = ? WHERE id = ?",
            (runs[0][0], job_id),
        )
        conn.execute(
            "UPDATE job_files SET runs = ? WHERE id = "
            "(SELECT MIN(id) FROM job_files WHERE job_id = ?)",
            (json.dumps(runs), job_id),
        )
    assert client.get("/jobs").json()["now"]["why"] is None

    client.post(f"/jobs/{job_id}/run-now")

    assert client.get("/jobs").json()["now"]["why"] is None  # not "Stopped for 18 h"


def test_a_job_ending_after_its_video_has_only_that_video_left(
    client: TestClient, conn: sqlite3.Connection, tmp_path: Path
):
    job_id = a_job(client, conn, tmp_path / "Videos", "now")
    whole = client.get("/jobs").json()["now"]
    assert (whole["endsAfter"], whole["endedEarly"]) == (None, False)
    first = conn.execute(
        "SELECT id, path FROM job_files WHERE job_id = ? ORDER BY position LIMIT 1", (job_id,)
    ).fetchone()
    asked = client.post(f"/jobs/{job_id}/end-after", json={"file": first["id"]})
    assert asked.status_code == 200

    ending = client.get("/jobs").json()["now"]
    assert ending["endsAfter"] == Path(first["path"]).name
    assert ending["workLeft"] == pytest.approx(whole["workLeft"] / 4)  # one of four alike
    assert ending["finish"] < whole["finish"]
    assert ending["videos"] == 4  # the job is still all of them

    kept = client.post(f"/jobs/{job_id}/keep-going").json()
    assert kept["workLeft"] == pytest.approx(whole["workLeft"])
    assert client.get("/jobs").json()["now"]["endsAfter"] is None


def test_a_job_ending_after_its_video_doesnt_wait_for_the_others_to_be_read(
    client: TestClient, conn: sqlite3.Connection, tmp_path: Path
):
    """Its finish is that video's: the ones not read yet won't be started, so their times
    aren't needed for it."""
    folder = tmp_path / "Videos"
    four_videos(client, conn, folder)
    library.index(conn, str(folder), lambda: DAY)
    with conn:  # two of the four read so far
        conn.execute(
            "UPDATE files SET facts = ? WHERE path LIKE '%Part%'",
            (json.dumps(facts_to_json(H264)),),
        )
    client.post("/ticks/all")
    job_id = client.post("/jobs", json={"when": "now"}).json()["id"]
    assert client.get("/jobs").json()["now"]["finish"] is None  # two still being read
    read_one = conn.execute(
        "SELECT id FROM job_files WHERE job_id = ? AND path LIKE '%Part 2%'", (job_id,)
    ).fetchone()["id"]

    client.post(f"/jobs/{job_id}/end-after", json={"file": read_one})

    now = client.get("/jobs").json()["now"]
    assert (now["reading"], now["endsAfter"]) == (0, "Part 2.mkv")
    assert now["finish"] is not None


def test_a_job_ends_only_after_a_video_of_its_own(
    client: TestClient, conn: sqlite3.Connection, tmp_path: Path
):
    job_id = a_job(client, conn, tmp_path / "Videos", "now")

    refused = client.post(f"/jobs/{job_id}/end-after", json={"file": 999})

    assert refused.status_code == 409
    assert refused.json()["detail"] == "That video isn't in this job."
    assert client.get("/jobs").json()["now"]["endsAfter"] is None
    assert client.post("/jobs/99/end-after", json={"file": 1}).status_code == 404
    assert client.post("/jobs/99/keep-going").status_code == 404


def test_a_job_that_ended_after_its_video_says_it_ended_early(
    client: TestClient, conn: sqlite3.Connection, tmp_path: Path
):
    job_id = a_job(client, conn, tmp_path / "Videos", "now")
    first = conn.execute("SELECT MIN(id) FROM job_files WHERE job_id = ?", (job_id,)).fetchone()[0]
    with conn:
        conn.execute("UPDATE job_files SET state = 'done', bytes_after = 1 WHERE id = ?", (first,))
        conn.execute(
            "UPDATE jobs SET state = 'cancelled', ends_after = ?, ended_at = ? WHERE id = ?",
            (first, datetime.now().astimezone().isoformat(), job_id),
        )

    over = client.get("/jobs").json()["done"][0]["jobs"][0]

    assert (over["state"], over["endedEarly"], over["done"]) == ("cancelled", True, 1)
    assert over["endsAfter"] is None  # it has ended: said only of a job still to


def test_a_job_put_behind_another_still_says_which_video_it_ends_after(
    client: TestClient, conn: sqlite3.Connection, tmp_path: Path
):
    """Run now on another job puts it in Next with its ask as it was: the row says so, as its
    work left is that one video's."""
    folder = tmp_path / "Videos"
    four_videos(client, conn, folder)
    read(conn, folder)
    ending = a_job_of(client, folder, "tonight", "Part 2.mkv", "Part 10.mkv")
    other = a_job_of(client, folder, "tonight", "Concert 2018.mkv")
    first = conn.execute(
        "SELECT id FROM job_files WHERE job_id = ? AND path LIKE '%Part 2.mkv'", (ending,)
    ).fetchone()["id"]
    client.post(f"/jobs/{ending}/end-after", json={"file": first})

    client.post(f"/jobs/{other}/run-now")

    line = client.get("/jobs").json()
    assert line["now"]["id"] == other
    assert line["now"]["endsAfter"] is None
    assert [(job["id"], job["endsAfter"]) for job in line["next"]] == [(ending, "Part 2.mkv")]


def test_a_folder_added_that_is_missing_from_its_drive_says_so(client: TestClient, tmp_path: Path):
    folder = tmp_path / "Videos"
    folder.mkdir()
    (folder / "Concert 2018.mkv").write_bytes(b"\0" * MB)
    client.post("/sources", json={"paths": [str(folder)]})
    folder.rename(tmp_path / "Elsewhere")

    root = client.get("/sources").json()["roots"][0]

    assert (root["connected"], root["found"]) == (True, False)  # its drive is there; it isn't


def test_only_whats_small_is_counted_as_already_small(
    client: TestClient, conn: sqlite3.Connection, videos: Path
):
    """One shrunk by Tatami is; one a copy couldn't keep whole isn't, though it's left alone."""
    cover = ("cover", "It has a cover picture inside.")
    for name, facts in (
        ("Concert 2018.mkv", replace(H264, left={"hevc": cover, "av1": cover})),
        ("Garden.mp4", replace(H264, tatami=True)),
    ):
        with conn:
            conn.execute(
                "UPDATE files SET facts = ? WHERE path = ?",
                (json.dumps(facts_to_json(facts)), str(videos / name)),
            )

    found = client.get("/sources").json()

    assert (found["videos"], found["leftAlone"], found["alreadySmall"]) == (3, 2, 1)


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
        "ticked": 0, "tickedBytes": 0, "tick": "none", "connected": True, "found": True,
        "reading": False,
    }  # fmt: skip
    again = client.post("/sources", json={"paths": [str(folder / "Holidays")]}).json()
    assert len(again["roots"]) == 1  # inside a source already

    read(conn, folder)
    assert client.post("/jobs", json={"when": "now"}).status_code == 409  # nothing ticked
    outside = client.post("/ticks", json={"path": str(tmp_path), "ticked": True})
    assert outside.status_code == 404
    ticked = client.post("/ticks/all").json()
    assert (ticked["videos"], ticked["ticked"]) == (5, 4)
    assert (ticked["leftAlone"], ticked["alreadySmall"]) == (1, 1)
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
    assert (plan["reading"], plan["inJobs"]) == (0, 0)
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
    assert now["reading"] == 0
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


def test_a_job_and_the_plan_say_so_while_their_videos_are_still_being_read(
    client: TestClient, conn: sqlite3.Connection, tmp_path: Path
):
    """A job made while the reader is still going has no time for the videos not read yet: it
    says how many it's reading, and no finish, rather than a finish that's hours short."""
    folder = tmp_path / "Videos"
    four_videos(client, conn, folder)
    library.index(conn, str(folder), lambda: DAY)
    with conn:  # two of the four read so far
        conn.execute(
            "UPDATE files SET facts = ? WHERE path LIKE '%Part%'",
            (json.dumps(facts_to_json(H264)),),
        )
    client.post("/ticks/all")

    plan = client.get("/plan").json()
    assert (plan["videos"], plan["reading"]) == (4, 2)
    assert (plan["work"], plan["finishNow"], plan["finishTonight"], plan["giveOrTake"]) == (
        None,
        None,
        None,
        None,
    )

    job = client.post("/jobs", json={"when": "tonight"}).json()
    assert (job["videos"], job["reading"], job["finish"], job["giveOrTake"]) == (4, 2, None, None)
    now = client.get("/jobs").json()["now"]
    assert (now["reading"], now["finish"]) == (2, None)

    read(conn, folder)  # the reader gets through them, and tells the jobs
    client.app.state.jobs.keep_up(conn)  # type: ignore[attr-defined]
    now = client.get("/jobs").json()["now"]
    assert (now["reading"], now["videos"]) == (0, 4)
    assert now["finish"] is not None
    files = client.get(f"/jobs/{job['id']}").json()["files"]
    assert all(file["estimate"] for file in files)


def test_a_job_behind_one_still_reading_has_no_finish_either(
    client: TestClient, conn: sqlite3.Connection, tmp_path: Path
):
    folder = tmp_path / "Videos"
    four_videos(client, conn, folder)
    library.index(conn, str(folder), lambda: DAY)
    with conn:
        conn.execute(
            "UPDATE files SET facts = ? WHERE path LIKE '%Part%'",
            (json.dumps(facts_to_json(H264)),),
        )
    a_job_of(client, folder, "tonight", "Concert 2018.mkv")  # not read yet
    behind = a_job_of(client, folder, "tonight", "Part 2.mkv")

    (waiting,) = client.get("/jobs").json()["next"]
    assert (waiting["id"], waiting["reading"], waiting["finish"]) == (behind, 0, None)


def test_videos_waiting_in_a_job_arent_started_twice(
    client: TestClient, conn: sqlite3.Connection, tmp_path: Path
):
    folder = tmp_path / "Videos"
    four_videos(client, conn, folder)
    read(conn, folder)
    first = a_job_of(client, folder, "tonight", "Concert 2018.mkv", "Part 2.mkv")

    client.post("/ticks/all")
    plan = client.get("/plan").json()
    assert (plan["videos"], plan["inJobs"], plan["bytes"]) == (2, 2, 4 * MB)  # what's left to start
    second = client.post("/jobs", json={"when": "tonight"}).json()
    assert second["videos"] == 2
    names = [file["name"] for file in client.get(f"/jobs/{second['id']}").json()["files"]]
    assert names == ["Beach.mkv", "Part 10.mkv"]

    plan = client.get("/plan").json()
    assert (plan["videos"], plan["inJobs"]) == (0, 4)
    again = client.post("/jobs", json={"when": "now"})
    assert again.status_code == 409
    assert again.json()["detail"] == "Every ticked video is waiting in a job already."

    client.post(f"/jobs/{first}/cancel")  # its videos are free again
    assert client.get("/plan").json()["videos"] == 2


def test_the_job_now_says_videos_were_added_when_that_moved_its_finish(
    client: TestClient, conn: sqlite3.Connection, tmp_path: Path
):
    folder = tmp_path / "Videos"
    job_id = a_job(client, conn, folder, "now")
    began = datetime.now().astimezone() - timedelta(minutes=1)
    with conn:
        conn.execute(
            "UPDATE jobs SET state = 'running', started_at = ?, created_at = ? WHERE id = ?",
            (began.isoformat(), began.isoformat(), job_id),
        )
    for name in ("Walk.mkv", "Hike.mkv"):  # two long ones land in its folder
        (folder / name).write_bytes(b"\0" * 2 * MB)
    library.index(conn, str(folder), lambda: datetime.now().astimezone())
    long = json.dumps(facts_to_json(replace(H264, duration=3 * 3600.0)))
    with conn:
        conn.execute("UPDATE files SET facts = ? WHERE facts IS NULL", (long,))
    client.app.state.jobs.keep_up(conn)  # type: ignore[attr-defined]

    now = client.get("/jobs").json()["now"]
    assert now["videos"] == 6
    assert now["why"] == "2 videos were added, so there's more to do"


def test_jobs_asks_for_a_look_at_the_folders_while_jobs_are_in_line(
    client: TestClient, conn: sqlite3.Connection, tmp_path: Path
):
    asked: list[bool] = []
    client.app.state.reader.stale = lambda: asked.append(True)  # type: ignore[attr-defined]

    assert client.post("/jobs/look").status_code == 204
    assert asked == []  # nothing in line: no drive is woken for it

    a_job(client, conn, tmp_path / "Videos", "tonight")
    assert client.post("/jobs/look").status_code == 204
    assert asked == [True]


def test_start_tonights_finish_counts_the_jobs_already_in_line(
    client: TestClient, conn: sqlite3.Connection, tmp_path: Path
):
    """A job for tonight goes behind the jobs in line, so it's done after them: not as if it
    had the nights to itself."""
    folder = tmp_path / "Videos"
    four_videos(client, conn, folder)
    library.index(conn, str(folder), lambda: DAY)
    long = json.dumps(facts_to_json(replace(H264, duration=6 * 3600.0)))
    with conn:
        conn.execute("UPDATE files SET facts = ?", (long,))
    client.post("/ticks", json={"path": str(folder / "Part 2.mkv"), "ticked": True})
    alone = client.get("/plan").json()

    first = a_job_of(client, folder, "tonight", "Concert 2018.mkv", "Holidays/Beach.mkv")
    client.post("/ticks/none")
    client.post("/ticks", json={"path": str(folder / "Part 2.mkv"), "ticked": True})
    behind = client.get("/plan").json()

    line_ends = client.get("/jobs").json()["now"]["finish"]
    assert behind["work"] == alone["work"]
    assert datetime.fromisoformat(behind["finishTonight"]) > datetime.fromisoformat(line_ends)
    assert datetime.fromisoformat(behind["finishTonight"]) > datetime.fromisoformat(
        alone["finishTonight"]
    )
    # Start now goes ahead of them all: it's done as if alone.
    assert abs(
        datetime.fromisoformat(behind["finishNow"]) - datetime.fromisoformat(alone["finishNow"])
    ) < timedelta(seconds=30)

    client.post(f"/jobs/{first}/pause")  # when the line ends can't be said: nor can this
    assert client.get("/plan").json()["finishTonight"] is None
