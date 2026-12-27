"""Standalone query refinement. Never answers; falls back to the original query."""
import asyncio
import json
import logging
import os
import re
from typing import Literal

from pydantic import BaseModel, Field

INSTRUCTIONS = """You are a domain-agnostic query refinement agent for a web research tool.
Given a draft query from any field, do NOT answer it, and do not push it towards technology or AI.
- Fix typos silently inside your suggestions; never comment on spelling.
- classification: CLEAR, UNDERSPECIFIED, AMBIGUOUS or MALFORMED.
- refined_query: standalone and specific, same intent. If CLEAR, keep it almost unchanged.
  Do not narrow a broad query here.
- clarifying_question: one short question only if ambiguity would change the research, else null.
- suggestions: exactly 4 standalone queries: narrower; comparison or tradeoff; broader or
  exploratory; evidence, recent data or source-specific.
- refinements: up to 4 optional short hints (timeframe, audience, domain, expertise level).
If AMBIGUOUS, keep refined_query as typed and ask the question instead of picking a meaning.
Never add subjects the user did not mention to refined_query.
Never invent names, dates, versions, locations or constraints.
Recent queries are context only; use them only if the draft clearly refers to them."""


class Refinement(BaseModel):
    classification: Literal["CLEAR", "UNDERSPECIFIED", "AMBIGUOUS", "MALFORMED", "QUICK"]
    refined_query: str = Field(min_length=1, max_length=300)
    clarifying_question: str | None = None
    suggestions: list[str] = []
    refinements: list[str] = []


def fallback(query: str) -> Refinement:
    """Instant template angles, used when the model is slow or fails."""
    q = query[:250] or "?"
    return Refinement(classification="QUICK", refined_query=q, suggestions=[
        f"{q}: key facts and specific examples", f"{q}: comparison and tradeoffs",
        f"{q}: background and wider context", f"{q}: recent data and primary sources"])


async def _ask(prompt: str) -> Refinement:
    from agents import Agent, ModelSettings, OpenAIChatCompletionsModel, Runner
    from openai.types.shared import Reasoning
    from model_config import groq_client
    from structured import parse_json

    name = os.getenv("REFINER_MODEL", "openai/gpt-oss-20b")
    # gpt-oss has no "none" effort level.
    effort = "low" if "gpt-oss" in name else "none"
    # REFINER_MODEL overrides the default. Prompted JSON keeps it to one request.
    agent = Agent(
        name="Refiner Agent",
        instructions=INSTRUCTIONS + "\nReply with only JSON matching this schema:\n"
        + json.dumps(Refinement.model_json_schema()),
        model=OpenAIChatCompletionsModel(
            model=name, openai_client=groq_client.with_options(max_retries=0)),
        model_settings=ModelSettings(max_tokens=600, reasoning=Reasoning(effort=effort)),
    )
    return parse_json((await Runner.run(agent, prompt)).final_output, Refinement)


async def refine(query: str, history: list[str] | None = None, ask=_ask) -> Refinement:
    prompt = f"Recent queries: {(history or [])[-3:]}\nDraft query: {query}"
    try:
        result = Refinement.model_validate(await asyncio.wait_for(ask(prompt), 2.5))
    except Exception as e:
        logging.getLogger(__name__).warning("Refiner failed: %r", e)
        return fallback(query)
    known = set(re.findall(r"\d+", prompt))
    ok = lambda s: set(re.findall(r"\d+", s)) <= known  # blocks invented dates and versions
    if not ok(result.refined_query):
        result.refined_query = query
    result.suggestions = [s.strip() for s in result.suggestions if s.strip() and ok(s)][:4]
    result.refinements = [s for s in result.refinements if ok(s)][:4]
    return result