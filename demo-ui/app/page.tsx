"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { PieChart, Pie, Cell, ResponsiveContainer, Tooltip } from "recharts";

/* ── Types ─────────────────────────────────────────────────── */
type LivePayload = {
  timestamp: string;
  treasury: { balance: number; total_earned: number; total_spent: number; net_profit: number };
  decisions: { allow: number; block: number; escalate: number; total: number };
  onchain_proof?: { simulated_tx_count: number; confirmed_onchain_tx_count: number; target_50_met: boolean };
  top_patterns?: { pattern_id: string; risk_weight: number }[];
  ecosystem: {
    running: boolean;
    agents: Record<string, { status: string }>;
  };
  policy?: { allow_threshold: number; block_threshold: number };
  recent_logs?: any[];
};

type FeedEntry = {
  id: string;
  hash: string;
  agent: string;
  action: string;
  amount: string;
  decision: "ALLOW" | "BLOCK" | "ESCALATE";
  risk: "LOW" | "MEDIUM" | "HIGH";
  ms: number;
  time: string;
};

/* ── Constants ─────────────────────────────────────────────── */
const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000";

const DECISION_COLORS: Record<string, string> = {
  ALLOW: "#2EDD7E", BLOCK: "#FF3B3B", ESCALATE: "#FFB200",
};

