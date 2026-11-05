"""Public execution records. Consumers need Pydantic, independently of ALFWorld."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, NonNegativeInt, PositiveFloat, PositiveInt, StringConstraints


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True, allow_inf_nan=False)


NonEmptyText = Annotated[str, StringConstraints(min_length=1)]
DatasetSplit = Literal["train", "validation", "test"]


class TaskSpec(Record):
    task_id: NonEmptyText
    task_text: NonEmptyText
    environment: NonEmptyText
    dataset_split: DatasetSplit
    seed: int | None = None
    game_id: NonEmptyText | None = None
    task_type: NonEmptyText | None = None


class GenerationParameters(Record):
    temperature: Annotated[float, Field(ge=0, le=2)] | None = None
    thinking: Literal["enabled", "disabled"] | None = None
    max_tokens: PositiveInt | None = None
    timeout_seconds: PositiveFloat | None = None


class ModelDescription(Record):
    provider: NonEmptyText
    model_id: NonEmptyText
    parameters: GenerationParameters


class TokenUsage(Record):
    input_tokens: NonNegativeInt | None = None
    output_tokens: NonNegativeInt | None = None
