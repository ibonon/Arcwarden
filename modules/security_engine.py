"""
ArcWarden v3.0 — Security Engine
Combines Risk vector scoring (R = clip(dot(weights, [A, C, H]), 0, 1))
and Decision Engine (ALLOW / BLOCK / ESCALATE) into a unified module.
"""
import asyncio
import hashlib
import json
import time
from datetime import datetime, timezone
from enum import Enum
from dataclasses import dataclass
from typing import Optional
from collections import deque

import numpy as np
from pydantic import BaseModel, Field
from loguru import logger

from config import settings
from modules.ai_engines import policy_brain, crew_decision_brain, agent_policy_graph
from clients.integrations import arc_client
from agent.loop import AgentMode

try:
    import anthropic
    ANTHROPIC_AVAILABLE = True
except ImportError:
    ANTHROPIC_AVAILABLE = False


# ────────────────────────────────────────────────────────────────────────────────
# Shared Pydantic Models for Inputs/Outputs
# ────────────────────────────────────────────────────────────────────────────────

class ActionInput(BaseModel):
    agent_id: str
    action_type: str  # transfer | api_call | contract_interaction | swap
    amount_usdc: float = 0.0
    destination: str = ""
    context: dict = Field(default_factory=dict)
    payment_tx_hash: Optional[str] = None

class RiskOutput(BaseModel):
    risk_score: float
    confidence: float
    components: dict
    rules_triggered: list[str]
    hard_block: bool = False
    hard_block_reason: str = ""
    processing_time_ms: int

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

@dataclass
class RuleResult:
    name: str
    delta: float
    triggered: bool

# ────────────────────────────────────────────────────────────────────────────────
# Helper tracking states
# ────────────────────────────────────────────────────────────────────────────────
_frequency_windows: dict[str, deque] = {}
_whitelist: set[str] = set()
_blacklist: set[str] = {
    "0xdead0000000000000000000000000000000000ff",
    "0xbad00000000000000000000000000000000000ff",
}

def _get_frequency(agent_id: str) -> float:
    now = time.time()
    if agent_id not in _frequency_windows:
        _frequency_windows[agent_id] = deque()
    window = _frequency_windows[agent_id]
    while window and now - window[0] > 60.0:
        window.popleft()
    rpm = len(window)
    window.append(now)
    return rpm

def add_to_whitelist(address: str):
    _whitelist.add(address.lower())

def add_to_blacklist(address: str):
    _blacklist.add(address.lower())

def _make_action_hash(agent_id: str, action_type: str, amount: float, destination: str) -> str:
    raw = f"{agent_id}:{action_type}:{amount:.6f}:{destination}:{time.time_ns()}"
    return hashlib.sha256(raw.encode()).hexdigest()[:16]

def _build_reason(risk_score: float, rules: list[str]) -> str:
    if not rules:
        return f"Score {risk_score:.3f} — no specific rules triggered."
    rule_str = ", ".join(rules[:4])
    return f"Score {risk_score:.3f} — {rule_str}."


