"""
ArcWarden v3.0 — Agent Policy
Self-decision logic: AgentMode, operating thresholds, self-protection rules
"""
from enum import Enum


class AgentMode(str, Enum):
    """ArcWarden operational modes — driven by treasury health."""
    NORMAL    = "NORMAL"      # Balance > $0.50 — all functions active, full escalation
    DEGRADED  = "DEGRADED"    # Balance $0.10–$0.50 — escalation only for R > 0.55
    EMERGENCY = "EMERGENCY"   # Balance < $0.10 — rules only, no Claude


# ── Treasury thresholds ────────────────────────────────────────────────────────
BALANCE_NORMAL_THRESHOLD    = 0.50   # Above → NORMAL
BALANCE_DEGRADED_THRESHOLD  = 0.10   # Above → DEGRADED
BALANCE_EMERGENCY_THRESHOLD = 0.01   # Above → EMERGENCY (still serving)
                                      # Below → self-protection (refuse requests)

# ── Risk thresholds ────────────────────────────────────────────────────────────
RISK_ALLOW_THRESHOLD    = 0.35   # R < 0.35 → ALLOW
RISK_BLOCK_THRESHOLD    = 0.65   # R ≥ 0.65 → BLOCK
                                  # 0.35 ≤ R < 0.65 → ESCALATE

# ── Escalation policy per mode ─────────────────────────────────────────────────
ESCALATION_RISK_MIN = {
    AgentMode.NORMAL:    0.35,   # Full escalation range
    AgentMode.DEGRADED:  0.55,   # Only higher-risk cases
    AgentMode.EMERGENCY: 1.00,   # Effectively disabled (no R reaches 1.0)
}

# ── Trust score adjustments ────────────────────────────────────────────────────
TRUST_GAIN_ON_ALLOW  =  0.02   # Per ALLOW decision
TRUST_LOSS_ON_BLOCK  = -0.15   # Per BLOCK decision
TRUST_MAX            =  0.99
TRUST_MIN            =  0.01

# ── Pattern learning ───────────────────────────────────────────────────────────
PATTERN_INITIAL_WEIGHT   = 0.35   # Weight when first seen
PATTERN_WEIGHT_INCREMENT = 0.05   # Per confirmation
PATTERN_WEIGHT_MAX       = 0.95
PATTERN_DECAY_PER_DAY    = 0.01   # For patterns not seen in 7+ days
PATTERN_DECAY_FLOOR      = 0.05


def determine_mode(balance: float) -> AgentMode:
    """Determine operational mode based on treasury balance."""
    if balance > BALANCE_NORMAL_THRESHOLD:
        return AgentMode.NORMAL
    elif balance > BALANCE_DEGRADED_THRESHOLD:
        return AgentMode.DEGRADED
    elif balance > BALANCE_EMERGENCY_THRESHOLD:
        return AgentMode.EMERGENCY
    else:
        # Self-protection: balance critically low
        return AgentMode.EMERGENCY


def should_escalate(risk_score: float, mode: AgentMode) -> bool:
    """Check if escalation is allowed given current mode and risk score."""
    min_risk = ESCALATION_RISK_MIN.get(mode, 1.00)
    return min_risk <= risk_score < RISK_BLOCK_THRESHOLD


def is_self_protection(balance: float) -> bool:
    """Check if ArcWarden should refuse new requests (self-protection)."""
    return balance <= BALANCE_EMERGENCY_THRESHOLD