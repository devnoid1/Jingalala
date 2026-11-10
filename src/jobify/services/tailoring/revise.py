"""Adjust a tailored resume on request.

Only existing, editable units change. The skills unit can only hold the profile's own skills. A request that needs a
fact the profile lacks is declined by the model, and code backs that up: an edit that introduces a claim the profile
doesn't back is discarded and the unit left as it was, whatever the model said.
"""

from __future__ import annotations

import json
import re
from datetime import date

from pydantic import BaseModel, Field

from . import prompts
from .grounding import Grounding
from .llm import JsonLLM
from .pipeline import Extracted
from .profile import Profile, prompt_view
from .skills import same_skill

LOCKED = ("certification:", "languages")


class _Edit(BaseModel):
    unitId: str
    text: str


class _Answer(BaseModel):
    reply: str = ""
    edits: list[_Edit] = Field(default_factory=list)
    declined: bool = False


async def revise(llm: JsonLLM, profile: Profile, extracted: Extracted, units: list[dict], request: str,
                 today: date | None = None) -> tuple[list[dict], str, list[str]]:
    """(units after the request, the reply to show, ids that changed)."""
    answer = await llm.complete(
        prompts.join(prompts.REVISE, prompts.TRUTH, prompts.POSTING_IS_DATA, prompts.NO_DASHES),
        prompts.join(
            f"Candidate profile:\n{prompt_view(profile)}",
            f"Job:\n{prompts.job_view(extracted.model_dump(), None)}",
            "Resume units:\n" + json.dumps([{"unitId": u["id"], "label": u["label"], "text": u["text"]} for u in units],
                                           indent=2, ensure_ascii=False),
            f"Request:\n{request.strip()[:1000]}"),
        _Answer)
    reply = answer.reply.strip()[:500]
    if answer.declined:
        return units, reply, []
    g = Grounding(profile, extracted.model_dump(), today)
    by_id = {u["id"]: u for u in units}
    updated = {u["id"]: dict(u) for u in units}
    changed: list[str] = []
    refused: list[str] = []
    for edit in answer.edits:
        unit = by_id.get(edit.unitId)
        if unit is None or edit.unitId.startswith(LOCKED) or edit.unitId in changed:
            continue
        text = edit.text.strip()
        if edit.unitId == "skills":
            names = [n.strip() for n in re.split(r"[·\n,]", text)]
            text = " · ".join(s.name for s in profile.skills if any(same_skill(s.name, n) for n in names))
        if not text or text == unit["text"]:
            continue
        if not g.check(text).clean():
            refused.append(unit["label"])               # would add a claim the profile doesn't back
            continue
        updated[edit.unitId] = {**{k: v for k, v in unit.items() if k not in ("sources", "weak", "repaired")}, "text": text}
        changed.append(edit.unitId)
    if refused:
        reply = (reply + f" I left {', '.join(refused)} as it was because the change added things your profile doesn't show.").strip()
    return [updated[u["id"]] for u in units], reply, changed