# ────────────────────────────────────────────────────────────────────────────────
# Risk Engine
# ────────────────────────────────────────────────────────────────────────────────
class RiskEngine:
    WEIGHTS = np.array([0.55, 0.30, 0.15])

    async def score(self, action: ActionInput, agent_profile: dict, pattern_extra: float = 0.0) -> RiskOutput:
        t_start = time.perf_counter()
        rules: list[RuleResult] = []

        dest = action.destination.lower()
        amount = action.amount_usdc
        avg = agent_profile.get("avg_amount_usdc", 0.01) or 0.01
        trust = agent_profile.get("trust_score", 0.5)
        tx_count = agent_profile.get("tx_count", 0)
        freq = _get_frequency(action.agent_id)
        ctx_freq = action.context.get("frequency_last_minute", freq)

        A = 0.0
        hard_block = False
        hard_block_reason = ""

        # Action Rules
        r_blacklist = RuleResult("destination_blacklisted", 0.50, dest in _blacklist)
        rules.append(r_blacklist)
        if r_blacklist.triggered:
            A += 0.50
            hard_block = True
            hard_block_reason = "destination_blacklisted"

        ratio = amount / avg if avg > 0 else 1.0
        if ratio > 10:
            rules.append(RuleResult(f"amount_{amount:.2f}_vs_avg_{avg:.3f}", 0.35, True))
            A += 0.35
        elif ratio > 5:
            rules.append(RuleResult(f"amount_{amount:.2f}_vs_avg_{avg:.3f}_mod", 0.18, True))
            A += 0.18

        unknown_destination = False
        if dest and dest not in _whitelist and tx_count < 3:
            rules.append(RuleResult("unknown_destination", 0.25, True))
            A += 0.25
            unknown_destination = True
            if amount >= 1.0:
                hard_block = True
                hard_block_reason = "new_agent_high_amount_unknown_destination"
        elif dest and dest not in _whitelist and ratio > 20:
            hard_block = True
            hard_block_reason = "extreme_amount_spike_to_unknown_destination"
            unknown_destination = True

        if dest in _whitelist:
            rules.append(RuleResult("destination_whitelisted", -0.30, True))
            A -= 0.30

        if action.action_type == "contract_interaction" and tx_count == 0:
            rules.append(RuleResult("contract_interaction_no_history", 0.15, True))
            A += 0.15

        # Context Rules
        C = 0.0
        if ctx_freq > 10:
            rules.append(RuleResult(f"high_frequency_{ctx_freq:.0f}rpm", 0.20, True))
            C += 0.20
            if ratio > 20:
                hard_block = True
                hard_block_reason = "extreme_frequency_and_amount_anomaly"
            elif ratio > 10 and dest not in _whitelist:
                hard_block = True
                hard_block_reason = "high_frequency_amount_spike_unknown_destination"
        elif ctx_freq > 5:
            rules.append(RuleResult(f"elevated_frequency_{ctx_freq:.0f}rpm", 0.10, True))
            C += 0.10

        if action.action_type == "transfer" and amount >= 20 and dest and dest not in _whitelist:
            hard_block = True
            hard_block_reason = "obvious_large_risky_transfer"

        if pattern_extra > 0:
            rules.append(RuleResult(f"memoclaw_pattern_weight_{pattern_extra:.2f}", pattern_extra, True))
            C += pattern_extra
            if pattern_extra >= 0.45:
                hard_block = True
                hard_block_reason = "known_attack_pattern_confirmed"

        # History Rules
        H = 0.0
        if tx_count == 0:
            rules.append(RuleResult("no_transaction_history", 0.10, True))
            H += 0.10

        if trust < 0.3:
            rules.append(RuleResult(f"low_trust_score_{trust:.2f}", 0.15, True))
            H += 0.15

        critical_signals = (ratio > 5 or ctx_freq > 8 or pattern_extra > 0 or dest in _blacklist)
        if trust > 0.8 and not critical_signals:
            rules.append(RuleResult(f"high_trust_score_{trust:.2f}", -0.20, True))
            H -= 0.20

        # Scoring
        components_raw = np.array([A, C, H])
        R_raw = float(np.dot(self.WEIGHTS, components_raw))
        risk_boost = 0.0
        if ratio > 10: risk_boost += 0.22
        elif ratio > 5: risk_boost += 0.10
        if unknown_destination: risk_boost += 0.15
        if ctx_freq > 10: risk_boost += 0.14
        elif ctx_freq > 5: risk_boost += 0.08
        if tx_count == 0 and amount > 0.5: risk_boost += 0.12
        if pattern_extra > 0: risk_boost += min(0.20, pattern_extra * 0.5)

        R = float(np.clip(R_raw + risk_boost, 0.0, 1.0))

        triggered_count = sum(1 for r in rules if r.triggered and r.delta > 0)
        confidence = min(0.98, 0.55 + triggered_count * 0.08)
        triggered_names = [r.name for r in rules if r.triggered]

        ms = int((time.perf_counter() - t_start) * 1000)
        logger.debug(f"[RISK] agent={action.agent_id} R={R:.3f} rules={triggered_names} ({ms}ms)")

        return RiskOutput(
            risk_score=R, confidence=confidence,
            components={"action": float(np.clip(A, 0, 1)), "context": float(np.clip(C, 0, 1)), "history": float(np.clip(H, 0, 1))},
            rules_triggered=triggered_names, hard_block=hard_block, hard_block_reason=hard_block_reason, processing_time_ms=ms
        )

risk_engine = RiskEngine()


