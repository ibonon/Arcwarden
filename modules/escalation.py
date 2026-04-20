"""
ArcWarden v3.0 — Escalation Engine (Intelligence Layer)
Claude claude-sonnet-4-20250514 + rule-based fallback
"""
import asyncio
import json
from pydantic import BaseModel
from loguru import logger
from config import settings

try:
    import anthropic
    ANTHROPIC_AVAILABLE = True
except ImportError:
    ANTHROPIC_AVAILABLE = False
    logger.warning("[ESCALATION] anthropic SDK not installed — fallback only")


SYSTEM_PROMPT = """Tu es le système d'escalation de ArcWarden, un agent de sécurité autonome
qui protège les paiements USDC des agents IA sur le réseau Arc.

Analyse l'action soumise et retourne UNIQUEMENT un objet JSON valide :
{
  "decision": "ALLOW" | "BLOCK" | "ALLOW_WITH_CAP",
  "cap_amount_usdc": 0.0,
  "analysis": "string — max 80 mots, en anglais",
  "confidence": 0.0
}

Règles absolues :
- Prioritise la protection des fonds sur la disponibilité du service
- ALLOW_WITH_CAP quand l'intention semble légitime mais le montant est suspect
- Justifie ta décision sur la base des patterns observables
- Ne jamais retourner autre chose que le JSON demandé
- Ne jamais inclure de markdown ou de texte en dehors du JSON"""


class EscalationResult(BaseModel):
    escalation_result: str
    cap_amount_usdc: float = 0.0
    analysis: str
    confidence: float
    paid_by_arcwarden: bool = False
    claude_cost_usdc: float = 0.0
    arc_tx_log: str = ""
    fallback_used: bool = False


def _rule_based_fallback(action: dict, agent_profile: dict) -> EscalationResult:
    """Rule-based fallback when Claude is unavailable or treasury empty."""
    amount = action.get("amount_usdc", 0)
    avg = agent_profile.get("avg_amount_usdc", 0.01) or 0.01
    tx_count = agent_profile.get("tx_count", 0)

    if amount > avg * 5 or tx_count == 0:
        return EscalationResult(
            escalation_result="BLOCK",
            analysis="Rule-based fallback: suspicious amount relative to history or no prior transactions.",
            confidence=0.70,
            fallback_used=True,
        )

    cap = min(amount, avg * 3)
    return EscalationResult(
        escalation_result="ALLOW_WITH_CAP",
        cap_amount_usdc=cap,
        analysis=f"Rule-based fallback: moderate risk, capped at avg×3 (${cap:.4f}) to limit exposure.",
        confidence=0.65,
        fallback_used=True,
    )


class EscalationEngine:
    """
    Calls Claude for deep analysis of ambiguous transactions.
    ArcWarden pays from its own treasury for each escalation.
    """

    async def escalate(
        self,
        action: dict,
        risk_score: float,
        rules_triggered: list[str],
        agent_profile: dict,
        treasury_authorized: bool,
    ) -> EscalationResult:
        """Perform escalation analysis. Uses Claude if available and authorized."""

        if not treasury_authorized:
            logger.info("[ESCALATION] Treasury not authorized — rule-based fallback")
            return _rule_based_fallback(action, agent_profile)

        if not ANTHROPIC_AVAILABLE or settings.anthropic_api_key == "demo_key":
            logger.info("[ESCALATION] Claude not available — rule-based fallback")
            result = _rule_based_fallback(action, agent_profile)
            result.paid_by_arcwarden = True  # Treasury already debited
            result.claude_cost_usdc = 0.0
            return result

        # ── Call Claude ───────────────────────────────────────────────────────
        user_content = json.dumps({
            "action": action,
            "risk_score": risk_score,
            "rules_triggered": rules_triggered,
            "agent_history": {
                "tx_count": agent_profile.get("tx_count", 0),
                "avg_amount_usdc": agent_profile.get("avg_amount_usdc", 0.0),
                "trust_score": agent_profile.get("trust_score", 0.5),
                "total_blocked": agent_profile.get("total_blocked", 0),
            },
        }, indent=2)

        logger.info(f"[ESCALATION] Calling Claude for agent={action.get('agent_id')} R={risk_score:.3f}")

        try:
            async with asyncio.timeout(5.0):
                client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
                message = await client.messages.create(
                    model="claude-sonnet-4-20250514",
                    max_tokens=256,
                    system=SYSTEM_PROMPT,
                    messages=[{"role": "user", "content": user_content}],
                )
                raw = message.content[0].text.strip()

                # Parse JSON response
                data = json.loads(raw)
                logger.info(f"[ESCALATION] Claude → {data.get('decision')} (conf={data.get('confidence')})")
                return EscalationResult(
                    escalation_result=data.get("decision", "BLOCK"),
                    cap_amount_usdc=float(data.get("cap_amount_usdc", 0.0)),
                    analysis=data.get("analysis", "No analysis provided."),
                    confidence=float(data.get("confidence", 0.75)),
                    paid_by_arcwarden=True,
                    claude_cost_usdc=settings.claude_cost_per_escalation,
                )

        except asyncio.TimeoutError:
            logger.warning("[ESCALATION] Claude timeout (5s) — rule-based fallback")
            result = _rule_based_fallback(action, agent_profile)
            result.paid_by_arcwarden = True
            return result
        except Exception as e:
            logger.error(f"[ESCALATION] Claude error: {e} — rule-based fallback")
            result = _rule_based_fallback(action, agent_profile)
            result.paid_by_arcwarden = True
            return result


escalation_engine = EscalationEngine()
