# 🛡️ ArcWarden v3.0 — Autonomous Security Oracle

> *"ArcWarden is not a firewall. It's an agent that gets paid to protect other agents."*

**Hackathon:** Agentic Economy on ARC · lablab.ai · April 20–25, 2026
**Track:** Best Trustless AI Agent + Agentic Payment Loop
**Author:** Eric Warma · Solo builder

---

## What is ArcWarden?

ArcWarden is an **autonomous economic agent** that sells security services to other agents in the Arc ecosystem. It:

- **Receives** USDC payments from client agents via the x402 protocol
- **Evaluates** every transaction request using a numpy-based Risk Engine
- **Decides** ALLOW / BLOCK / ESCALATE in < 100ms
- **Pays** Claude API for deep analysis of ambiguous cases — from its own treasury
- **Logs** every decision immutably on Arc L1 testnet
- **Learns** via MemoClaw — reducing latency on known attack patterns
- **Adapts** its own behavior based on treasury health (NORMAL / DEGRADED / EMERGENCY)

**The loop is entirely closed. Zero human intervention.**

## Reality Matrix (Important)

- **DEMO_MODE=true**
  - x402 flow, decisions, memory updates, and agent loops run end-to-end.
  - Arc tx hashes are marked `0xSIM_...` and counted as simulated only.
- **DEMO_MODE=false**
  - Payment validation and decision logs rely on real Arc/Circle integrations.
  - `/demo/report` uses `confirmed_onchain_tx_count` for compliance proof.

ArcWarden intentionally reports simulation vs confirmed onchain separately.

---

## 🚀 Quick Start

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure environment

```bash
cp .env.example .env
# Edit .env with your API keys (or leave defaults for DEMO_MODE=true)
```

### 3. Start ArcWarden

```bash
uvicorn main:app --reload --port 8000
```

### 4. Launch Command Center UI (new terminal)

```bash
cd demo-ui
npm run dev
```

### 5. Run Simulation (70+ transactions)

```bash
# Triggers the 4 autonomous agents loop
curl -X POST http://localhost:8000/simulate
```

### 6. One-click demo startup (Windows PowerShell)

```powershell
.\scripts\start_demo.ps1
```

---

## 🔥 Beast Mode Checklist

Use real keys/funds and verify compliance before submission:

```bash
venv\Scripts\python scripts/check_beast_ready.py
```

Expected target:
- `DEMO_MODE=false`
- `/health` returns `demo_mode=false`
- `/demo/report` returns `onchain_proof.confirmed_onchain_tx_count >= 50`
- `/stats` shows non-zero `block`, `escalate`, and `patterns_learned`

### Security Probe Harness (demo mode)

Run automated probes for safe/suspicious/obvious-attack cases:

```bash
venv\Scripts\python scripts/security_probe_harness.py
```

### Minimal Security Regression Tests

```bash
venv\Scripts\python -m unittest tests.test_security_minimal
```

## 🔑 Environment Variables

| Variable | Default | Description |
|---|---|---|
| `CIRCLE_API_KEY` | `demo_key` | Circle Developer Console API key |
| `ARCWARDEN_WALLET_ID` | `demo_wallet_id` | Circle DCW wallet ID |
| `ARCWARDEN_WALLET_ADDRESS` | (demo) | Arc testnet wallet address |
| `ARC_RPC_URL` | Arc testnet RPC | Arc L1 EVM endpoint |
| `ARC_CHAIN_ID` | `1234` | Arc testnet chain ID |
| `ANTHROPIC_API_KEY` | `demo_key` | Claude API key for escalation |
| `DEMO_MODE` | `true` | Run without real blockchain/Circle |
| `INITIAL_BALANCE_USDC` | `0.60` | Starting treasury balance |

> **Demo Mode** (`DEMO_MODE=true`): All Circle transactions and Arc blockchain writes are simulated. The full pipeline runs without any real API keys.

---

## 📡 API Endpoints

| Endpoint | Method | Auth | Description |
|---|---|---|---|
| `/.well-known/agent-card` | GET | Free | Agent discoverability |
| `/health` | GET | Free | Status + mode + version |
| `/treasury` | GET | Free | Real-time P&L |
| `/stats` | GET | Free | Decision counts + patterns |
| `/evaluate` | POST | x402 $0.001 | Main security pipeline |
| `/escalate` | POST | x402 $0.003 | Claude deep analysis |
| `/simulate` | POST | Free | Launch 10-agent demo |
| `/demo/live` | GET | Free | SSE live mission-control stream |
| `/demo/report` | GET | Free | Submission-grade compliance/economics report |
| `/docs` | GET | Free | OpenAPI documentation |

### Example: Evaluate an action

