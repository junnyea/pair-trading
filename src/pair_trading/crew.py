"""Crew wiring for both process modes.

CREW_PROCESS=hierarchical (default): Maestro is manager_agent — it must not
appear in the agents list and must carry no tools (crewai enforces both).
CREW_PROCESS=sequential: fallback where Maestro is a coordinator agent and
the three analyst tasks run concurrently via async_execution.

Tasks are built manually inside crew() rather than with @task because
context, async_execution, and output_pydantic differ per mode and cannot be
expressed in tasks.yaml.
"""

import os

from crewai import Agent, Crew, Process, Task
from crewai.project import CrewBase, agent, crew

from pair_trading.schemas import PairSignal
from pair_trading.tools import PairDataTool, PairStatsTool, StrategyBacktestTool


def _toolset() -> list:
    return [PairDataTool(), PairStatsTool(), StrategyBacktestTool()]


@CrewBase
class PairTradingCrew:
    agents_config = "config/agents.yaml"
    tasks_config = "config/tasks.yaml"

    @agent
    def scout(self) -> Agent:
        return Agent(config=self.agents_config["scout"], tools=_toolset(), verbose=True)

    @agent
    def maestro(self) -> Agent:
        return Agent(
            config=self.agents_config["maestro"],
            tools=[],
            allow_delegation=True,
            verbose=True,
        )

    @agent
    def sigma(self) -> Agent:
        return Agent(config=self.agents_config["sigma"], tools=_toolset(), verbose=True)

    @agent
    def anchor(self) -> Agent:
        return Agent(
            config=self.agents_config["anchor"], tools=_toolset(), verbose=True
        )

    @agent
    def drift(self) -> Agent:
        return Agent(config=self.agents_config["drift"], tools=_toolset(), verbose=True)

    @agent
    def verdict(self) -> Agent:
        return Agent(
            config=self.agents_config["verdict"], tools=_toolset(), verbose=True
        )

    @crew
    def crew(self) -> Crew:
        mode = os.environ.get("CREW_PROCESS", "hierarchical").strip().lower()
        if mode not in ("hierarchical", "sequential"):
            raise ValueError(f"CREW_PROCESS must be hierarchical or sequential, got {mode!r}")

        scout_t = Task(config=self.tasks_config["scout_task"], agent=self.scout())
        sigma_t = Task(config=self.tasks_config["sigma_task"], agent=self.sigma())
        anchor_t = Task(config=self.tasks_config["anchor_task"], agent=self.anchor())
        drift_t = Task(config=self.tasks_config["drift_task"], agent=self.drift())
        verdict_t = Task(
            config=self.tasks_config["verdict_task"],
            agent=self.verdict(),
            output_pydantic=PairSignal,
        )
        analysts = (sigma_t, anchor_t, drift_t)

        if mode == "hierarchical":
            for t in analysts:
                t.context = [scout_t]
            verdict_t.context = [scout_t, *analysts]
            return Crew(
                agents=[self.scout(), self.sigma(), self.anchor(), self.drift(), self.verdict()],
                tasks=[scout_t, *analysts, verdict_t],
                process=Process.hierarchical,
                manager_agent=self.maestro(),
                cache=True,
                verbose=True,
            )

        coord_t = Task(config=self.tasks_config["coordination_task"], agent=self.maestro())
        coord_t.context = [scout_t]
        for t in analysts:
            t.async_execution = True
            t.context = [scout_t, coord_t]
        verdict_t.context = [scout_t, coord_t, *analysts]
        return Crew(
            agents=[self.scout(), self.maestro(), self.sigma(), self.anchor(), self.drift(), self.verdict()],
            tasks=[scout_t, coord_t, *analysts, verdict_t],
            process=Process.sequential,
            cache=True,
            verbose=True,
        )