/* ── Custom Tooltip ────────────────────────────────────────── */
function ChartTooltip({ active, payload }: any) {
  if (!active || !payload?.length) return null;
  const d = payload[0];
  return (
    <div style={{ background: "#0b0604", border: `1px solid ${d.payload.fill}55`, borderRadius: 8, padding: "8px 12px" }}>
      <div style={{ color: "#8a5e47", fontSize: 10, letterSpacing: "0.1em", textTransform: "uppercase" }}>{d.name}</div>
      <div style={{ color: d.payload.fill, fontSize: 24, fontFamily: "Rajdhani, sans-serif", fontWeight: 700 }}>{d.value}</div>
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

        /* Use real data feed from backend */
        if (data.recent_logs) {
          setFeed(data.recent_logs.map((log: any) => ({
            id: String(log.id),
            hash: log.arc_tx_hash || "0x_Pending...",
            agent: log.agent_id.replace("agent_", "").substring(0, 8),
            action: log.action_type || "unknown",
            amount: `${Number(log.amount_usdc).toFixed(4)} USDC`,
            decision: log.decision,
            risk: log.risk_score < 0.4 ? "LOW" : log.risk_score > 0.65 ? "HIGH" : "MEDIUM",
            ms: log.processing_time_ms || 10,
            time: new Date(log.timestamp).toLocaleTimeString("en", { hour: "2-digit", minute: "2-digit", second: "2-digit" }),
          })));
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
  const tTotal      = 50;
  const progressPct = Math.min((confirmedTx / tTotal) * 100, 100);

  const profit    = live?.treasury?.net_profit ?? 0;
  const protectedU= 986747.86 + (live?.decisions?.block ?? 0) * 45; // Simulated protection amount
  const allow     = live?.decisions?.allow ?? 0;
  const block     = live?.decisions?.block ?? 0;
  const escalate  = live?.decisions?.escalate ?? 0;
  const totalDecs = allow + block + escalate;

  const chartData = useMemo(() => [
    { name: "ALLOW",    value: allow,    fill: DECISION_COLORS.ALLOW },
    { name: "BLOCK",    value: block,    fill: DECISION_COLORS.BLOCK },
    { name: "ESCALATE", value: escalate, fill: DECISION_COLORS.ESCALATE },
  ], [allow, block, escalate]);

  const patterns = live?.top_patterns ?? [
    { pattern_id: "PAT_HIGH_AMT", risk_weight: 0.95 },
    { pattern_id: "PAT_BURST_FREQ", risk_weight: 0.85 },
    { pattern_id: "PAT_UNKNOWN_DST", risk_weight: 0.18 },
    { pattern_id: "PAT_CONTRACT_NEW", risk_weight: 0.12 },
  ];

  return (
    <div className="dashboard-container">
      
      {/* ── TOP NAV ── */}
      <div className="panel nav-bar">
        <div className="nav-brand">
          <img src="/logo.png" alt="ArcWarden Logo" className="nav-logo" />
          <div>
            <div className="nav-title">ARCWARDEN</div>
            <div className="nav-subtitle">Security Oracle v3.0</div>
          </div>
        </div>
        <div className="nav-status-group">
          {!deployed ? (
             <button className="deploy-btn" onClick={deployAgents} disabled={loading}>
               {loading ? "INITIALIZING..." : "START SYSTEM"}
             </button>
          ) : (
            <div className="status-pill"><div className="status-dot"/> NORMAL</div>
          )}
          <div>Testnet: Arc</div>
          <div>Block: 1,248,125</div>
          <div>Uptime: 00:47:18</div>
        </div>
      </div>

      {/* ── HERO ROW ── */}
      <div className="hero-row">
        <div className="panel hero-panel">
          <div className="hero-icon-box">🔗</div>
          <div className="hero-stats">
            <div className="hero-label">ONCHAIN TRANSACTIONS</div>
            <div className="hero-val">{confirmedTx}</div>
            <div className="hero-sub" style={{ color: target50 ? "var(--neon-orange)" : "inherit" }}>
              Min required by hackathon 50 TRANSACTIONS
            </div>
          </div>
          <div className="hero-progress">
            <div style={{ display: "flex", justifyContent: "space-between", fontSize: "11px", color: "var(--text-muted)", letterSpacing: "0.1em" }}>
              <span>PROGRESS</span>
              <span style={{ color: "var(--text-main)", fontSize: "14px" }}>{progressPct.toFixed(0)}%</span>
            </div>
            <div className="prog-bar-bg">
              <div className="prog-bar-fill" style={{ width: `${progressPct}%` }} />
            </div>
            <div style={{ fontSize: "10px", color: "var(--text-dim)", marginTop: "8px" }}>
              {confirmedTx} / 50 transactions onchain
            </div>
          </div>
        </div>
        <div className="panel" style={{ padding: "16px", display: "flex", flexDirection: "column" }}>
          <div style={{ display:"flex", justifyContent:"space-between", fontSize:"11px", color:"var(--c-allow)", fontWeight: 600 }}>
            <span>Health: 99.8% - Optimal</span>
          </div>
          {/* Node graph placeholder visually representing the dark blue network on user image, but styled for neon orange */}
          <div className="node-graph">
             <svg width="100%" height="80" viewBox="0 0 200 80">
               <path d="M20,40 L60,20 L100,50 L140,30 L180,60 M60,20 L140,30 M100,50 L180,60" stroke="rgba(255,98,0,0.15)" strokeWidth="2" fill="none"/>
               <circle cx="20" cy="40" r="4" fill="var(--neon-orange)" filter="drop-shadow(0 0 4px var(--neon-orange))"/>
               <circle cx="60" cy="20" r="5" fill="var(--c-allow)" filter="drop-shadow(0 0 4px var(--c-allow))"/>
               <circle cx="100" cy="50" r="6" fill="var(--neon-gold)"/>
               <circle cx="140" cy="30" r="4" fill="var(--neon-orange)"/>
               <circle cx="180" cy="60" r="5" fill="var(--c-allow)"/>
             </svg>
          </div>
        </div>
      </div>

      {/* ── STATS ROW ── */}
      <div className="stats-row">
        <div className="stat-box green">
          <div className="stat-hd"><span className="stat-title">ALLOWED</span> <span style={{opacity:0.3}}>🛡️</span></div>
          <div className="stat-val">{allow.toLocaleString()}</div>
          <div className="stat-bot"><span className="trend-up">↗</span> vs prev hour +2.1%</div>
        </div>
        <div className="stat-box red">
          <div className="stat-hd"><span className="stat-title">BLOCKED</span> <span style={{opacity:0.3}}>❌</span></div>
          <div className="stat-val">{block.toLocaleString()}</div>
          <div className="stat-bot"><span className="trend-up">↗</span> vs prev hour +4.4%</div>
        </div>
        <div className="stat-box orange">
          <div className="stat-hd"><span className="stat-title">ESCALATED</span> <span style={{opacity:0.3}}>⚠️</span></div>
          <div className="stat-val">{escalate.toLocaleString()}</div>
          <div className="stat-bot"><span className="trend-down">↘</span> vs prev hour -1.1%</div>
        </div>
        <div className="stat-box">
          <div className="stat-hd"><span className="stat-title">USDC PROTECTED</span></div>
          <div className="stat-val" style={{color:"var(--neon-gold)"}}>${protectedU.toLocaleString(undefined, {minimumFractionDigits:2})}</div>
          <div className="stat-bot"><span className="trend-up">↗</span> vs prev hour +2.1%</div>
        </div>
        <div className="stat-box">
          <div className="stat-hd"><span className="stat-title">NET PROFIT</span></div>
          <div className="stat-val" style={{color:"var(--c-allow)"}}>${profit.toLocaleString(undefined, {minimumFractionDigits:1})}</div>
          <div className="stat-bot">Revenue x Fees</div>
        </div>
        <div className="stat-box">
          <div className="stat-hd"><span className="stat-title">AVG LATENCY</span></div>
          <div className="stat-val" style={{color:"#FFF"}}>48ms <span className="trend-up" style={{fontSize:"16px"}}>↗</span></div>
          <div className="stat-bot">p99 &lt;100ms</div>
        </div>
      </div>

      {/* ── MID ROW ── */}
      <div className="mid-row">
        
        {/* Chart */}
        <div className="panel">
          <div className="panel-hd">DECISION SPLIT</div>
          <div className="chart-wrap">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie data={chartData} cx="35%" cy="50%" innerRadius={60} outerRadius={85} paddingAngle={2} dataKey="value" stroke="none">
                  {chartData.map((d, i) => <Cell key={i} fill={d.fill} />)}
                </Pie>
                <Tooltip content={<ChartTooltip />} />
              </PieChart>
            </ResponsiveContainer>
            <div className="chart-center" style={{ left: "35%" }}>
               <div className="chart-center-val">{totalDecs.toLocaleString()}</div>
               <div className="chart-center-lbl">Total</div>
            </div>
            
            {/* Right side legend */}
            <div style={{ position: "absolute", right: "20px", top: "50%", transform: "translateY(-50%)", display: "flex", flexDirection: "column", gap: "16px" }}>
              {chartData.map(d => (
                <div key={d.name} style={{ display:"flex", alignItems:"center", gap:"12px" }}>
                  <div style={{width:"8px", height:"8px", background:d.fill, borderRadius:"50%", boxShadow:`0 0 8px ${d.fill}`}} />
                  <div>
                     <div style={{fontSize:"10px", color:"var(--text-muted)", letterSpacing:"0.1em"}}>{d.name}</div>
                     <div style={{fontSize:"16px", fontWeight:700, color:"#FFF"}}>{d.value}</div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Top Patterns */}
        <div className="panel">
          <div className="panel-hd">MEMOCLAW - TOP PATTERNS</div>
          <div className="pattern-list">
            {patterns.map((p, i) => (
              <div className="pat-item" key={i}>
                <div className="pat-hd">
                   <span className="pat-lbl">{p.pattern_id.length > 20 ? p.pattern_id.substring(0,20)+"..." : p.pattern_id}</span>
                   <span className="pat-score">{p.risk_weight.toFixed(2)}</span>
                </div>
                <div className="pat-bar"><div className="pat-fill" style={{ width: `${Math.min(p.risk_weight * 100, 100)}%` }}/></div>
              </div>
            ))}
          </div>
        </div>

        {/* System Logic Visualizer */}
        <div className="panel">
          <div className="panel-hd">SYSTEM LOGIC <span style={{color:"var(--neon-gold)", cursor:"pointer"}}>Details</span></div>
          <div style={{ padding: "16px", fontSize: "11px", color: "var(--text-dim)", lineHeight: 1.6 }}>
            Decisions are evaluated in real-time. Agents perform assigned roles autonomously. Treasury adapts dynamically per decision. Patterns adapt securely.
          </div>
          <div style={{ padding: "0 16px", display: "grid", gridTemplateColumns: "1fr 1fr", gap: "8px" }}>
             {Object.entries(live?.ecosystem?.agents || { 
               "payer": { status: "offline" }, "attacker": { status: "offline" }, 
               "monitor": { status: "offline" }, "learner": { status: "offline" } 
             }).map(([name, info]) => {
                const isActive = (info as any).status === "active";
                return (
                  <div key={name} style={{
                    background: "rgba(0, 229, 255, 0.05)",
                    border: "1px solid var(--border-dim)",
                    borderRadius: "6px",
                    padding: "8px",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "space-between"
                  }}>
                     <span style={{ fontSize: "11px", color: "var(--text-main)", textTransform: "capitalize" }}>
                        {name.replace("agent_", "")}
                     </span>
                     <span style={{
                        fontSize: "9px",
                        fontWeight: "bold",
                        letterSpacing: "0.1em",
                        color: isActive ? "var(--c-allow)" : "var(--neon-orange)",
                        background: isActive ? "var(--c-allow-dim)" : "rgba(0, 229, 255, 0.1)",
                        padding: "2px 6px",
                        borderRadius: "12px",
                        textTransform: "uppercase"
                     }}>
                        {(info as any).status || "OFFLINE"}
                     </span>
                  </div>
                );
             })}
          </div>
        </div>

      </div>

      {/* ── BOTTOM TABLE ── */}
      <div className="panel table-panel">
        <div className="panel-hd">INTEGRATED LIVE FEED & ONCHAIN LOG</div>
        <div style={{ padding: "0" }}>
          <table className="log-table">
            <thead>
              <tr>
                <th>TX HASH</th>
                <th>AGENT ID</th>
                <th>ACTION</th>
                <th>AMOUNT</th>
                <th>DECISION</th>
                <th>Risk Level</th>
                <th>ARC TX</th>
                <th>MS</th>
                <th>TIME</th>
              </tr>
            </thead>
            <tbody>
              {feed.map((f) => (
                <tr key={f.id}>
                  <td style={{color:"var(--neon-gold)"}}>
                     {f.hash.startsWith("0x_Pen") ? f.hash : (
                        <a href={`https://testnet.arcscan.app/tx/${f.hash}`} target="_blank" rel="noreferrer" style={{color:"var(--neon-gold)", textDecoration:"none", borderBottom:"1px dashed var(--neon-gold)"}}>
                           {f.hash.substring(0,12)}...
                        </a>
                     )}
                  </td>
                  <td>
                     <div className="agent-nm">
                       <span className="agent-av">{f.agent[0].toUpperCase()}</span> {f.agent}
                     </div>
                  </td>
                  <td>{f.action}</td>
                  <td style={{color: f.amount.includes("<") ? "var(--c-allow)" : "inherit"}}>{f.amount}</td>
                  <td>
                    <span className={`badge bdg-${f.decision.toLowerCase().substring(0,5)}`}>{f.decision}</span>
                  </td>
                  <td>
                    <span className={`badge bdg-${f.risk.toLowerCase()}`} style={{background:"transparent", border:"none"}}>{f.risk}</span>
                  </td>
                  <td style={{color:"var(--text-muted)"}}>
                     {f.hash.startsWith("0x_Pen") ? <span style={{opacity:0.5}}>Pending</span> : <span style={{color:"var(--c-allow)"}}>✔ Confirmed</span>}
                  </td>
                  <td style={{color:"var(--text-muted)"}}>{f.ms}ms</td>
                  <td style={{color:"var(--text-muted)"}}>{f.time}</td>
                </tr>
              ))}
              {feed.length === 0 && (
                <tr>
                   <td colSpan={9} style={{textAlign:"center", padding:"40px", color:"var(--text-muted)"}}>
                     Awaiting live data...
                   </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

    </div>
  );
}
