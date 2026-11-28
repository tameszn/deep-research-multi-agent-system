import os

from agents import Agent
from pydantic import BaseModel, Field

from model_config import planner_model, settings

HOW_MANY_SEARCHES = max(2, int(os.getenv("HOW_MANY_SEARCHES", 4)))
# One slot is the user's own query, which is searched while the planner is still thinking.
PLANNED_SEARCHES = HOW_MANY_SEARCHES - 1


INSTRUCTIONS = f"""
You are a research assistant. Given a user query, come up with {PLANNED_SEARCHES} web searches
that help answer it. The exact query is already being searched, so each of yours must cover
a different angle (for example: recent developments, hard data, criticism, comparisons).
Write short search-engine style terms. Keep each reason to one short sentence.
"""


class WebSearchItem(BaseModel):
    reason: str = Field(description="Your reasoning for why this search is important to the query.")
    query: str = Field(description="The search term to use for the web search.")


class WebSearchPlan(BaseModel):
    searches: list[WebSearchItem] = Field(description="A list of web searches to perform to best answer the query.")


def fallback_plan(query: str) -> WebSearchPlan:
    """Used when the planner is slow or broken, so planning can never block a run."""
    angles = ["latest developments", "statistics and evidence", "challenges and criticism", "comparison"]
    return WebSearchPlan(
        searches=[WebSearchItem(reason=a, query=f"{query} {a}") for a in angles[:PLANNED_SEARCHES]]
    )


planner_agent = Agent(
    name="Planner Agent",
    instructions=INSTRUCTIONS,
    model=planner_model,
    model_settings=settings(1500),  # reasoning tokens count against this cap
    output_type=WebSearchPlan,
)