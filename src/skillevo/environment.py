"""Environment-facing facts available to any decision policy."""

from typing import Protocol, Self

from pydantic import model_validator

from skillevo.contracts import NonEmptyText, Record, TaskSpec


class Observation(Record):
    text: NonEmptyText
    admissible_actions: tuple[NonEmptyText, ...]
    done: bool
    won: bool
    truncated: bool = False
    score: float | None = None

    @model_validator(mode="after")
    def check_terminal_flags(self) -> Self:
        if self.won and not self.done:
            raise ValueError("A won task must be terminal")
        if self.truncated and (not self.done or self.won):
            raise ValueError("A truncated task must be terminal and unsolved")
        return self


class TaskEnvironment(Protocol):
    def reset(self, task: TaskSpec) -> Observation: ...
    def step(self, action: str) -> Observation: ...
    def close(self) -> None: ...
