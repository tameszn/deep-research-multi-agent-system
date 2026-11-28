import asyncio
import logging
import math
import os
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import date

from agents import Agent, Runner, gen_trace_id, trace

from email_agent import email_agent
from model_config import TRACING_ENABLED
from planner_agent import PLANNED_SEARCHES, WebSearchPlan, fallback_plan, planner_agent
from search_agent import Source, pack_sources, source_list, web_search
from structured import run_structured
from writer_agent import (ReportData, build_report, clean_citations,
                          fallback_writer_agent, quick_agent, writer_agent)

logger = logging.getLogger(__name__)

SEARCH_CONCURRENCY = int(os.getenv("SEARCH_CONCURRENCY", 4))
PLAN_TIMEOUT = float(os.getenv("PLAN_TIMEOUT", 10))
RESEARCH_TIMEOUT = float(os.getenv("RESEARCH_TIMEOUT", 28))  # planning + searching
QUORUM = float(os.getenv("SEARCH_QUORUM", 0.6))              # share of searches that is "enough"
STRAGGLER_GRACE = float(os.getenv("STRAGGLER_GRACE", 3))     # extra wait once quorum is met
MIN_SOURCES = 4

QUICK_TIMEOUT = 8
FIRST_TOKEN_TIMEOUT = float(os.getenv("FIRST_TOKEN_TIMEOUT", 40))  # may include a rate-limit wait
STALL_TIMEOUT = 20
WRITE_TIMEOUT = 120
EMAIL_TIMEOUT = 30

TICK = 1.0            # status heartbeat while waiting
STREAM_REFRESH = 0.3  # minimum gap between article re-renders

# (agent, characters of research it receives)
WRITERS = ((writer_agent, 8000), (fallback_writer_agent, 6000))


@dataclass
class Update:
    status: str
    report: str = ""
    kind: str = "busy"  # busy | done | error
    trace_url: str = ""
    data: ReportData | None = None  # set once the article is complete

    def markdown(self) -> str:
        return f"**{self.status}**\n\n{self.report}"


