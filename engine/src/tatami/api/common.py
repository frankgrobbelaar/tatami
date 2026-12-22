"""What every API module shares: the payload base class and the dependencies."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing
from typing import Annotated

from fastapi import Depends, Request
from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

from tatami import db
from tatami.config import DataPaths
from tatami.jobs import Jobs
from tatami.library import Reader
from tatami.pc_check import PcCheck
from tatami.planning import Sampler
from tatami.tools import Tools


class ApiModel(BaseModel):
    """Base for everything the API sends and receives: snake_case here, camelCase in JSON."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        validate_by_name=True,
        serialize_by_alias=True,
    )


def _paths(request: Request) -> DataPaths:
    paths: DataPaths = request.app.state.paths
    return paths


def _database(paths: Annotated[DataPaths, Depends(_paths)]) -> Iterator[sqlite3.Connection]:
    with closing(db.connect(paths.database)) as conn:
        yield conn


def _toolbox(request: Request) -> Tools:
    toolbox: Tools = request.app.state.tools
    return toolbox


def _this_pc(request: Request) -> PcCheck:
    pc: PcCheck = request.app.state.pc
    return pc


def _reader(request: Request) -> Reader:
    reader: Reader = request.app.state.reader
    return reader


def _sampler(request: Request) -> Sampler:
    sampler: Sampler = request.app.state.sampler
    return sampler


def _jobs(request: Request) -> Jobs:
    worker: Jobs = request.app.state.jobs
    return worker


# Use these as parameter types in routes, e.g. `def route(conn: Database) -> ...`.
Paths = Annotated[DataPaths, Depends(_paths)]
Database = Annotated[sqlite3.Connection, Depends(_database)]
Toolbox = Annotated[Tools, Depends(_toolbox)]
ThisPc = Annotated[PcCheck, Depends(_this_pc)]
Reading = Annotated[Reader, Depends(_reader)]
Sampling = Annotated[Sampler, Depends(_sampler)]
Working = Annotated[Jobs, Depends(_jobs)]
