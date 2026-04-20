import asyncio
import json
from typing import Any

from loguru import logger

from config import settings
from modules.memory import memory

try:
    from crewai import Agent, Crew, Process, Task
    CREWAI_AVAILABLE = True
except ImportError:
    CREWAI_AVAILABLE = False

try:
    import anthropic
    ANTHROPIC_AVAILABLE = True
except ImportError:
    ANTHROPIC_AVAILABLE = False


class CrewDecisionBrain:
    def __init__(self):
        self.available = CREWAI_AVAILABLE and settings.crewai_enabled

    async def decide(self, payload: dict[str, Any]) -> dict[str, Any] | None:
        if not self.available:
            return None
        if not ANTHROPIC_AVAILABLE or settings.anthropic_api_key == "demo_key":
            return None

        episodes = await memory.get_recent_episodes(100)
        recent_for_agent = [e for e in episodes if e.get("agent_id") == payload.get("agent_id")][:15]
        memory_note = (
            f"episodes={len(recent_for_agent)}, "
            f"risky_allow={sum(1 for e in recent_for_agent if e.get('outcome_label') == 'risky_allow')}, "
            f"safe_block={sum(1 for e in recent_for_agent if e.get('outcome_label') == 'safe_block')}"
        )

        planner = Agent(
            role="Planner",
            goal="Structure the security decision context.",
            backstory="Plans what analysis matters most for fast and safe decisions.",
            allow_delegation=True,
            verbose=False,
        )
        risk_analyst = Agent(
            role="Risk Analyst",
            goal="Assess fraud and security risk conservatively.",
            backstory="Expert in risk scoring, anomaly detection, and attack patterns.",
            allow_delegation=False,
            verbose=False,
        )
        treasurer = Agent(
            role="Treasurer",
            goal="Protect ArcWarden treasury and avoid unprofitable risk.",
            backstory="Balances security quality with escalation cost and service economics.",
            allow_delegation=False,
            verbose=False,
        )

        planner_task = Task(
            description=(
                "Given this action and state, summarize the 3 most important factors for decision. "
                f"Input JSON: {json.dumps(payload)}"
            ),
            expected_output="Short bullet-like text summary with key factors.",
            agent=planner,
        )
        risk_task = Task(
            description=(
                "Using planner summary, propose decision among ALLOW/BLOCK/ESCALATE with confidence and short reason. "
                f"Memory note: {memory_note}"
            ),
            expected_output='JSON: {"decision":"ALLOW|BLOCK|ESCALATE","confidence":0.0,"reason":"..."}',
            agent=risk_analyst,
            context=[planner_task],
        )
        treasury_task = Task(
            description=(
                "Validate if proposed decision is treasury-safe. Keep fund protection as top priority. "
                "Return final JSON only."
            ),
            expected_output='JSON: {"decision":"ALLOW|BLOCK|ESCALATE","confidence":0.0,"reason":"..."}',
            agent=treasurer,
            context=[risk_task],
        )

        crew = Crew(
            agents=[planner, risk_analyst, treasurer],
            tasks=[planner_task, risk_task, treasury_task],
            process=Process.sequential,
            verbose=False,
        )

        try:
            async with asyncio.timeout(settings.decision_ai_timeout_s + 3):
                result = await crew.kickoff_async()
            text = str(result).strip()
            start = text.find("{")
            end = text.rfind("}")
            if start == -1 or end == -1:
                return None
            data = json.loads(text[start:end + 1])
            decision = str(data.get("decision", "")).upper()
            if decision not in {"ALLOW", "BLOCK", "ESCALATE"}:
                return None
            if decision == "ESCALATE" and not bool(payload.get("escalation_available", False)):
                return None
            return {
                "decision": decision,
                "reason": str(data.get("reason", "CrewAI final decision"))[:140],
                "confidence": float(data.get("confidence", 0.7)),
                "source": "crewai",
            }
        except Exception as exc:
            logger.warning(f"[CREW_BRAIN] execution failed: {exc}")
            return None


crew_decision_brain = CrewDecisionBrain()