class ResearchManager:

    async def run(self, query: str) -> AsyncIterator[Update]:
        """Run the research process, yielding status updates and the article as it grows."""
        trace_id = gen_trace_id()
        trace_url = (
            f"https://platform.openai.com/traces/trace?trace_id={trace_id}" if TRACING_ENABLED else ""
        )
        with trace("Research trace", trace_id=trace_id):
            async for update in self._pipeline(query.strip()):
                update.trace_url = trace_url
                yield update

    async def _pipeline(self, query: str) -> AsyncIterator[Update]:
        started = time.monotonic()
        stage = "searching"
        # Runs alongside the research, so the reader has something within moments.
        quick = asyncio.create_task(self.quick_answer(query))
        try:
            batches: list[list[Source]] = []
            async for update in self.research(query, batches, quick):
                update.report = _intro(quick) + update.report
                yield update

            stage = "writing"
            report = None
            async for item in self.write_report(query, batches):
                if isinstance(item, ReportData):
                    report = item
                else:
                    item.report = item.report or _intro(quick)  # keep it until text arrives
                    yield item
            if report is None:
                sources, _ = pack_sources(batches, WRITERS[0][1])
                yield Update(
                    "The writer is unavailable (see terminal log). Here are the sources found; "
                    "try again in a minute.",
                    f"{_intro(quick)}## Sources\n\n{source_list(sources)}",
                    "error",
                )
                return
        except Exception as e:
            logger.exception("Research failed while %s", stage)
            yield Update(f"Research failed while {stage}: {type(e).__name__}: {e}",
                         _intro(quick), "error")
            return
        finally:
            quick.cancel()

        elapsed = time.monotonic() - started
        # Nothing is emailed here: the UI asks the user first, then calls send_email().
        yield Update(f"Article ready in {elapsed:.0f}s", report.markdown_report, "done", data=report)

    async def quick_answer(self, query: str) -> str:
        """A rough ~50 word answer. Returns "" on failure, never blocks the run."""
        prompt = f"Today's date: {date.today():%d %B %Y}\nQuery: {query}"
        try:
            result = await asyncio.wait_for(Runner.run(quick_agent, prompt), QUICK_TIMEOUT)
        except Exception as e:
            logger.warning("Quick answer unavailable: %r", e)
            return ""
        return " ".join(str(result.final_output).split())

    async def plan_searches(self, query: str) -> WebSearchPlan:
        """Plan the searches, falling back to a template plan if the model is slow or fails."""
        prompt = f"Today's date: {date.today():%d %B %Y}\nQuery: {query}"
        try:
            plan = await asyncio.wait_for(
                run_structured(planner_agent, prompt, WebSearchPlan), PLAN_TIMEOUT
            )
        except Exception as e:
            logger.warning("Planner unavailable, using fallback plan: %r", e)
            return fallback_plan(query)
        return plan if plan.searches else fallback_plan(query)

    async def research(
        self, query: str, batches: list[list[Source]], quick: asyncio.Task
    ) -> AsyncIterator[Update]:
        """Plan and search concurrently. Appends one list of sources per useful search to `batches`.

        `quick` only wakes the loop so its answer shows at once; research never waits for it.
        """
        started = time.monotonic()
        limit = asyncio.Semaphore(SEARCH_CONCURRENCY)

        async def bounded(term: str) -> list[Source]:
            async with limit:
                return await web_search(term)

        # Speculative search: the raw query starts now, without waiting for the planner.
        searches = {asyncio.create_task(bounded(query)): (0, query)}
        planner = asyncio.create_task(self.plan_searches(query))
        results: dict[int, list[Source]] = {}
        pending: set[asyncio.Task] = {planner, quick, *searches}
        quorum_at = None
        log: list[str] = []
        status = "Planning searches while running the first one"

        try:
            while pending - {quick}:
                elapsed = time.monotonic() - started
                yield Update(f"{status} · {elapsed:.0f}s", "\n".join(log))
                done, pending = await asyncio.wait(
                    pending, timeout=TICK, return_when=asyncio.FIRST_COMPLETED
                )

                if planner in done:
                    seen = {query.casefold()}
                    for item in planner.result().searches:
                        term = item.query.strip()
                        if term and term.casefold() not in seen and len(searches) <= PLANNED_SEARCHES:
                            seen.add(term.casefold())
                            task = asyncio.create_task(bounded(term))
                            searches[task] = (len(searches), term)
                            pending.add(task)

                for task in done - {planner, quick}:
                    index, term = searches[task]
                    found = task.result()
                    if found:
                        results[index] = found
                    outcome = f"{len(found)} results" if found else "no results"
                    log.append(f"- {_one_line(term)}: {outcome}")

                if planner.done():
                    finished = sum(task.done() for task in searches)
                    status = f"Searching the web ({finished}/{len(searches)} done)"
                    if quorum_at is None and len(results) >= math.ceil(QUORUM * len(searches)):
                        quorum_at = time.monotonic()

                now = time.monotonic()
                if now - started >= RESEARCH_TIMEOUT:
                    logger.warning("Research deadline hit with %d tasks pending", len(pending - {quick}))
                    break
                if quorum_at and now - quorum_at >= STRAGGLER_GRACE:
                    logger.info("Quorum met, dropping %d slow searches", len(pending - {quick}))
                    break
        finally:
            for task in pending - {quick}:  # also runs if the user abandons the request
                task.cancel()

        batches.extend(results[i] for i in sorted(results))
        if not batches:
            raise RuntimeError("Every search failed. Check the terminal log for the cause.")

    async def write_report(self, query: str, batches: list[list[Source]]):
        """Stream the article. Yields Updates, then a ReportData if any writer succeeded."""
        for attempt, (agent, budget) in enumerate(WRITERS):
            sources, research = pack_sources(batches, budget)
            prompt = (f"Today's date: {date.today():%d %B %Y}\nQuery: {query}\n\n"
                      f"Search snippets:\n\n{research}")
            label = "Writing article" if attempt == 0 else "Switching to backup writer"
            if len(sources) < MIN_SOURCES:
                label += " (limited sources found)"
            started = last_render = time.monotonic()
            text = ""
            try:
                async for delta in _stream(agent, prompt):
                    text += delta
                    now = time.monotonic()
                    # An empty delta is a heartbeat.
                    if not delta or now - last_render >= STREAM_REFRESH:
                        last_render = now
                        status = f"{label} from {len(sources)} sources · {now - started:.0f}s"
                        if not text and now - started > 8:
                            status += " · waiting for the model (possible rate limit)"
                        yield Update(status, text)
                if not text.strip():
                    raise RuntimeError("Writer returned no text")
            except Exception as e:
                logger.warning("%s failed: %r", agent.name, e)
                continue
            yield build_report(clean_citations(text, len(sources)), sources)
            return

    async def send_email(self, report: ReportData) -> None:
        """Call only after the user has agreed to it."""
        run = Runner.run(email_agent, f"Report summary: {report.short_summary}", context=report)
        await asyncio.wait_for(run, EMAIL_TIMEOUT)


def _intro(quick: asyncio.Task) -> str:
    """The quick answer as a clearly labelled block, or "" if there isn't one (yet)."""
    if not quick.done() or quick.cancelled() or not quick.result():
        return ""
    return (
        ">off you go !..\n>\n"
        f"> {quick.result()}\n\n"
    )


def _one_line(text: str) -> str:
    """Keep model- or user-written search terms from breaking the markdown activity log."""
    return " ".join(text.split()).translate(str.maketrans("", "", "<>[]`*_#"))[:100]


async def _stream(agent: Agent, prompt: str) -> AsyncIterator[str]:
    """Yield text deltas, and "" once per idle tick. Raises on stall or overall timeout."""
    queue: asyncio.Queue[str] = asyncio.Queue()

    async def produce() -> None:
        result = Runner.run_streamed(agent, prompt)
        try:
            async for event in result.stream_events():
                if event.type == "raw_response_event" and event.data.type == "response.output_text.delta":
                    queue.put_nowait(event.data.delta)
        finally:
            if not result.is_complete:
                result.cancel()

    producer = asyncio.create_task(produce())
    started = last_token = time.monotonic()
    received = False
    try:
        while not (producer.done() and queue.empty()):
            try:
                delta = await asyncio.wait_for(queue.get(), TICK)
            except asyncio.TimeoutError:
                delta = ""
            now = time.monotonic()
            if delta:
                received, last_token = True, now
            idle_limit = STALL_TIMEOUT if received else FIRST_TOKEN_TIMEOUT
            if now - last_token > idle_limit or now - started > WRITE_TIMEOUT:
                raise TimeoutError(f"{agent.name} stalled")
            yield delta
        producer.result()  # surface API errors
    finally:
        producer.cancel()