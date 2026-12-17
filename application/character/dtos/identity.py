"""Versioned, book-scoped cast identity operations."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from application.audit.evidence_models import CharacterRule


class IdentityWrite(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    request_id: str = Field(min_length=1, max_length=80, pattern=r'^[\w-]+$')
    revision: str = Field(pattern=r'^[0-9a-f]{64}$')


class RenameCharacter(IdentityWrite):
    name: str = Field(min_length=1, max_length=40)
    aliases: list[str] = Field(default_factory=list, max_length=12)

    @field_validator('name')
    @classmethod
    def validate_name(cls, value):
        return CharacterRule.clean_name(value)

    @field_validator('aliases')
    @classmethod
    def validate_aliases(cls, value):
        return CharacterRule.clean_aliases(value)


class MergeCharacters(IdentityWrite):
    source_id: str = Field(min_length=1, max_length=180)
    target_id: str = Field(min_length=1, max_length=180)
    choices: dict[str, Literal['source','target']] = Field(default_factory=dict, max_length=512)
