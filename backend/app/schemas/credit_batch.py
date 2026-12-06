from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ExplicitCases(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["cases"]
    case_ids: list[Annotated[int, Field(gt=0)]] = Field(min_length=1, max_length=5000)


class FilteredCases(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["filter"]
    q: str = Field(default="", max_length=255)
    predicted: bool | None = None


class ImportedCases(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["import"]
    import_id: str = Field(pattern=r"^[a-f0-9]{32}$")


CaseSelection = Annotated[ExplicitCases | FilteredCases | ImportedCases, Field(discriminator="mode")]


class BatchConfirmation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_key: UUID
    expected_total: int = Field(gt=0)


class BatchCreate(BatchConfirmation):
    selection: CaseSelection
