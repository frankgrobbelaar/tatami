"""This PC, as Setup's last step and Settings > This PC show it: its graphics card and processor,
each encoder Tatami knows with whether it works here (and keeps HDR10's details) and how fast it
makes 1080p, which encoder each format uses, and testing it again."""

import sqlite3
from typing import Literal

from fastapi import APIRouter
from pydantic import Field

from tatami import hardware, preferences, speeds
from tatami.api.common import ApiModel, Database, ThisPc
from tatami.core.encode import ENCODERS
from tatami.core.hardware import Card, best_card, chosen, hour_of_1080p, trying_order
from tatami.core.speeds import TEST_RATE
from tatami.pc_check import PcCheck

router = APIRouter()


class CardOut(ApiModel):
    name: str
    maker: Literal["nvidia", "amd", "intel", "other"]
    memory: int | None  # bytes of its own
    integrated: bool  # the processor's graphics
    driver: str | None


class EncoderOut(ApiModel):
    name: str  # ffmpeg's: "hevc_nvenc"
    label: str  # as people know it: "NVIDIA's encoder (NVENC)"
    format: Literal["hevc", "av1"]
    place: Literal["card", "processor"]
    works: bool | None  # None before this PC is checked
    problem: str | None  # what it said when it didn't start
    hdr10: bool | None  # it keeps HDR10's details; None when that couldn't be tried
    fps: float | None  # frames a second making 1080p; None till it's timed
    realtime: float | None  # times real time for 1080p at 24 frames a second
    # The seconds an hour of 1080p at 24 frames a second takes to shrink here (measuring,
    # shrinking and checking): this PC's own speed for 1080p once a video has measured it, else
    # the PC check's guess. None till it's timed, and for an encoder that doesn't work here.
    hour_of_1080p: float | None = Field(serialization_alias="hourOf1080p")
    measured_on: int  # the videos that measured it: 0 while the time is the PC check's guess


class Chosen(ApiModel):
    """The encoder each format uses here, with the owner's choice of graphics card or processor:
    None where none works, and HEVC's None when the processor does the work (it makes AV1)."""

    hevc: str | None
    av1: str | None


class CheckingOut(ApiModel):
    step: Literal["encoders", "timing"]
    done: int
    total: int


class Pc(ApiModel):
    card: CardOut | None
    processor: str | None
    cores: int | None
    memory: int | None  # bytes installed
    checked_at: str | None  # None before it's checked
    timed_at: str | None  # None till it's timed
    testing: bool
    timing: bool
    checking: CheckingOut | None  # how far a check under way is
    encoders: list[EncoderOut]
    chosen: Chosen
    decode_fps: float | None  # a 1080p HEVC decode, as the checks decode
    vmaf_fps: float | None  # VMAF scoring 1080p, as the search scores


@router.get("/pc")
def this_pc(pc: ThisPc, conn: Database) -> Pc:
    return _pc(pc, conn)


@router.post("/pc/test")
def test_this_pc(pc: ThisPc, conn: Database) -> Pc:
    """Checks and times this PC again, in the background."""
    pc.test()
    return _pc(pc, conn)


def _pc(pc: PcCheck, conn: sqlite3.Connection) -> Pc:
    facts = pc.facts()
    _, checked = hardware.stored(conn)
    card = best_card(facts.cards)
    under_way = pc.checking()
    uses = chosen(checked, card, preferences.worker(conn))
    measured = speeds.kept(conn)
    encoders: list[EncoderOut] = []
    for name in trying_order(card):
        encoder = ENCODERS[name]
        tried = checked.get(name) if checked is not None else None
        fps = tried.fps if tried is not None else None
        hour = hour_of_1080p(checked, name, measured)
        works = tried is not None and tried.works
        encoders.append(
            EncoderOut(
                name=name,
                label=encoder.label,
                format=encoder.format,
                place="card" if encoder.on_card else "processor",
                works=tried.works if tried is not None else None,
                problem=tried.problem if tried is not None else None,
                hdr10=tried.hdr10 if tried is not None else None,
                fps=fps,
                realtime=fps / TEST_RATE if fps else None,
                hour_of_1080p=hour.seconds if works else None,
                measured_on=hour.measured_on,
            )
        )
    return Pc(
        card=_card(card),
        processor=facts.processor,
        cores=facts.cores,
        memory=facts.memory,
        checked_at=checked.at if checked else None,
        timed_at=checked.timed_at if checked else None,
        testing=under_way is not None,
        timing=under_way.timing if under_way else False,
        checking=CheckingOut(step=under_way.step, done=under_way.done, total=under_way.total)
        if under_way
        else None,
        encoders=encoders,
        chosen=Chosen(hevc=uses["hevc"], av1=uses["av1"]),
        decode_fps=checked.decode_fps if checked else None,
        vmaf_fps=checked.vmaf_fps if checked else None,
    )


def _card(card: Card | None) -> CardOut | None:
    if card is None:
        return None
    return CardOut(
        name=card.name,
        maker=card.maker,
        memory=card.memory,
        integrated=card.integrated,
        driver=card.driver,
    )
