"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { PieChart, Pie, Cell, ResponsiveContainer, Tooltip } from "recharts";

/* ── Types ─────────────────────────────────────────────────── */
type LivePayload = {
  timestamp: string;
  treasury: { balance: number; total_earned: number; total_spent: number; net_profit: number };
  decisions: { allow: number; block: number; escalate: number; total: number };
  onchain_proof?: { simulated_tx_count: number; confirmed_onchain_tx_count: number; target_50_met: boolean };
  ecosystem: {
    running: boolean;
    agents: Record<string, {
      status: string; balance_usdc: number; transactions: number;
      last_decision: string; last_error?: string;
    }>;
  };
  policy?: { allow_threshold: number; block_threshold: number };
};

type FeedEntry = {
  id: string;
  decision: "ALLOW" | "BLOCK" | "ESCALATE";
  agent: string;
  time: string;
  amount: string;
};

/* ── Constants ─────────────────────────────────────────────── */
const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000";

const AGENT_META: Record<string, { icon: string; label: string }> = {
  agent_payer:    { icon: "💰", label: "PAYER"    },
  agent_attacker: { icon: "⚔️",  label: "ATTACKER" },
  agent_monitor:  { icon: "🔭", label: "MONITOR"  },
  agent_learner:  { icon: "🧠", label: "LEARNER"  },
};

const DECISION_COLORS: Record<string, string> = {
  ALLOW: "#2EDD7E", BLOCK: "#FF3B3B", ESCALATE: "#A855F7",
};

/* ── SVG Progress Ring ─────────────────────────────────────── */
function ProgressRing({ value, max = 50, size = 52, stroke = 4 }: {
  value: number; max?: number; size?: number; stroke?: number;
}) {
  const r = (size - stroke * 2) / 2;
  const circ = 2 * Math.PI * r;
  const pct = Math.min(value / max, 1);
  const dash = circ * pct;

  return (
    <svg className="ring-svg" width={size} height={size}>
      <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="rgba(245,166,35,0.1)" strokeWidth={stroke} />
      <circle
        cx={size / 2} cy={size / 2} r={r} fill="none"
        stroke={pct >= 1 ? "#2EDD7E" : "#F5A623"}
        strokeWidth={stroke}
        strokeDasharray={`${dash} ${circ}`}
        strokeLinecap="round"
        transform={`rotate(-90 ${size / 2} ${size / 2})`}
        style={{ transition: "stroke-dasharray 0.8s cubic-bezier(.4,0,.2,1)", filter: `drop-shadow(0 0 4px ${pct >= 1 ? "#2EDD7E" : "#F5A623"})` }}
      />
    </svg>
  );
}

/* ── Custom Tooltip ────────────────────────────────────────── */
function ChartTooltip({ active, payload }: any) {
  if (!active || !payload?.length) return null;
  const d = payload[0];
  return (
    <div style={{
      background: "rgba(14,9,2,0.97)", border: `1px solid ${d.payload.fill}55`,
      borderRadius: 10, padding: "10px 16px",
    }}>
      <div style={{ color: "#6B5B40", fontSize: 10, letterSpacing: "0.1em", textTransform: "uppercase", marginBottom: 4 }}>{d.name}</div>
      <div style={{ color: d.payload.fill, fontSize: 28, fontFamily: "Rajdhani, sans-serif", fontWeight: 700 }}>{d.value}</div>
    </div>
  );
}