# ────────────────────────────────────────────────────────────────────────────────
# Decision Engine
# ────────────────────────────────────────────────────────────────────────────────
class DecisionEngine:
    async def _decide_with_rules(self, risk_score: float, escalation_available: bool, allow_threshold: float, block_threshold: float) -> Decision:
        if risk_score < allow_threshold: return Decision.ALLOW
        if risk_score >= block_threshold: return Decision.BLOCK
        if escalation_available: return Decision.ESCALATE
        return Decision.ESCALATE if risk_score >= 0.50 else Decision.ALLOW

    async def _decide_with_ai(self, agent_id: str, action_type: str, amount_usdc: float, destination: str, risk: RiskOutput, arcwarden_mode: AgentMode, escalation_available: bool, agent_profile: dict | None) -> tuple[Decision | None, str]:
        if not settings.decision_ai_enabled: return None, "decision_ai_disabled"
        if not ANTHROPIC_AVAILABLE or settings.anthropic_api_key == "demo_key": return None, "anthropic_unavailable"

        allow_threshold, block_threshold = await policy_brain.get_thresholds()
        payload = {
            "agent_id": agent_id, "action_type": action_type, "amount_usdc": amount_usdc, "destination": destination,
            "risk_score": risk.risk_score, "confidence": risk.confidence, "rules_triggered": risk.rules_triggered,
            "arcwarden_mode": arcwarden_mode.value, "escalation_available": escalation_available, "agent_profile": agent_profile or {},
        }
        crew_result = await crew_decision_brain.decide(payload)
        if crew_result: return Decision(crew_result["decision"]), "ai_crewai"

        graph_result = await agent_policy_graph.decide({
            "agent_id": agent_id, "action_type": action_type, "amount_usdc": amount_usdc, "destination": destination,
            "risk_score": risk.risk_score, "risk_confidence": risk.confidence, "rules_triggered": risk.rules_triggered,
            "escalation_available": escalation_available, "allow_threshold": allow_threshold, "block_threshold": block_threshold,
        })
        if graph_result: return Decision(graph_result["decision"]), "ai_langgraph"

        system_prompt = (
            "You are ArcWarden policy brain. Return strict JSON only: "
            '{"decision":"ALLOW|BLOCK|ESCALATE","reason":"<=120 chars","confidence":0.0}. '
            "Prioritize fund safety. Use ESCALATE only in ambiguous zone and when escalation_available=true."
        )
        try:
            async with asyncio.timeout(settings.decision_ai_timeout_s):
                client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
                msg = await client.messages.create(
                    model=settings.decision_ai_model, max_tokens=180, system=system_prompt,
                    messages=[{"role": "user", "content": json.dumps(payload)}]
                )
            data = json.loads(msg.content[0].text.strip())
            raw_decision = str(data.get("decision", "")).upper()
            if raw_decision not in {"ALLOW", "BLOCK", "ESCALATE"}: return None, "invalid_ai_decision"
            if raw_decision == "ESCALATE" and not escalation_available: return None, "ai_requested_unavailable_escalation"
            return Decision(raw_decision), "ai"
        except Exception as exc:
            logger.warning(f"[DECISION] AI fallback triggered: {exc}")
            return None, "ai_error"

    async def decide(self, agent_id: str, action_type: str, amount_usdc: float, destination: str, risk: RiskOutput, arcwarden_mode: AgentMode, escalation_available: bool = False, agent_profile: dict | None = None) -> DecisionOutput:
        t_start = time.perf_counter()
        R = risk.risk_score
        action_hash = _make_action_hash(agent_id, action_type, amount_usdc, destination)
        allow_threshold, block_threshold = await policy_brain.get_thresholds()
        policy_source = "rules"

        if risk.hard_block:
            decision, policy_source = Decision.BLOCK, f"hard_rule:{risk.hard_block_reason}"
        else:
            ai_decision, ai_status = await self._decide_with_ai(agent_id, action_type, amount_usdc, destination, risk, arcwarden_mode, escalation_available, agent_profile)
            if ai_decision:
                decision, policy_source = ai_decision, ai_status
            else:
                decision = await self._decide_with_rules(R, escalation_available, allow_threshold, block_threshold)
                policy_source = f"rules_fallback:{ai_status}"

        reason = _build_reason(R, risk.rules_triggered)
        logger.info(f"[DECISION] {decision.value} | agent={agent_id} | R={R:.3f} | source={policy_source} | {reason}")

        arc_tx = await arc_client.log_decision_onchain(action_hash, decision.value, R)
        total_ms = int((time.perf_counter() - t_start) * 1000) + risk.processing_time_ms

        return DecisionOutput(
            decision=decision.value, risk_score=round(R, 4), confidence=round(risk.confidence, 4),
            reason=reason, action_hash=action_hash, arc_tx_log=arc_tx, arcwarden_mode=arcwarden_mode.value,
            escalation_available=escalation_available, escalation_cost_usdc=settings.arcwarden_escalate_price_usdc,
            policy_source=policy_source, processing_time_ms=total_ms, timestamp=datetime.now(timezone.utc).isoformat()
        )

decision_engine = DecisionEngine()
