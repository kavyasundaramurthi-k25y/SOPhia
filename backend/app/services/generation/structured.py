"""Validation of the JSON object the LLM is asked to return."""

from __future__ import annotations

import json
import re

from pydantic import BaseModel, Field, ValidationError

from app.services.generation.llm import LLMError
from app.services.generation.prompts import ABSTAIN_MESSAGE


class GroundedAnswer(BaseModel):
    answer: str = Field(max_length=8000)
    insufficient_evidence: bool = False


def parse_llm_output(text: str) -> str:
    """Return the answer text, or raise LLMError if the output is malformed.

    Endpoints without JSON mode may answer in prose. Prose is passed through:
    like every answer it still has to pass citation verification afterwards.
    Output that looks like JSON but does not match the schema is rejected.
    """
    t = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    fence = re.match(r"^```(?:json)?\s*(.*?)\s*```$", t, re.S)
    if fence:
        t = fence.group(1).strip()
    if not t.startswith("{"):
        if not t:
            raise LLMError("LLM returned an empty answer")
        return t
    try:
        out = GroundedAnswer.model_validate(json.loads(t, strict=False))
    except (ValueError, ValidationError) as exc:
        raise LLMError("LLM output is not a valid answer object") from exc
    if out.insufficient_evidence:
        return ABSTAIN_MESSAGE
    if not out.answer.strip():
        raise LLMError("LLM returned an empty answer")
    return out.answer.strip()
