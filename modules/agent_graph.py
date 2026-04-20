import asyncio
import json
from typing import Any, TypedDict

from loguru import logger

from config import settings
from modules.memory import memory

try:
    from langgraph.graph import END, StateGraph
    LANGGRAPH_AVAILABLE = True
except ImportError:
    LANGGRAPH_AVAILABLE = False

try:
    import anthropic
    ANTHROPIC_AVAILABLE = True
except ImportError:
    ANTHROPIC_AVAILABLE = False


class DecisionState(TypedDict, total=False):
    agent_id: str
    action_type: str
    amount_usdc: float
    destination: str
    risk_score: float
    risk_confidence: float
    rules_triggered: list[str]
    escalation_available: bool
    allow_threshold: float
    block_threshold: float
    memory_summary: str
    decision: str
    reason: str
    llm_confidence: float


class AgentPolicyGraph:
    def __init__(self):
        self.available = LANGGRAPH_AVAILABLE
        self._graph = self._build_graph() if self.available else None

    def _build_graph(self):
        graph = StateGraph(DecisionState)
        graph.add_node("retrieve_memory", self._retrieve_memory)
        graph.add_node("reason_and_decide", self._reason_and_decide)
        graph.add_edge("retrieve_memory", "reason_and_decide")
        graph.add_edge("reason_and_decide", END)
        graph.set_entry_point("retrieve_memory")
        return graph.compile()

    async def _retrieve_memory(self, state: DecisionState) -> DecisionState:
        episodes = await memory.get_recent_episodes(120)
        agent_id = state.get("agent_id", "")
        recent = [e for e in episodes if e.get("agent_id") == agent_id][:20]
        if not recent:
            summary = "No prior episodic records for this agent."
        else:
            allow_n = sum(1 for e in recent if e.get("decision") == "ALLOW")
            block_n = sum(1 for e in recent if e.get("decision") == "BLOCK")
            risky_allow = sum(1 for e in recent if e.get("outcome_label") == "risky_allow")
            safe_block = sum(1 for e in recent if e.get("outcome_label") == "safe_block")
            summary = (
                f"Recent episodes={len(recent)}, allow={allow_n}, block={block_n}, "
                f"risky_allow={risky_allow}, safe_block={safe_block}"
            )
        return {"memory_summary": summary}

    async def _reason_and_decide(self, state: DecisionState) -> DecisionState:
        risk = float(state.get("risk_score", 0.0))
        allow_threshold = float(state.get("allow_threshold", 0.35))
        block_threshold = float(state.get("block_threshold", 0.65))
        escalation_available = bool(state.get("escalation_available", False))

        if not ANTHROPIC_AVAILABLE or settings.anthropic_api_key == "demo_key":
            if risk < allow_threshold:
                decision = "ALLOW"
            elif risk >= block_threshold:
                decision = "BLOCK"
            elif escalation_available:
                decision = "ESCALATE"
            else:
                decision = "BLOCK" if risk >= 0.55 else "ALLOW"
            return {
                "decision": decision,
                "reason": "Graph fallback heuristic decision.",
                "llm_confidence": 0.6,
            }

        payload = {
            "action": {
                "agent_id": state.get("agent_id"),
                "action_type": state.get("action_type"),
                "amount_usdc": state.get("amount_usdc"),
                "destination": state.get("destination"),
            },
            "risk": {
                "score": risk,
                "confidence": state.get("risk_confidence"),
                "rules_triggered": state.get("rules_triggered", []),
            },
            "policy": {
                "allow_threshold": allow_threshold,
                "block_threshold": block_threshold,
                "escalation_available": escalation_available,
            },
            "memory_summary": state.get("memory_summary", ""),
        }
        system = (
            "You are ArcWarden policy graph node. Return ONLY JSON: "
            '{"decision":"ALLOW|BLOCK|ESCALATE","reason":"<=120 chars","confidence":0.0}.'
        )
        async with asyncio.timeout(settings.decision_ai_timeout_s):
            client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
            msg = await client.messages.create(
                model=settings.decision_ai_model,
                max_tokens=180,
                system=system,
                messages=[{"role": "user", "content": json.dumps(payload)}],
            )
        data = json.loads(msg.content[0].text.strip())
        return {
            "decision": str(data.get("decision", "BLOCK")).upper(),
            "reason": str(data.get("reason", "Graph model decision"))[:120],
            "llm_confidence": float(data.get("confidence", 0.7)),
        }

    async def decide(self, state: DecisionState) -> dict[str, Any] | None:
        if not self.available or self._graph is None:
            return None
        try:
            out = await self._graph.ainvoke(state)
            decision = str(out.get("decision", "")).upper()
            if decision not in {"ALLOW", "BLOCK", "ESCALATE"}:
                return None
            if decision == "ESCALATE" and not bool(state.get("escalation_available", False)):
                return None
            return {
                "decision": decision,
                "reason": out.get("reason", "Graph decision"),
                "confidence": float(out.get("llm_confidence", 0.7)),
                "source": "langgraph",
            }
        except Exception as exc:
            logger.warning(f"[AGENT_GRAPH] graph execution failed: {exc}")
            return None


agent_policy_graph = AgentPolicyGraph()

