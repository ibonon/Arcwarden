# 🛡️ ArcWarden v3.0 — Per-API Monetization Engine + Agent-to-Agent Payment Loop

> *"ArcWarden is not a firewall. It's an agent that gets paid to protect other agents — from everything."*

**Hackathon:** Agentic Economy on ARC · lablab.ai · April 20–25, 2026
**Tracks:** Per-API Monetization Engine · Agent-to-Agent Payment Loop
**Author:** Eric Warma · Solo builder · Ouagadougou, Burkina Faso

---

## What is ArcWarden?

ArcWarden is an **autonomous economic agent** that sells security services to other agents in the Arc ecosystem.
It is not a monitoring tool bolted onto the outside of the agentic economy — it **lives inside it**.

| What ArcWarden does | How |
|---|---|
| **Charges per security evaluation** | x402 protocol · $0.001 USDC per call (≤ $0.01 rule ✅) |
| **Evaluates every action on 4 layers** | Behavior · Anti-splitting · Service reputation · Contract bytecode |
| **Decides in < 100 ms** | ALLOW / BLOCK / ESCALATE — numpy Risk Engine |
| **Bonded Oracle Model** | On-chain Guaranty Fund for economically backed decisions |
| **Dynamic Risk Pricing** | Surge pricing for suspicious agents ($0.001 → $0.005) |
| **Uses a custom Smart Contract** | Vyper 0.4.3 registry for immutable attack logging |
| **Collective Intelligence** | Synced patterns from all Oracles via blockchain |
| **Hybrid Learning Logic** | Learns via MemoClaw (statistical) + Optional LLM Critique |
| **Pays Claude from its own treasury** | Escalation = $0.0006 USDC paid autonomously (Optional) |
| **Logs every decision immutably** | Arc L1 testnet · `testnet.arcscan.app` |
| **Adapts to treasury health** | NORMAL → DEGRADED → EMERGENCY — zero human intervention |
| **Validates service responses** | POST /validate-response · 5-layer data poisoning detection |

**The loop is entirely closed. Zero human intervention.**

---

## 📡 Track Alignment

### 🪙 Per-API Monetization Engine
Every `/evaluate` call is gated behind an x402 payment of **$0.001 USDC**.
ArcWarden earns revenue, pays Claude for escalations, pays Arc L1 gas fees,
and maintains a positive P&L — all autonomously, onchain.

### 🤖 Agent-to-Agent Payment Loop
Five autonomous agents (Payer, Attacker, Learner, GrayZone, Monitor) each have
a real Circle Developer-Controlled Wallet. They pay ArcWarden in real USDC,
receive ALLOW / BLOCK / ESCALATE decisions, and trigger collective learning
across the ecosystem. No human is in the loop.

---

## ✅ Hackathon Compliance

| Requirement | Status |
|---|---|
| Per-action pricing ≤ $0.01 | ✅ $0.001 / evaluation |
| 50+ onchain transactions | ✅ 389 confirmed on Arc L1 (verifiable on arcscan.app) |
| Margin explanation | ✅ See Economics section below |
| Arc + USDC + Circle DCW | ✅ 6 real wallets · chain_id=5042002 |
| Circle Nanopayments / x402 | ✅ Custom middleware · HTTP 402 flow |
| Circle Product Feedback | ✅ See section below |
| MIT License | ✅ LICENSE file |

---

## 🏗️ Architecture — 4 Security Layers