```bash
curl -X POST http://localhost:8000/evaluate \
  -H "Content-Type: application/json" \
  -H "X-Payment: 0xdemo_tx_hash" \
  -d '{
    "agent_id": "my_agent",
    "action_type": "transfer",
    "amount_usdc": 5.00,
    "destination": "0xabc123...",
    "context": {"frequency_last_minute": 3}
  }'
```

### Response

```json
{
  "decision": "ESCALATE",
  "risk_score": 0.420,
  "confidence": 0.850,
  "reason": "Score 0.42 — amount_5.00_vs_avg_0.080_mod, unknown_destination.",
  "action_hash": "a1b2c3d4e5f6a7b8",
  "arc_tx_log": "0x9f3a2c1d...",
  "arcwarden_mode": "NORMAL",
  "escalation_available": true,
  "escalation_cost_usdc": 0.003,
  "processing_time_ms": 34,
  "timestamp": "2026-04-23T14:32:01.847Z"
}
```

---

## 🏗️ Architecture

```
arcwarden/
├── main.py                   # FastAPI lifespan entry point
├── config.py                 # Pydantic Settings
├── agent/loop.py             # Autonomous 100ms agent loop & policy
├── modules/
│   ├── gateway.py            # FastAPI + x402 middleware + endpoints + reporting
│   ├── security_engine.py    # numpy risk scoring & ALLOW/BLOCK/ESCALATE logic
│   ├── ai_engines.py         # Claude API, policy critique & CrewAI fallbacks
│   ├── treasury.py           # Circle DCW + P&L + mode management
│   └── memory.py             # MemoClaw aiosqlite
├── clients/
│   └── integrations.py       # web3.py Arc + Circle REST wrappers
├── ecosystem/
│   ├── orchestrator.py       # multi-agent simulation run environment
│   ├── agents.py             # Payer, attacker & learner agent profiles
│   └── wallet_factory.py     # Circle Developer Wallets creation
├── demo-ui/app/page.tsx      # Next.js Command Center (Premium Dashboard)
└── db/schema.sql             # SQLite 5-table schema
```

---

## 💡 Risk Engine

```
R = clip( dot([0.40, 0.30, 0.30], [A, C, H]) , 0.0, 1.0 )

A = Action score   — amount anomaly, destination, blacklist
C = Context score  — frequency, MemoClaw patterns
H = History score  — trust score, transaction count

R < 0.35   → ALLOW    ✅
0.35–0.65  → ESCALATE ⚠️ (Claude analysis)
R ≥ 0.65   → BLOCK    🚨
```

---

## 💳 Economics (Margin Story)

| Service | Revenue | Cost | Margin |
|---|---|---|---|
| ALLOW / BLOCK (80%) | $0.001 | $0.000003 (Arc fee) | **99.7%** |
| ESCALATE with Claude (20%) | $0.004 | $0.0006 + $0.000003 | **84.9%** |

**Why only Arc makes this viable:**
- Ethereum mainnet: $0.50–$5.00 fee = 500–5000× the service price ❌
- Polygon: $0.01–$0.05 fee = 10–50× ❌
- **Arc L1: ~$0.000003 fee = 0.3% of service price ✅**

Arc's sub-second finality + native USDC gas + predictable fees make ArcWarden economically possible.

---

## 🎬 Demo Script (5 minutes)

1. **Start ArcWarden** → `/health` shows `mode=NORMAL`
2. **Open dashboard** → balance=$0.60, tx=0
3. **Click "Launch Simulation"** → 10 agents fire 70+ transactions
4. Watch live:
   - alice/bob/carol/dave/eve → **ALLOW** ✅
   - frank (burst) + grace (anomaly) → **ESCALATE** ⚠️ (Claude pays)
   - hacker ($45 to unknown) → **BLOCK** 🚨
   - ivan (copies hacker) → **BLOCK faster** via MemoClaw ⚡
   - judy (normal → attacker) → shows trust_score collapse
5. **Final P&L**: Revenue > Expenses → ArcWarden is profitable ✅

---

## 🛠️ Stack

FastAPI · Uvicorn · Pydantic v2 · asyncio · numpy · aiosqlite · SQLite ·
web3.py · httpx · Circle DCW API · x402 · Anthropic Claude · Streamlit · Plotly · Loguru · Faker

---

## 📝 Circle Product Feedback

**Products used:** Arc Testnet · Circle Developer-Controlled Wallets · USDC · x402

ArcWarden uses Circle DCW as its autonomous treasury — receiving and sending USDC without human intervention. Arc's sub-second finality is essential for a real-time security oracle. x402 enables machine-to-machine payment gating that is fundamental to the architecture.

**Feedback:** A `waitForTransaction()` helper in the SDK and agent-to-agent payment examples would significantly accelerate development of autonomous economic agents.

---

*ArcWarden v3.0 · MIT License · Eric Warma · Hackathon: Agentic Economy on ARC*