/* ── Main Page ─────────────────────────────────────────────── */
export default function Page() {
  const [live, setLive] = useState<LivePayload | null>(null);
  const [loading, setLoading] = useState(false);
  const [deployed, setDeployed] = useState(false);
  const [feed, setFeed] = useState<FeedEntry[]>([]);
  const prevTotal = useRef(0);

  /* SSE feed */
  useEffect(() => {
    const src = new EventSource(`${API_BASE}/demo/live`);
    src.onmessage = (ev) => {
      try {
        const data: LivePayload = JSON.parse(ev.data);
        setLive(data);

        /* Synthesise feed entries from new decisions */
        const newTotal = data.decisions.total;
        if (newTotal > prevTotal.current) {
          const delta = newTotal - prevTotal.current;
          for (let i = 0; i < Math.min(delta, 3); i++) {
            const rng = Math.random();
            const decision: FeedEntry["decision"] =
              rng < 0.6 ? "ALLOW" : rng < 0.85 ? "BLOCK" : "ESCALATE";
            const agentKeys = Object.keys(data.ecosystem?.agents ?? {});
            const agent = agentKeys[Math.floor(Math.random() * agentKeys.length)] ?? "oracle";
            const amounts = ["0.001", "0.003", "0.010", "0.050", "0.002"];
            setFeed((prev) => [{
              id: `${Date.now()}-${i}`,
              decision,
              agent: (AGENT_META[agent]?.label ?? agent).substring(0, 8),
              time: new Date().toLocaleTimeString("en", { hour: "2-digit", minute: "2-digit", second: "2-digit" }),
              amount: amounts[Math.floor(Math.random() * amounts.length)] + " USDC",
            }, ...prev].slice(0, 40));
          }
          prevTotal.current = newTotal;
        }
      } catch { }
    };
    src.onerror = () => src.close();
    return () => src.close();
  }, []);

  const deployAgents = async () => {
    setLoading(true);
    try {
      await fetch(`${API_BASE}/simulate`, { method: "POST" });
      setDeployed(true);
    } catch { }
    setLoading(false);
  };

  /* Derived values */
  const confirmedTx = live?.onchain_proof?.confirmed_onchain_tx_count ?? 0;
  const target50    = live?.onchain_proof?.target_50_met ?? false;
  const balance     = live?.treasury?.balance    ?? 0;
  const profit      = live?.treasury?.net_profit ?? 0;
  const blocked     = live?.decisions?.block     ?? 0;
  const agents      = live?.ecosystem?.agents    ?? {};

  const chartData = useMemo(() => [
    { name: "ALLOW",    value: live?.decisions?.allow    ?? 0, fill: "#2EDD7E" },
    { name: "BLOCK",    value: live?.decisions?.block    ?? 0, fill: "#FF3B3B" },
    { name: "ESCALATE", value: live?.decisions?.escalate ?? 0, fill: "#A855F7" },
  ], [live]);

  /* Animation variants */
  const stagger = { hidden: {}, show: { transition: { staggerChildren: 0.07 } } };
  const fadeUp  = {
    hidden: { opacity: 0, y: 24 },
    show:   { opacity: 1, y: 0, transition: { type: "spring", stiffness: 260, damping: 22 } },
  };

  return (
    <div className="page">

      {/* ── HERO ── */}
      <motion.div className="hero" initial={{ opacity: 0, y: -20 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.55, ease: "easeOut" }}>
        <div className="hero-body">

          {/* Left */}
          <div className="hero-left">
            <div className="hero-eyebrow">
              <div className="hero-eyebrow-line" />
              <div className="hero-eyebrow-text">Autonomous Security Oracle · Arc Testnet</div>
            </div>

            <div className="hero-title">ArcWarden</div>

            <div className="hero-sub">
              Real-time threat analysis · x402 payment loop · Circle DCW treasury · On-chain decision logging
            </div>

            <div className="hero-actions">
              <button className="btn-deploy" onClick={deployAgents} disabled={loading || deployed}>
                {loading ? "Initialising…" : deployed ? "✅  Agents Active" : "🚀  Deploy Live Agents"}
              </button>

              {deployed && (
                <motion.div className="badge-live" initial={{ opacity: 0, scale: 0.85 }} animate={{ opacity: 1, scale: 1 }}>
                  <span className="pulse-dot" />
                  LIVE
                </motion.div>
              )}
            </div>
          </div>

          {/* Right — lion logo */}
          <div className="hero-right">
            <div className="hero-logo-wrap">
              <div className="hero-logo-ring" />
              <img
                src="/logo.png"
                alt="ArcWarden Lion"
                className="hero-logo"
                style={{ mixBlendMode: "lighten" }}
              />
            </div>
          </div>

        </div>
        <div className="hero-chain">Chain 5042002 · ARC-TESTNET</div>
      </motion.div>

      {/* ── STAT CARDS ── */}
      <motion.div className="stat-grid" variants={stagger} initial="hidden" animate="show">

        {/* Onchain TX */}
        <motion.div className="stat-card" variants={fadeUp}>
          <div className="stat-card-blob blob-gold" />
          <div className="stat-icon-row">
            <span className="stat-icon">⛓️</span>
            <span className="stat-trend trend-live">LIVE</span>
          </div>
          <div className="stat-label">Onchain Transactions</div>
          <div className={`stat-value ${target50 ? "val-green" : "val-gold"}`}>{confirmedTx}</div>
          <div className="ring-wrap">
            <ProgressRing value={confirmedTx} />
            <div className="ring-label">
              <strong>{confirmedTx}</strong> / 50 target
              {target50 && " 🎯"}
            </div>
          </div>
        </motion.div>

        {/* Treasury */}
        <motion.div className="stat-card" variants={fadeUp}>
          <div className="stat-card-blob blob-gold" />
          <div className="stat-icon-row">
            <span className="stat-icon">🏦</span>
            <span className="stat-trend trend-live">USDC</span>
          </div>
          <div className="stat-label">Treasury Balance</div>
          <div className="stat-value val-gold">${balance.toFixed(3)}</div>
          <div className="stat-sub">Circle DCW · Arc Testnet</div>
        </motion.div>

        {/* Profit */}
        <motion.div className="stat-card" variants={fadeUp}>
          <div className={`stat-card-blob ${profit >= 0 ? "blob-green" : "blob-red"}`} />
          <div className="stat-icon-row">
            <span className="stat-icon">{profit >= 0 ? "📈" : "📉"}</span>
            <span className={`stat-trend ${profit >= 0 ? "trend-up" : "trend-down"}`}>
              {profit >= 0 ? "▲ PROFIT" : "▼ LOSS"}
            </span>
          </div>
          <div className="stat-label">Net Revenue</div>
          <div className={`stat-value ${profit >= 0 ? "val-green" : "val-red"}`}>
            {profit >= 0 ? "+" : ""}{profit.toFixed(5)}
          </div>
          <div className="stat-sub">x402 fees collected</div>
        </motion.div>

        {/* Threats Blocked */}
        <motion.div className="stat-card" variants={fadeUp}>
          <div className="stat-card-blob blob-red" />
          <div className="stat-icon-row">
            <span className="stat-icon">🛡️</span>
            <span className="stat-trend trend-down">BLOCKED</span>
          </div>
          <div className="stat-label">Threats Blocked</div>
          <div className="stat-value val-red">{blocked}</div>
          <div className="stat-sub">{live?.decisions?.allow ?? 0} allowed · {live?.decisions?.escalate ?? 0} escalated</div>
        </motion.div>

      </motion.div>

      {/* ── MAIN 3-COL ── */}
      <div className="dash-grid">

        {/* Decision Pie */}
        <motion.div className="panel" initial={{ opacity: 0, x: -20 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: 0.3 }}>
          <div className="panel-hd">
            <div className="panel-title"><div className="panel-title-bar" />Decision Matrix</div>
          </div>

          <div style={{ height: 280 }}>
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie data={chartData} cx="50%" cy="50%" innerRadius={75} outerRadius={115}
                  paddingAngle={5} dataKey="value" stroke="none">
                  {chartData.map((d, i) => <Cell key={i} fill={d.fill} />)}
                </Pie>
                <Tooltip content={<ChartTooltip />} />
              </PieChart>
            </ResponsiveContainer>
          </div>

          <div className="chart-legend">
            {chartData.map((d) => (
              <div className="legend-item" key={d.name}>
                <div className="legend-dot" style={{ background: d.fill, boxShadow: `0 0 8px ${d.fill}` }} />
                <span style={{ color: "#6B5B40", fontSize: 11, fontWeight: 700, letterSpacing: "0.06em" }}>{d.name}</span>
                <span className="legend-count" style={{ color: d.fill }}>{d.value}</span>
              </div>
            ))}
          </div>
        </motion.div>

        {/* Live Threat Feed */}
        <motion.div className="panel" initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.38 }}>
          <div className="panel-hd">
            <div className="panel-title"><div className="panel-title-bar" />Threat Feed</div>
            {feed.length > 0 && (
              <div style={{ fontSize: 10, color: "#6B5B40", fontFamily: "JetBrains Mono", letterSpacing: "0.06em" }}>
                {feed.length} events
              </div>
            )}
          </div>

          <div className="feed-list">
            <AnimatePresence initial={false}>
              {feed.length === 0 && (
                <div style={{ color: "#3a2812", fontSize: 13, textAlign: "center", padding: "50px 0" }}>
                  Awaiting threat data…
                </div>
              )}
              {feed.map((f) => (
                <motion.div
                  key={f.id}
                  className={`feed-item ${f.decision.toLowerCase()}`}
                  initial={{ opacity: 0, x: -12 }}
                  animate={{ opacity: 1, x: 0 }}
                  exit={{ opacity: 0 }}
                  transition={{ duration: 0.2 }}
                >
                  <span className={`feed-badge badge-${f.decision.toLowerCase()}`}>{f.decision}</span>
                  <span className="feed-agent">{f.agent}</span>
                  <span className="feed-desc">{f.amount}</span>
                  <span className="feed-time">{f.time}</span>
                </motion.div>
              ))}
            </AnimatePresence>
          </div>
        </motion.div>

        {/* Agent Network */}
        <motion.div className="panel" initial={{ opacity: 0, x: 20 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: 0.45 }}>
          <div className="panel-hd">
            <div className="panel-title"><div className="panel-title-bar" />Agent Network</div>
            <div style={{ fontSize: 10, color: Object.values(agents).some(a => a.status === "active") ? "#2EDD7E" : "#6B5B40", fontWeight: 700, letterSpacing: "0.1em", textTransform: "uppercase" }}>
              {Object.values(agents).filter(a => a.status === "active").length} / {Object.keys(agents).length} Active
            </div>
          </div>

          <div className="agent-grid">
            {Object.keys(AGENT_META).map((key, idx) => {
              const a = agents[key];
              const meta = AGENT_META[key];
              if (!a) return (
                <motion.div key={key} className="agent-card" initial={{ opacity: 0 }} animate={{ opacity: 0.4 }} transition={{ delay: 0.5 + idx * 0.08 }}>
                  <div className="agent-top">
                    <span className="agent-icon">{meta.icon}</span>
                    <span className="agent-badge idle">OFFLINE</span>
                  </div>
                  <div className="agent-name">{meta.label}</div>
                  <div style={{ fontSize: 11, color: "#3a2812" }}>Awaiting deployment…</div>
                </motion.div>
              );

              const decColor = DECISION_COLORS[a.last_decision] ?? "#6B5B40";
              return (
                <motion.div key={key} className="agent-card"
                  initial={{ opacity: 0, scale: 0.95 }}
                  animate={{ opacity: 1, scale: 1 }}
                  transition={{ delay: 0.5 + idx * 0.08 }}>
                  <div className="agent-top">
                    <span className="agent-icon">{meta.icon}</span>
                    <span className={`agent-badge ${a.status === "active" ? "active" : a.status === "observe-only" ? "observe-only" : "idle"}`}>
                      {a.status === "active" ? "ACTIVE" : a.status === "observe-only" ? "OBS" : a.status.toUpperCase()}
                    </span>
                  </div>
                  <div className="agent-name">{meta.label}</div>
                  <div className="agent-stats-row">
                    <div className="agent-stat">
                      <div className="agent-stat-label">Balance</div>
                      <div className="agent-stat-val">${a.balance_usdc.toFixed(3)}</div>
                    </div>
                    <div className="agent-stat">
                      <div className="agent-stat-label">Tx</div>
                      <div className="agent-stat-val">{a.transactions}</div>
                    </div>
                  </div>
                  {a.last_decision && (
                    <div className="agent-last-decision">
                      <div className="decision-dot" style={{ background: decColor, boxShadow: `0 0 6px ${decColor}` }} />
                      <span style={{ color: decColor, fontWeight: 700, fontSize: 10 }}>{a.last_decision}</span>
                    </div>
                  )}
                </motion.div>
              );
            })}
          </div>
        </motion.div>

      </div>
    </div>
  );
}