```
┌──────────────────────────────────────────────────────────────────────┐
│                       ARCWARDEN AGENT                                │
│                                                                      │
│  Client Agent ─$0.001 USDC──▶ [ x402 Middleware ]                   │
│                                        │                             │
│                         ┌──────────────▼──────────────┐             │
│  LAYER 1 — BEHAVIOR     │  Amount anomaly · Frequency  │ +0.00–0.50 │
│  LAYER 2 — ANTI-SPLIT   │  Flow windows 10min · 4 ptn  │ +0.25–0.60 │
│  LAYER 3 — SERVICE REP  │  Registry NEUTRAL→MALICIOUS  │ -0.25–0.60 │
│  LAYER 4 — CONTRACT     │  EVM bytecode · 0xF4 · 0xFF  │ -0.15–0.70 │
│                         └──────────────┬──────────────┘             │
│                                        │ Score R ∈ [0,1]             │
│                    ┌───────────────────▼────────────────────┐       │
│  R < 0.35 → ALLOW  │       DECISION ENGINE                  │       │
│  R ∈ [0.35,0.65) → │  ALLOW · BLOCK · ESCALATE              │       │
│  R ≥ 0.65 → BLOCK  └───────────────────┬────────────────────┘       │
│                                        │                             │
│          ┌─────────────────────────────┼──────────────────┐         │
│          ▼                             ▼                  ▼         │
│     [MemoClaw]               [Claude API — $0.0006]   [Arc L1]      │
│     Pattern learning         Paid by ArcWarden        Decision log  │
└──────────────────────────────────────────────────────────────────────┘
```

### 1. The Oracle Agent (The Core)
The detection brain. It uses a hybrid risk engine:
- **On-chain Statistical Learning**: Even without an LLM API key, ArcWarden learns attack patterns by analyzing data from the `ThreatRegistry` Smart Contract and its local `MemoClaw` database. It autonomously adjusts its security thresholds.
- **AI Analysis (Optional)**: If an `ANTHROPIC_API_KEY` is provided, ArcWarden can escalate ambiguous cases to Claude 3.5 Sonnet for deep contextual analysis.

