import json
from datetime import datetime, timezone
from pathlib import Path

from config import settings
from modules.memory import memory
from modules.treasury import treasury
from ecosystem.orchestrator import ecosystem_orchestrator


async def generate_demo_report() -> dict:
    decisions = await memory.get_recent_decisions(limit=5000)
    decision_total = len(decisions)
    simulated_tx = [
        d for d in decisions
        if str(d.get("arc_tx_hash", "")).startswith("0xSIM_")
    ]
    confirmed_onchain = [
        d for d in decisions
        if str(d.get("arc_tx_hash", "")).startswith("0x")
        and not str(d.get("arc_tx_hash", "")).startswith("0xSIM_")
        and not str(d.get("arc_tx_hash", "")).startswith("0xERROR_")
    ]
    treasury_state = treasury.get_state()
    protected_usdc = float((await memory.get_stats()).get("usdc_saved", 0.0))
    security_cost = float(treasury_state.get("total_spent", 0.0))
    roi = (protected_usdc / security_cost) if security_cost > 0 else 0.0

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "demo_mode": settings.demo_mode,
        "track_alignment": [
            "agent-to-agent-payment-loop",
            "per-api-monetization-engine",
        ],
        "pricing": {
            "evaluate_usdc": settings.arcwarden_eval_price_usdc,
            "escalate_usdc": settings.arcwarden_escalate_price_usdc,
            "price_constraint_ok": settings.arcwarden_eval_price_usdc <= 0.01,
        },
        "onchain_proof": {
            "decision_total": decision_total,
            "simulated_tx_count": len(simulated_tx),
            "confirmed_onchain_tx_count": len(confirmed_onchain),
            "valid_tx_count": len(confirmed_onchain),
            "target_50_met": len(confirmed_onchain) >= 50,
            "recent_tx_hashes": [d.get("arc_tx_hash", "") for d in confirmed_onchain[-50:]],
        },
        "economics": {
            "treasury": treasury_state,
            "protected_usdc": protected_usdc,
            "security_cost_usdc": security_cost,
            "roi_protected_over_cost": roi,
        },
        "ecosystem": ecosystem_orchestrator.get_status(),
        "margin_story": {
            "arc_fee_assumption_usdc": 0.000003,
            "ethereum_fee_example_usdc": 0.5,
            "polygon_fee_example_usdc": 0.01,
            "why_arc": "Sub-cent pricing breaks on traditional gas; Arc keeps fee << service price.",
        },
    }

    out_path = Path(settings.demo_report_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report

