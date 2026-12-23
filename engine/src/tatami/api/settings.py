"""Tatami's preferences, chosen during setup and changed later in Settings. Each is kept as a row
of the settings table under its snake_case name, its value as JSON; tatami/preferences.py reads
them for the engine."""

import json
from typing import Annotated, Literal

from fastapi import APIRouter
from pydantic import Field, StringConstraints, ValidationError

from tatami.api.common import ApiModel, Database
from tatami.core.choices import LEAST_SAVING, Format, Originals, Quality, Worker

router = APIRouter()

# A time of day as a 24-hour clock shows it: "23:00".
type Clock = Annotated[str, StringConstraints(pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")]


class Settings(ApiModel):
    set_up: bool = False  # the first-run steps are done
    # Settings > Shrinking
    worker: Worker = "card"  # "processor": all the work on the processor (AV1, by SVT-AV1)
    night_start: Clock = "23:00"  # the night's hours, when "Start tonight" works
    night_end: Clock = "07:00"
    keep_awake: bool = True  # the PC kept awake while a night's work runs
    low_priority: bool = True  # ffmpeg at below-normal priority
    least_saving: Annotated[int, Field(ge=1, le=50)] = LEAST_SAVING  # a whole percent
    originals: Originals = "keep"  # kept 7 days, or deleted once the copy is checked
    quality: Quality = "same"  # the default quality: "Looks the same"
    format: Format = "hevc"  # the default format
    # Whisper names sound tracks that don't say their language, for "Only these languages"
    name_languages: bool = False
    # Settings > General
    notifications: bool = True
    # Settings > Your data: the jobs' records forgotten after so many days; None keeps them
    history_days: Literal[7, 30, 90] | None = None


@router.get("/settings")
def settings(conn: Database) -> Settings:
    stored = {
        row["key"]: json.loads(row["value"]) for row in conn.execute("SELECT * FROM settings")
    }
    chosen = Settings()
    for key in Settings.model_fields:
        if key in stored:
            try:
                values = {**chosen.model_dump(by_alias=False), key: stored[key]}
                chosen = Settings.model_validate(values)
            except ValidationError:
                pass  # a value this Tatami doesn't know: keep the default
    return chosen


@router.put("/settings")
def save_settings(body: Settings, conn: Database) -> Settings:
    """Keeps the owner's choices."""
    with conn:
        conn.executemany(
            "INSERT INTO settings (key, value) VALUES (?, ?)"
            " ON CONFLICT (key) DO UPDATE SET value = excluded.value",
            [(key, json.dumps(value)) for key, value in body.model_dump(by_alias=False).items()],
        )
    return settings(conn)
