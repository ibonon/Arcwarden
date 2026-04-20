"""
ArcWarden v3.0 — Risk Engine
numpy-based risk scoring: R = clip(dot(weights, [A, C, H]), 0, 1)
"""
import time
import hashlib
from collections import deque
from dataclasses import dataclass
from typing import Optional
import numpy as np
from pydantic import BaseModel, Field
from loguru import logger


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


@dataclass
class RuleResult:
    name: str
    delta: float
    triggered: bool


# ────────────────────────────────────────────────────────────────────────────────
# Sliding window for frequency tracking (per agent_id)
# ────────────────────────────────────────────────────────────────────────────────
_frequency_windows: dict[str, deque] = {}
_whitelist: set[str] = set()
_blacklist: set[str] = {
    "0xdead0000000000000000000000000000000000ff",
    "0xbad00000000000000000000000000000000000ff",
}


def _get_frequency(agent_id: str) -> float:
    """Return number of actions in last 60 seconds for agent."""
    now = time.time()
    if agent_id not in _frequency_windows:
        _frequency_windows[agent_id] = deque()
    window = _frequency_windows[agent_id]
    # Purge old entries
    while window and now - window[0] > 60.0:
        window.popleft()
    rpm = len(window)
    window.append(now)
    return rpm


def add_to_whitelist(address: str):
    _whitelist.add(address.lower())


def add_to_blacklist(address: str):
    _blacklist.add(address.lower())


# ────────────────────────────────────────────────────────────────────────────────
# Risk Engine
# ────────────────────────────────────────────────────────────────────────────────

class RiskEngine:
    """
    Computes R = clip(dot([w_action, w_context, w_history], [A, C, H]), 0, 1)
    W = [0.40, 0.30, 0.30]
    """

    WEIGHTS = np.array([0.40, 0.30, 0.30])

    async def score(
        self,
        action: ActionInput,
        agent_profile: dict,
        pattern_extra: float = 0.0,
    ) -> RiskOutput:
        t_start = time.perf_counter()

        rules: list[RuleResult] = []

        dest = action.destination.lower()
        amount = action.amount_usdc
        avg = agent_profile.get("avg_amount_usdc", 0.01) or 0.01
        trust = agent_profile.get("trust_score", 0.5)
        tx_count = agent_profile.get("tx_count", 0)
        freq = _get_frequency(action.agent_id)
        ctx_freq = action.context.get("frequency_last_minute", freq)

        # ── ACTION COMPONENT (A) ──────────────────────────────────────────────
        A = 0.0
        hard_block = False
        hard_block_reason = ""

        # Blacklisted destination
        r_blacklist = RuleResult("destination_blacklisted", 0.50, dest in _blacklist)
        rules.append(r_blacklist)
        if r_blacklist.triggered:
            A += 0.50
            hard_block = True
            hard_block_reason = "destination_blacklisted"

        # Amount anomaly vs historical average
        ratio = amount / avg if avg > 0 else 1.0
        if ratio > 10:
            r = RuleResult(f"amount_{amount:.2f}_vs_avg_{avg:.3f}", 0.35, True)
            rules.append(r)
            A += 0.35
        elif ratio > 5:
            r = RuleResult(f"amount_{amount:.2f}_vs_avg_{avg:.3f}_mod", 0.18, True)
            rules.append(r)
            A += 0.18

        # Unknown destination (not in whitelist, not previously seen)
        if dest and dest not in _whitelist and tx_count < 3:
            r = RuleResult("unknown_destination", 0.25, True)
            rules.append(r)
            A += 0.25
            # Hard defense: new/low-history agent sending significant amount to unknown target.
            if amount >= 1.0:
                hard_block = True
                hard_block_reason = "new_agent_high_amount_unknown_destination"

        # Whitelisted destination (bonus)
        if dest in _whitelist:
            r = RuleResult("destination_whitelisted", -0.30, True)
            rules.append(r)
            A -= 0.30

        # Contract interaction without history
        if action.action_type == "contract_interaction" and tx_count == 0:
            r = RuleResult("contract_interaction_no_history", 0.15, True)
            rules.append(r)
            A += 0.15

        # ── CONTEXT COMPONENT (C) ─────────────────────────────────────────────
        C = 0.0

        if ctx_freq > 10:
            r = RuleResult(f"high_frequency_{ctx_freq:.0f}rpm", 0.20, True)
            rules.append(r)
            C += 0.20
            if ratio > 20:
                hard_block = True
                hard_block_reason = "extreme_frequency_and_amount_anomaly"
        elif ctx_freq > 5:
            r = RuleResult(f"elevated_frequency_{ctx_freq:.0f}rpm", 0.10, True)
            rules.append(r)
            C += 0.10

        # Known attack pattern from MemoClaw
        if pattern_extra > 0:
            r = RuleResult(f"memoclaw_pattern_weight_{pattern_extra:.2f}", pattern_extra, True)
            rules.append(r)
            C += pattern_extra
            if pattern_extra >= 0.45:
                hard_block = True
                hard_block_reason = "known_attack_pattern_confirmed"

        # ── HISTORY COMPONENT (H) ─────────────────────────────────────────────
        H = 0.0

        if tx_count == 0:
            r = RuleResult("no_transaction_history", 0.10, True)
            rules.append(r)
            H += 0.10

        if trust < 0.3:
            r = RuleResult(f"low_trust_score_{trust:.2f}", 0.15, True)
            rules.append(r)
            H += 0.15

        critical_signals = (
            ratio > 5
            or ctx_freq > 8
            or pattern_extra > 0
            or dest in _blacklist
        )
        if trust > 0.8 and not critical_signals:
            r = RuleResult(f"high_trust_score_{trust:.2f}", -0.20, True)
            rules.append(r)
            H -= 0.20

        # ── COMPOSITE SCORE ───────────────────────────────────────────────────
        components_raw = np.array([A, C, H])
        R_raw = float(np.dot(self.WEIGHTS, components_raw))
        R = float(np.clip(R_raw, 0.0, 1.0))

        # Confidence: higher when rules clearly fired, lower in grey zone
        triggered_count = sum(1 for r in rules if r.triggered and r.delta > 0)
        confidence = min(0.98, 0.55 + triggered_count * 0.08)

        triggered_names = [r.name for r in rules if r.triggered]

        t_end = time.perf_counter()
        ms = int((t_end - t_start) * 1000)

        logger.debug(f"[RISK] agent={action.agent_id} R={R:.3f} rules={triggered_names} ({ms}ms)")

        return RiskOutput(
            risk_score=R,
            confidence=confidence,
            components={
                "action": float(np.clip(A, 0, 1)),
                "context": float(np.clip(C, 0, 1)),
                "history": float(np.clip(H, 0, 1)),
            },
            rules_triggered=triggered_names,
            hard_block=hard_block,
            hard_block_reason=hard_block_reason,
            processing_time_ms=ms,
        )


risk_engine = RiskEngine()
