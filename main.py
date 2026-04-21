"""
ArcWarden v3.0 — Main Entry Point
FastAPI lifespan: DB init → Treasury sync → Agent loop → Serve

Run with:
    uvicorn main:app --reload --port 8000
"""
import asyncio
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger

from config import settings
from modules.memory import memory
from modules.treasury import treasury
from clients.integrations import arc_client
from agent.loop import agent
from ecosystem.orchestrator import ecosystem_orchestrator
from modules.ai_engines import policy_brain


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup + Shutdown lifecycle."""
    logger.info("=" * 60)
    logger.info("  🛡️  ArcWarden v3.0 — Autonomous Security Oracle")
    logger.info("  Hackathon: Agentic Economy on ARC · lablab.ai")
    logger.info("=" * 60)

    # ── Initialize subsystems ─────────────────────────────────────────────────
    await memory.initialize()
    logger.info("[MAIN] MemoClaw initialized")
    await policy_brain.initialize()
    logger.info("[MAIN] PolicyBrain initialized")

    treasury.set_db(memory)

    # Robust treasury sync — handle Circle API failures gracefully
    try:
        await treasury.sync_from_circle()
        mode = treasury.operating_mode
        logger.info(f"[MAIN] Treasury ready — balance=${treasury.balance:.4f} mode={mode.value}")
    except Exception as e:
        logger.warning(f"[MAIN] Treasury sync failed ({e}) — using local state")
        logger.info(f"[MAIN] Treasury ready — balance=${treasury.balance:.4f} mode=DEGRADED")

    # Robust Arc client init — handle RPC failures gracefully
    try:
        await arc_client.initialize()
        logger.info(f"[MAIN] Arc client ready — demo={settings.demo_mode}")
    except Exception as e:
        logger.warning(f"[MAIN] Arc client init failed ({e}) — demo mode active")

    # ── Start autonomous agent loop ───────────────────────────────────────────
    await agent.start()
    logger.info("[MAIN] Agent core running")
    # Ecosystem orchestrator represents the external simulated actors.
    # It must NOT be started on boot, but left to the "Deploy Live Agent" button
    app.state.ecosystem_orchestrator = ecosystem_orchestrator
    logger.info("[MAIN] Ecosystem orchestrator registered (awaiting /simulate caller)")

    logger.info("[MAIN] 🟢 ArcWarden ready → http://localhost:8000")
    logger.info("[MAIN] 📊 Dashboard → run: streamlit run dashboard/app.py")
    logger.info("[MAIN] 🚀 Docs → http://localhost:8000/docs")

    yield  # ── App serves requests here ──────────────────────────────────────

    # ── Shutdown ──────────────────────────────────────────────────────────────
    await agent.stop()
    await ecosystem_orchestrator.stop()
    await memory.close()
    logger.info("[MAIN] ArcWarden shutdown complete")


# ── Build the FastAPI app ─────────────────────────────────────────────────────
app = FastAPI(
    title="ArcWarden Security Oracle",
    description="Autonomous security agent for the Arc agentic economy",
    version="3.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Import and register routes from gateway ───────────────────────────────────
from modules.gateway import register_routes
register_routes(app)