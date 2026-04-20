"""
ArcWarden v3.0 — Decision Engine
ALLOW / BLOCK / ESCALATE — with onchain Arc logging
"""
import asyncio
import hashlib
import json
import time
from datetime import datetime, timezone
from enum import Enum
from pydantic import BaseModel
from loguru import logger
from config import settings
from modules.risk_engine import RiskOutput
from clients.arc_client import arc_client
from agent.policy import AgentMode
from modules.policy_brain import policy_brain
from modules.agent_graph import agent_policy_graph
from modules.crew_brain import crew_decision_brain

try:
    import anthropic
    ANTHROPIC_AVAILABLE = True
except ImportError:
    ANTHROPIC_AVAILABLE = False


class Decision(str, Enum):
    ALLOW    = "ALLOW"
    BLOCK    = "BLOCK"
    ESCALATE = "ESCALATE"


class DecisionOutput(BaseModel):
    decision: str
    risk_score: float
    confidence: float
    reason: str
    action_hash: str
    arc_tx_log: str
    arcwarden_mode: str
    escalation_available: bool = False
    escalation_cost_usdc: float = 0.003
    policy_source: str = "rules"
    processing_time_ms: int
    timestamp: str


def _make_action_hash(agent_id: str, action_type: str, amount: float, destination: str) -> str:
    raw = f"{agent_id}:{action_type}:{amount:.6f}:{destination}:{time.time_ns()}"
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def _build_reason(risk_score: float, rules: list[str]) -> str:
    if not rules:
        return f"Score {risk_score:.3f} — no specific rules triggered."
    rule_str = ", ".join(rules[:4])  # Max 4 rules in reason
    return f"Score {risk_score:.3f} — {rule_str}."


class DecisionEngine:
    """Applies risk thresholds and logs every decision onchain."""

    async def _decide_with_rules(
        self,
        risk_score: float,
        escalation_available: bool,
        allow_threshold: float,
        block_threshold: float,
    ) -> Decision:
        if risk_score < allow_threshold:
            return Decision.ALLOW
        if risk_score >= block_threshold:
            return Decision.BLOCK
        if escalation_available:
            return Decision.ESCALATE
        return Decision.BLOCK if risk_score >= 0.55 else Decision.ALLOW

    async def _decide_with_ai(
        self,
        agent_id: str,
        action_type: str,
        amount_usdc: float,
        destination: str,
        risk: RiskOutput,
        arcwarden_mode: AgentMode,
        escalation_available: bool,
        agent_profile: dict | None,
    ) -> tuple[Decision | None, str]:
        if not settings.decision_ai_enabled:
            return None, "decision_ai_disabled"
        if not ANTHROPIC_AVAILABLE or settings.anthropic_api_key == "demo_key":
            return None, "anthropic_unavailable"
        allow_threshold, block_threshold = await policy_brain.get_thresholds()
        payload = {
            "agent_id": agent_id,
            "action_type": action_type,
            "amount_usdc": amount_usdc,
            "destination": destination,
            "risk_score": risk.risk_score,
            "confidence": risk.confidence,
            "rules_triggered": risk.rules_triggered,
            "components": risk.components,
            "arcwarden_mode": arcwarden_mode.value,
            "escalation_available": escalation_available,
            "agent_profile": agent_profile or {},
            "thresholds": {
                "allow_below": allow_threshold,
                "block_at_or_above": block_threshold,
            },
        }
        crew_result = await crew_decision_brain.decide(payload)
        if crew_result:
            return Decision(crew_result["decision"]), "ai_crewai"
        graph_result = await agent_policy_graph.decide(
            {
                "agent_id": agent_id,
                "action_type": action_type,
                "amount_usdc": amount_usdc,
                "destination": destination,
                "risk_score": risk.risk_score,
                "risk_confidence": risk.confidence,
                "rules_triggered": risk.rules_triggered,
                "escalation_available": escalation_available,
                "allow_threshold": allow_threshold,
                "block_threshold": block_threshold,
            }
        )
        if graph_result:
            return Decision(graph_result["decision"]), "ai_langgraph"
        system_prompt = (
            "You are ArcWarden policy brain. Return strict JSON only: "
            '{"decision":"ALLOW|BLOCK|ESCALATE","reason":"<=120 chars","confidence":0.0}. '
            "Prioritize fund safety. Use ESCALATE only in ambiguous zone and when escalation_available=true."
        )
        try:
            async with asyncio.timeout(settings.decision_ai_timeout_s):
                client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
                msg = await client.messages.create(
                    model=settings.decision_ai_model,
                    max_tokens=180,
                    system=system_prompt,
                    messages=[{"role": "user", "content": json.dumps(payload)}],
                )
            text = msg.content[0].text.strip()
            data = json.loads(text)
            raw_decision = str(data.get("decision", "")).upper()
            if raw_decision not in {"ALLOW", "BLOCK", "ESCALATE"}:
                return None, "invalid_ai_decision"
            if raw_decision == "ESCALATE" and not escalation_available:
                return None, "ai_requested_unavailable_escalation"
            return Decision(raw_decision), "ai"
        except Exception as exc:
            logger.warning(f"[DECISION] AI fallback triggered: {exc}")
            return None, "ai_error"

    async def decide(
        self,
        agent_id: str,
        action_type: str,
        amount_usdc: float,
        destination: str,
        risk: RiskOutput,
        arcwarden_mode: AgentMode,
        escalation_available: bool = False,
        agent_profile: dict | None = None,
    ) -> DecisionOutput:
        t_start = time.perf_counter()

        R = risk.risk_score
        action_hash = _make_action_hash(agent_id, action_type, amount_usdc, destination)
        allow_threshold, block_threshold = await policy_brain.get_thresholds()
        policy_source = "rules"
        if risk.hard_block:
            decision = Decision.BLOCK
            policy_source = f"hard_rule:{risk.hard_block_reason}"
        else:
            ai_decision, ai_status = await self._decide_with_ai(
                agent_id=agent_id,
                action_type=action_type,
                amount_usdc=amount_usdc,
                destination=destination,
                risk=risk,
                arcwarden_mode=arcwarden_mode,
                escalation_available=escalation_available,
                agent_profile=agent_profile,
            )
            if ai_decision is not None:
                decision = ai_decision
                policy_source = ai_status
            else:
                decision = await self._decide_with_rules(R, escalation_available, allow_threshold, block_threshold)
                policy_source = f"rules_fallback:{ai_status}"

        reason = _build_reason(R, risk.rules_triggered)
        logger.info(
            f"[DECISION] {decision.value} | agent={agent_id} | "
            f"R={R:.3f} | source={policy_source} | {reason}"
        )

        # ── Log onchain Arc ───────────────────────────────────────────────────
        arc_tx = await arc_client.log_decision_onchain(action_hash, decision.value, R)

        t_end = time.perf_counter()
        total_ms = int((t_end - t_start) * 1000) + risk.processing_time_ms

        return DecisionOutput(
            decision=decision.value,
            risk_score=round(R, 4),
            confidence=round(risk.confidence, 4),
            reason=reason,
            action_hash=action_hash,
            arc_tx_log=arc_tx,
            arcwarden_mode=arcwarden_mode.value,
            escalation_available=escalation_available,
            escalation_cost_usdc=settings.arcwarden_escalate_price_usdc,
            policy_source=policy_source,
            processing_time_ms=total_ms,
            timestamp=datetime.now(timezone.utc).isoformat(),
        )


decision_engine = DecisionEngine()