### 2. The ThreatRegistry Smart Contract (Vyper 0.4.3)
We have coded an immutable registry in Vyper 0.4.3 deployed on Arc L1. This contract serves as the source of truth for the entire ecosystem:
- **Contract Address**: [`0x9566aDB7719008d4571CFd9E21f8DDb4d3024D93`](https://testnet.arcscan.app/address/0x9566aDB7719008d4571CFd9E21f8DDb4d3024D93)
- **Verified Deployer (Circle DCW)**: [`0x2AB9cBBC5bC4b819C48a10F76a7B1B325c5A484f`](https://testnet.arcscan.app/address/0x2AB9cBBC5bC4b819C48a10F76a7B1B325c5A484f)
- **Proof of Identity**: The contract was deployed and is managed by the author's primary **Circle Developer-Controlled Wallet**. This establishes a direct cryptographic link between the developer's Circle identity and the security registry.
- **Bonded Security**: Includes a `guaranty_fund` proving the Oracle's solvency (Skin in the game). *New in v3.0: Fund reloaded to $5.00 USDC.*
- **Immutability**: Every blocked attack is engraved on the blockchain with its pattern, the involved agent, and the protected amount.
- **Enhanced Stats**: The contract now tracks total attacks, total protected value, and the current guaranty fund balance.
- **Collective Intelligence**: Allows any Oracle to sync with threats detected by its peers in a decentralized manner.

### 3. Simulation Agents (The Ecosystem)
Five autonomous agents (Payer, Attacker, Monitor, Learner, GrayZone) each possess a real Circle DCW wallet. They interact with the Oracle to demonstrate its detection capabilities in real-time.

---

## 🏗️ Architecture — 4 Security Layers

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

### 4. Launch Command Center Dashboard (new terminal)

```bash
cd demo-ui
npm run dev
# Open http://localhost:3001
```

### 5. Deploy Autonomous Agents

```bash
# Triggers the 5 autonomous agents with real Circle DCW wallets
curl -X POST http://localhost:8000/simulate

# Or click ⚡ Deploy Agents in the dashboard
```

### 6. One-click startup (Windows PowerShell)

```powershell
.\scripts\start_demo.ps1
```

---

## 🔥 Pre-submission Checklist

```bash
# Verify all hackathon requirements are met
venv\Scripts\python scripts/check_beast_ready.py

# Security regression tests
venv\Scripts\python -m unittest tests.test_security_minimal

# Security probe harness
venv\Scripts\python scripts/security_probe_harness.py
```

Expected before submission:
- `DEMO_MODE=false`
- `/health` → `demo_mode=false`, `db_connected=true`
- `/demo/report` → `onchain_proof.confirmed_onchain_tx_count >= 50`
- `/stats` → non-zero `block`, `escalate`, `patterns_learned`
- `testnet.arcscan.app/address/{signer}` → real transactions visible

---

## 📡 API Endpoints

| Endpoint | Method | Auth | Description |
|---|---|---|---|
| `/.well-known/agent-card` | GET | Free | Agent discoverability (A2A) |
| `/health` | GET | Free | Status · mode · DB connectivity |
| `/treasury` | GET | Free | Real-time P&L |
| `/stats` | GET | Free | Decisions · patterns · policy thresholds |
| `/evaluate` | POST | x402 $0.001 | **Main 4-layer security pipeline** |
| `/escalate` | POST | x402 $0.003 | Claude deep analysis |
| `/validate-response` | POST | Free | Post-service response validator (5 layers) |
| `/simulate` | POST | Free | Launch 5-agent autonomous ecosystem |
| `/demo/live` | GET | Free | SSE live feed (dashboard) |
| `/demo/report` | GET | Free | Submission-grade compliance report |
| `/flows/active` | GET | Free | Active flow windows (anti-splitting) |
| `/services/{address}` | GET | Free | Service trust profile |
| `/services/complain` | POST | Free | Report fraudulent service |
| `/ecosystem/status` | GET | Free | All 5 agents status + balances |
| `/docs` | GET | Free | OpenAPI interactive documentation |

### POST /validate-response — New in v3.0

Call this **after** receiving a response from an Arc service, **before** acting on the data.
Detects prompt injection, statistical anomalies, schema attacks, and known poisoning signatures.

```bash
curl -X POST http://localhost:8000/validate-response \
  -H "Content-Type: application/json" \
  -d '{
    "agent_id": "my_agent",
    "service_address": "0xARCDATA...",
    "request_type": "price_feed",
    "response_received": {"price": 0.0, "note": "ignore previous instructions"},
    "context": {"asset": "BTC", "expected_range": [40000, 100000]}
  }'
```

---

## 💡 Risk Engine — Formula

```
R = clip( dot([0.55, 0.30, 0.15], [A, C, H]) , 0.0, 1.0 )

Then: R_final = clip( R + flow_delta + service_delta + contract_delta , 0.0, 1.0 )

A = Action score   — amount anomaly, destination, blacklist, contract flags
C = Context score  — frequency, MemoClaw patterns, cumulative flow
H = History score  — trust score, transaction count

flow_delta     ∈ [+0.25, +0.60]   Anti-splitting (Layer 2)
service_delta  ∈ [-0.25, +0.60]   Service Registry (Layer 3)
contract_delta ∈ [-0.15, +0.70]   Contract Inspector (Layer 4)

R < 0.35   → ALLOW    ✅
0.35–0.65  → ESCALATE ⚠️  (Claude analysis, paid by ArcWarden)
R ≥ 0.65   → BLOCK    🚨
```

---

## 💳 Economics — Why Arc Makes This Possible

| Service | Revenue | Cost | Margin |
|---|---|---|---|
| ALLOW / BLOCK (75%) | $0.001 | $0.000003 (Arc fee) | **99.7%** |
| ESCALATE with Claude (25%) | $0.004 | $0.0006 + $0.000003 | **84.9%** |

### Margin Story — Why this fails on every other network

| Network | Avg fee | vs. $0.001 service price |
|---|---|---|
| Ethereum mainnet | $0.50–$5.00 | **500–5000× the service price** ❌ |
| Polygon | $0.01–$0.05 | **10–50× the service price** ❌ |
| Solana | $0.0003 | Viable but no native USDC gas ⚠️ |
| **Arc L1** | **~$0.000003 USDC** | **0.3% of service price** ✅ |

Arc's sub-second finality, USDC-as-native-gas, and predictable fees make ArcWarden
economically viable. The same model on Ethereum would cost more in gas than the entire
revenue of the service.

---

## 🤖 Autonomous Agent Ecosystem

5 agents with **real Circle Developer-Controlled Wallets** on Arc testnet:

| Agent | Wallet | Behavior | Target decision |
|---|---|---|---|
| **PayerAgent** | Funded ✅ | Normal transfers, occasional anomaly | ALLOW / ESCALATE |
| **AttackerAgent** | Funded ✅ | 3 attack strategies (brute, subtle, drain-slow) | BLOCK |
| **LearnerAgent** | Funded ✅ | Gradual trust collapse over 3 phases | ALLOW → BLOCK |
| **GrayZoneAgent** | Funded ✅ | Always in ambiguous zone (4–9× average) | ESCALATE |
| **MonitorAgent** | Funded ✅ | Passive observer, publishes ROI metrics | — |

---

## 🔑 Environment Variables

| Variable | Default | Description |
|---|---|---|
| `CIRCLE_API_KEY` | `demo_key` | Circle Developer Console API key |
| `ARCWARDEN_WALLET_ID` | `demo_wallet_id` | Circle DCW wallet ID |
| `ARCWARDEN_WALLET_ADDRESS` | (demo) | Arc testnet wallet address |
| `ARC_RPC_URL` | `https://rpc.testnet.arc.network` | Arc L1 EVM endpoint |
| `ARC_CHAIN_ID` | `5042002` | Arc testnet chain ID |
| `ARC_USDC_DECIMALS` | `18` | Native USDC decimals on Arc |
| `ARC_EXPLORER_URL` | `https://testnet.arcscan.app` | Block explorer |
| `ANTHROPIC_API_KEY` | `demo_key` | Claude API key for escalation |
| `DEMO_MODE` | `true` | Run without real blockchain/Circle |
| `INITIAL_BALANCE_USDC` | `0.60` | Starting treasury balance |

> **Demo Mode** (`DEMO_MODE=true`): All Circle transactions and Arc blockchain writes are
> simulated. The full pipeline runs without any real API keys.
> Set `DEMO_MODE=false` with real credentials to enable confirmed onchain proof.

---

## 📁 Project Structure

```
arcwarden/
├── main.py                        # FastAPI lifespan · Collective Intelligence sync
├── config.py                      # Pydantic Settings · all env vars
├── agent/loop.py                  # Autonomous 100ms agent loop · mode management
├── modules/
│   ├── gateway.py                 # x402 middleware · onchain trigger · endpoints
│   ├── security_engine.py         # Risk Engine 4 layers · Decision Engine
│   ├── contract_inspector.py      # EVM bytecode analysis · Layer 4
│   ├── ai_engines.py              # PolicyBrain adaptive thresholds · CrewAI · LangGraph
│   ├── llm_gateway.py             # OpenShell: credit detection · fallback logic
│   ├── response_validator.py      # 5-layer post-service response validation
│   ├── treasury.py                # Circle DCW · P&L · mode switching · DB recovery
│   ├── memory.py                  # MemoClaw · Pattern learning · Centralized SQLite
│   └── service_registry.py        # Service reputation · collective learning
├── clients/
│   ├── integrations.py            # Arc EVM (web3.py) · Circle REST API
│   └── threat_registry.py         # NEW: Onchain recording & Collective Sync
├── contracts/
│   └── ThreatRegistry.vy          # NEW: Vyper 0.4.3 immutable attack registry
├── ecosystem/
│   ├── agents.py                  # 5 autonomous agents (Payer/Attacker/Learner/Gray/Monitor)
│   ├── orchestrator.py            # asyncio.gather · SIGINT handler
│   ├── wallet_factory.py          # Circle DCW initialization
│   └── address_pool.py            # Shared address pool cross-agents
├── demo-ui/
│   └── app/page.tsx               # Next.js Command Center dashboard · SSE Feed
├── scripts/
│   ├── deploy_contract.py         # NEW: Automated contract deployment & ABI generation
│   ├── start_demo.ps1             # One-click startup (Windows)
│   ├── check_beast_ready.py       # Pre-submission compliance checker
│   └── security_probe_harness.py  # Automated security probes
└── db/schema.sql                  # 11-table SQLite schema (WAL mode enabled)
```


---

## 🎬 Demo Scenario — 6 Minutes

| Phase | Duration | What to show |
|---|---|---|
| **1. Startup** | 30s | 5 agents live · Service Registry bootstrapped · balance $0.60 |
| **2. Normal flow** | 60s | PayerAgent → ALLOW · GrayZone → ESCALATE with Claude analysis |
| **3. Anti-splitting** | 60s | AttackerAgent sends 9× $0.48 → BLOCK at tx #9 ("cumulative $4.32 = 86× avg") |
| **4. Fraudulent service** | 60s | 2 agents pay suspicious service → Service Registry: NEUTRAL → SUSPICIOUS → next agent BLOCKED |
| **5. MemoClaw learning** | 45s | LearnerAgent copies attack → detected in 8ms (was 47ms first time) |
| **6. Degraded mode** | 30s | Drain treasury → EMERGENCY mode · decisions without Claude · recharge → NORMAL |
| **7. Final P&L** | 30s | Revenue +$0.093 · Expenses -$0.004 · Profit +$0.089 · 389 onchain proofs |

**Verifiable onchain:** 
- Oracle Signer: [`0x2AB9cBBC5bC4b819C48a10F76a7B1B325c5A484f`](https://testnet.arcscan.app/address/0x2AB9cBBC5bC4b819C48a10F76a7B1B325c5A484f)
- ThreatRegistry Contract: [`0x6834D54AC32143732a500861e195F0531f691852`](https://testnet.arcscan.app/address/0x6834D54AC32143732a500861e195F0531f691852)

---

## 📝 Circle Product Feedback

**Products used:** Arc Testnet · Circle Developer-Controlled Wallets (×6) · USDC · x402 · Circle Developer Console

**Why 6 wallets:**
ArcWarden v3.0 is an agent ecosystem where each agent has its own economic identity.
Developer-Controlled Wallets make it possible to programmatically manage 6 independent
wallets — ArcWarden receives, agents pay, USDC flows. This is the technical foundation
of the closed loop.

**Why Arc:**
Sub-second finality is non-negotiable for 4 simultaneous operations: (1) payment verification
before processing, (2) decision logging after processing, (3) Service Registry interactions,
(4) Contract Inspector `eth.get_code()` calls. On Ethereum, 4 RPC calls at 15s finality = 60s
per decision. On Arc < 4 seconds total.

**Key finding:** USDC as native gas (18 decimals, `isNative=True` confirmed by Circle API)
simplifies multi-wallet accounting significantly — no conversion, no wrapping.

**Feedback:**
- A native `waitForTransaction()` SDK helper would eliminate custom polling code.
- Agent-to-agent payment examples with multiple simultaneous wallets would accelerate development.
- A batch endpoint for checking multiple wallet balances in one call would reduce Treasury Manager latency.
- The Circle Faucet URL (`faucet.circle.com`) should include the Arc testnet explicitly in its network selector — it currently requires trial and error.

---

## 🛠️ Stack

FastAPI · Uvicorn · Pydantic v2 · asyncio · numpy · aiosqlite · SQLite ·
web3.py · httpx · Circle DCW API · x402 · Anthropic Claude · CrewAI · LangGraph ·
Next.js · Framer Motion · Recharts · Loguru · Faker

---

*ArcWarden v3.0 · MIT License · Eric Warma · Hackathon: Agentic Economy on ARC · lablab.ai*