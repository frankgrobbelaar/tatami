"""The little of ONNX Runtime that Tatami uses, typed: the package ships no type information. As
Kura's and Mado's."""

from collections.abc import Mapping, Sequence
from enum import Enum
from typing import Any

import numpy.typing as npt

__version__: str

class ExecutionMode(Enum):
    ORT_SEQUENTIAL = 0
    ORT_PARALLEL = 1

class GraphOptimizationLevel(Enum):
    ORT_DISABLE_ALL = 0
    ORT_ENABLE_BASIC = 1
    ORT_ENABLE_EXTENDED = 2
    ORT_ENABLE_ALL = 99

class SessionOptions:
    enable_mem_pattern: bool
    execution_mode: ExecutionMode
    graph_optimization_level: GraphOptimizationLevel
    log_severity_level: int
    def __init__(self) -> None: ...

class NodeArg:
    name: str
    type: str
    shape: list[int | str | None]

type Provider = str | tuple[str, Mapping[str, object]]

class InferenceSession:
    def __init__(
        self,
        path_or_bytes: str | bytes,
        sess_options: SessionOptions | None = None,
        providers: Sequence[Provider] | None = None,
    ) -> None: ...
    def run(
        self,
        output_names: Sequence[str] | None,
        input_feed: Mapping[str, npt.NDArray[Any]],
    ) -> list[npt.NDArray[Any]]: ...
    def get_providers(self) -> list[str]: ...
    def get_inputs(self) -> list[NodeArg]: ...
    def get_outputs(self) -> list[NodeArg]: ...

def get_available_providers() -> list[str]: ...
def disable_telemetry_events() -> None: ...
