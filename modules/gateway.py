"""
ArcWarden v3.0 — Service Gateway
FastAPI + x402 middleware — all public endpoints
"""
import time
import json
import asyncio
from datetime import datetime, timezone
from typing import Optional
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse
from fastapi.responses import StreamingResponse
from loguru import logger

from config import settings
from modules.risk_engine import risk_engine, ActionInput
from modules.decision_engine import decision_engine, Decision
from modules.escalation import escalation_engine
from modules.treasury import treasury, TreasuryEmptyError
from agent.policy import AgentMode
from modules.memory import memory
from clients.arc_client import arc_client
from ecosystem.orchestrator import ecosystem_orchestrator
from modules.reporting import generate_demo_report
from modules.policy_brain import policy_brain


# ────────────────────────────────────────────────────────────────────────────────
# x402 Protected Paths
# ────────────────────────────────────────────────────────────────────────────────

PROTECTED_PATHS = {"/evaluate", "/escalate"}


# ────────────────────────────────────────────────────────────────────────────────
# Route Registration
# ────────────────────────────────────────────────────────────────────────────────

def register_routes(app: FastAPI):
    """Register all ArcWarden routes and middleware on the FastAPI app."""

    # ── x402 Payment Middleware ────────────────────────────────────────────────
    @app.middleware("http")
    async def x402_payment_middleware(request: Request, call_next):
        """
        Implements x402 Payment Required protocol.
        Protected endpoints require X-Payment header with Arc tx hash.
        """
        path = request.url.path

        if path in PROTECTED_PATHS:
            payment_header = request.headers.get("X-Payment")

            if not payment_header:
                # Return HTTP 402 with payment instructions
                wallet = settings.arcwarden_wallet_address
                price = settings.arcwarden_eval_price_usdc if path == "/evaluate" else settings.arcwarden_escalate_price_usdc
                price_micro = int(price * 1_000_000)  # Convert to micro-USDC

                return JSONResponse(
                    status_code=402,
                    content={
                        "x402Version": 1,
                        "error": "Payment required",
                        "accepts": [{
                            "scheme": "exact",
                            "network": "arc-testnet",
                            "maxAmountRequired": str(price_micro),
                            "resource": path,
                            "description": f"ArcWarden security evaluation — ${price} USDC",
                            "mimeType": "application/json",
                            "payTo": wallet,
                            "asset": "USDC",
                        }],
                    },
                )

            # Validate payment tx if not in demo mode
            if not settings.demo_mode:
                expected_amount = (
                    settings.arcwarden_eval_price_usdc
                    if path == "/evaluate"
                    else settings.arcwarden_escalate_price_usdc
                )
                valid = await arc_client.verify_payment(
                    payment_header,
                    expected_amount,
                    settings.arcwarden_wallet_address,
                )
                if not valid:
                    return JSONResponse(
                        status_code=402,
                        content={"error": "Invalid or unconfirmed payment", "tx_hash": payment_header},
                    )

        return await call_next(request)

    # ── Agent Card ─────────────────────────────────────────────────────────────
    @app.get("/.well-known/agent-card")
    async def agent_card():
        """Agent Card — discoverability endpoint for agent ecosystem."""
        try:
            mode = treasury.operating_mode.value
        except Exception:
            mode = "EMERGENCY"

        return {
            "name": "ArcWarden Security Oracle",
            "version": "3.0",
            "type": "security_agent",
            "description": "ArcWarden is not a firewall. It's an agent that gets paid to protect other agents.",
            "capabilities": ["risk_assessment", "fraud_detection", "escalation", "pattern_learning"],
            "pricing": {
                "evaluate": {"amount": str(settings.arcwarden_eval_price_usdc), "currency": "USDC"},
                "escalate": {"amount": str(settings.arcwarden_escalate_price_usdc), "currency": "USDC", "additional": True},
            },
            "wallet": settings.arcwarden_wallet_address,
            "network": "arc-testnet",
            "payment_protocol": "x402",
            "operating_mode": mode,
            "sla": {
                "latency_p99_ms": 100,
                "finality_seconds": 1,
                "uptime_percent": 99.9,
            },
        }

    # ── Health ─────────────────────────────────────────────────────────────────
    @app.get("/health")
    async def health():
        """Health check — status, mode, uptime."""
        try:
            mode = treasury.operating_mode.value
        except Exception:
            mode = "EMERGENCY"
        return {
            "status": "ok",
            "version": "3.0.0",
            "mode": mode,
            "demo_mode": settings.demo_mode,
            "arc_runtime_mode": "demo" if arc_client.demo_mode else "real",
            "arc_connected": bool(arc_client._w3 is not None) if hasattr(arc_client, "_w3") else False,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    # ── Treasury ───────────────────────────────────────────────────────────────
    @app.get("/treasury")
    async def get_treasury():
        """Real-time P&L and economic state of ArcWarden."""
        return treasury.get_state()

    # ── Stats ──────────────────────────────────────────────────────────────────
    @app.get("/stats")
    async def get_stats():
        """Decision statistics and MemoClaw pattern summary."""
        stats = await memory.get_stats()
        patterns = await memory.get_top_patterns(5)
        agents = await memory.get_all_agents()
        allow_threshold, block_threshold = await policy_brain.get_thresholds()
        latest_policy = await memory.get_latest_policy_update()
        return {
            "decisions": stats,
            "top_patterns": patterns,
            "agents_tracked": len(agents),
            "treasury": treasury.get_state(),
            "policy": {
                "allow_threshold": allow_threshold,
                "block_threshold": block_threshold,
                "latest_update": latest_policy,
            },
        }

    @app.get("/ecosystem/status")
    async def ecosystem_status():
        """Return runtime status for all autonomous ecosystem agents."""
        return ecosystem_orchestrator.get_status()

    # ── Evaluate (main pipeline) ──────────────────────────────────────────────
    @app.post("/evaluate")
    async def evaluate(request: Request):
        """
        Main security evaluation pipeline.
        Requires X-Payment header (x402) with Arc tx hash → $0.001 USDC.
        """
        t_start = time.perf_counter()

        # Parse body
        body = await request.json()
        action = ActionInput(**body)

        # Check ArcWarden treasury health
        try:
            mode = treasury.operating_mode
        except TreasuryEmptyError:
            raise HTTPException(status_code=503, detail="ArcWarden treasury empty — service temporarily unavailable")

        # Record revenue
        await treasury.record_revenue(settings.arcwarden_eval_price_usdc, "eval_fee")

        # Ensure agent exists in memory
        await memory.ensure_agent(action.agent_id)

        # Get agent profile from MemoClaw
        agent_profile = await memory.get_agent(action.agent_id)

        # Check known attack patterns
        pattern_extra = await memory.check_pattern(action.action_type, action.destination, action.amount_usdc)

        # Compute risk score
        risk = await risk_engine.score(action, agent_profile, pattern_extra)

        # Determine if escalation is available
        escalation_available = treasury.should_escalate(risk.risk_score)

        # Compute decision
        decision_out = await decision_engine.decide(
            agent_id=action.agent_id,
            action_type=action.action_type,
            amount_usdc=action.amount_usdc,
            destination=action.destination,
            risk=risk,
            arcwarden_mode=mode,
            escalation_available=escalation_available,
            agent_profile=agent_profile,
        )

        # Pay Arc fee for onchain log
        await treasury.pay_arc_fee()

        # Update MemoClaw
        dec = decision_out.decision
        if dec == "ALLOW":
            await memory.update_agent_allow(action.agent_id, action.amount_usdc)
            if risk.risk_score >= 0.65:
                await memory.penalize_risky_allow(action.agent_id, action.amount_usdc)
        elif dec == "BLOCK":
            await memory.update_agent_block(action.agent_id)
            await memory.record_attack_pattern(action.action_type, action.destination, action.amount_usdc)
            dest_pfx = action.destination[:8] if action.destination else "0x000000"
            amt_range = "high" if action.amount_usdc > 1.0 else "low"
            pattern_id = memory._make_pattern_id(action.action_type, dest_pfx, amt_range)
            await memory.log_attack(pattern_id, action.agent_id, action.amount_usdc)

        # Episodic memory for self-critique loop
        outcome_label = "expected"
        if dec == "ALLOW" and risk.risk_score >= 0.65:
            outcome_label = "risky_allow"
        elif dec == "BLOCK" and risk.risk_score < 0.35:
            outcome_label = "safe_block"
        await memory.log_episode(
            agent_id=action.agent_id,
            action_type=action.action_type,
            decision=dec,
            risk_score=risk.risk_score,
            policy_source=decision_out.policy_source,
            outcome_label=outcome_label,
            notes=decision_out.reason[:180],
        )

        # Log decision in MemoClaw
        await memory.log_decision(
            agent_id=action.agent_id,
            action_type=action.action_type,
            amount_usdc=action.amount_usdc,
            destination=action.destination,
            action_hash=decision_out.action_hash,
            decision=dec,
            risk_score=risk.risk_score,
            confidence=risk.confidence,
            rules_triggered=risk.rules_triggered,
            arc_tx_hash=decision_out.arc_tx_log,
            arcwarden_mode=mode.value,
            processing_time_ms=decision_out.processing_time_ms,
        )

        return decision_out.model_dump()

    # ── Escalate (Claude deep analysis) ───────────────────────────────────────
    @app.post("/escalate")
    async def escalate_endpoint(request: Request):
        """
        Deep analysis endpoint — Claude API.
        Requires additional $0.003 USDC payment. ArcWarden pays Claude from its treasury.
        """
        body = await request.json()
        action = ActionInput(**body)

        await treasury.record_revenue(settings.arcwarden_escalate_price_usdc, "escalation_fee")
        await memory.ensure_agent(action.agent_id)
        agent_profile = await memory.get_agent(action.agent_id)
        pattern_extra = await memory.check_pattern(action.action_type, action.destination, action.amount_usdc)
        risk = await risk_engine.score(action, agent_profile, pattern_extra)

        # Treasury authorizes Claude payment
        treasury_ok = await treasury.pay_for_escalation()

        result = await escalation_engine.escalate(
            action=body,
            risk_score=risk.risk_score,
            rules_triggered=risk.rules_triggered,
            agent_profile=agent_profile,
            treasury_authorized=treasury_ok,
        )

        # Log as ESCALATE decision
        arc_tx = await arc_client.log_decision_onchain(action.agent_id[:8], "ESCALATE", risk.risk_score)
        result.arc_tx_log = arc_tx

        try:
            esc_mode = treasury.operating_mode.value
        except Exception:
            esc_mode = "EMERGENCY"

        await memory.log_decision(
            agent_id=action.agent_id,
            action_type=action.action_type,
            amount_usdc=action.amount_usdc,
            destination=action.destination,
            action_hash=action.agent_id[:16],
            decision="ESCALATE",
            risk_score=risk.risk_score,
            confidence=risk.confidence,
            rules_triggered=risk.rules_triggered,
            arc_tx_hash=arc_tx,
            arcwarden_mode=esc_mode,
            processing_time_ms=0,
        )

        return result.model_dump()

    # ── Simulate ──────────────────────────────────────────────────────────────
    @app.post("/simulate")
    async def simulate():
        """Ensure autonomous ecosystem is running."""
        await ecosystem_orchestrator.start()
        return {"status": "ecosystem_running", "agents": 4}

    @app.get("/demo/report")
    async def demo_report():
        """Generate submission-grade demo report JSON and persist it to disk."""
        return await generate_demo_report()

    @app.get("/demo/live")
    async def demo_live():
        """Server-sent events stream for premium demo UI."""

        async def event_generator():
            while True:
                stats = await memory.get_stats()
                patterns = await memory.get_top_patterns(5)
                agents = await memory.get_all_agents()
                allow_threshold, block_threshold = await policy_brain.get_thresholds()
                latest_policy = await memory.get_latest_policy_update()
                payload = {
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "treasury": treasury.get_state(),
                    "decisions": stats,
                    "top_patterns": patterns,
                    "agents_tracked": len(agents),
                    "ecosystem": ecosystem_orchestrator.get_status(),
                    "policy": {
                        "allow_threshold": allow_threshold,
                        "block_threshold": block_threshold,
                        "latest_update": latest_policy,
                    },
                }
                yield f"data: {json.dumps(payload)}\n\n"
                await asyncio.sleep(2)

        headers = {
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        }
        return StreamingResponse(event_generator(), media_type="text/event-stream", headers=headers)