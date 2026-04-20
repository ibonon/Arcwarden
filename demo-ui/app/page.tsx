"use client";

import { useEffect, useMemo, useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { PieChart, Pie, Cell, ResponsiveContainer, Tooltip, Legend } from "recharts";

type LivePayload = {
  timestamp: string;
  treasury: { balance: number; total_earned: number; total_spent: number; net_profit: number };
  decisions: { allow: number; block: number; escalate: number; total: number };
  ecosystem: { running: boolean; agents: Record<string, { status: string; balance_usdc: number; transactions: number; last_decision: string }> };
  policy?: { allow_threshold: number; block_threshold: number };
};

const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000";

const COLORS = ['#00ff66', '#ff0055', '#bc13fe'];

export default function Page() {
  const [live, setLive] = useState<LivePayload | null>(null);
  const [loading, setLoading] = useState(false);

  const startLiveExecution = async () => {
    setLoading(true);
    try {
      await fetch(`${API_BASE}/simulate`, { method: "POST" });
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    const source = new EventSource(`${API_BASE}/demo/live`);
    source.onmessage = (event) => {
      try {
        setLive(JSON.parse(event.data));
      } catch {
        // ignore
      }
    };
    source.onerror = () => source.close();
    return () => source.close();
  }, []);

  const chartData = useMemo(() => {
    if (!live) return [];
    return [
      { name: "ALLOW", value: live.decisions.allow },
      { name: "BLOCK", value: live.decisions.block },
      { name: "ESCALATE", value: live.decisions.escalate }
    ];
  }, [live]);

  const agents = live?.ecosystem?.agents ?? {};
  const txTotal = live?.decisions?.total ?? 0;
  const initBalance = live?.treasury?.balance ?? 0;
  const netProfit = live?.treasury?.net_profit ?? 0;

  const containerVariants = {
    hidden: { opacity: 0 },
    show: { opacity: 1, transition: { staggerChildren: 0.1 } }
  };

  const itemVariants = {
    hidden: { opacity: 0, y: 20 },
    show: { opacity: 1, y: 0, transition: { type: "spring", stiffness: 300, damping: 24 } }
  };

  return (
    <div className="container">
      <motion.div className="hero" initial={{ opacity: 0, scale: 0.95 }} animate={{ opacity: 1, scale: 1 }} transition={{ duration: 0.5, ease: "easeOut" }}>
        <div style={{display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "20px"}}>
          <div>
            <div className="title">ArcWarden Command Center</div>
            <div className="subtitle">
              Autonomous Security Oracle ⚡ x402 Payment Loop ⚡ Real-Time Threat Analysis
            </div>
          </div>
          <button 
            onClick={startLiveExecution} 
            disabled={loading}
            style={{
              background: "linear-gradient(135deg, var(--neon-blue), #5c3cf6)",
              color: "#fff", border: "none", padding: "16px 32px", borderRadius: "14px",
              fontWeight: 800, fontSize: "16px", cursor: loading ? "not-allowed" : "pointer",
              boxShadow: "0 0 20px rgba(0, 243, 255, 0.4)", opacity: loading ? 0.7 : 1
            }}
          >
            {loading ? "Starting..." : "🚀 Deploy Live Agent"}
          </button>
        </div>
      </motion.div>

      <motion.div className="stat-grid" variants={containerVariants} initial="hidden" animate="show">
        <motion.div className="stat-card" variants={itemVariants}>
          <div className="stat-label">Onchain Transactions</div>
          <div className="stat-value">{txTotal}</div>
        </motion.div>
        
        <motion.div className="stat-card" variants={itemVariants}>
          <div className="stat-label">Treasury Balance</div>
          <div className="stat-value">${initBalance.toFixed(4)}</div>
        </motion.div>
        
        <motion.div className="stat-card" variants={itemVariants}>
          <div className="stat-label">Net Profit (USDC)</div>
          <div className={`stat-value ${netProfit >= 0 ? 'profit-positive' : 'profit-negative'}`}>
            {netProfit >= 0 ? '+' : ''}{netProfit.toFixed(4)}
          </div>
        </motion.div>

        <motion.div className="stat-card" variants={itemVariants}>
          <div className="stat-label">Blocked Hacks</div>
          <div className="stat-value" style={{color: '#ff0055', textShadow: '0 0 20px rgba(255,0,85,0.4)'}}>
            {live?.decisions?.block ?? 0}
          </div>
        </motion.div>
      </motion.div>

      <div className="main-flex">
        <motion.div className="chart-section" initial={{ opacity: 0, x: -20 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: 0.4 }}>
          <div className="stat-label">Decision Matrix</div>
          <div style={{ height: 350 }}>
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={chartData}
                  cx="50%"
                  cy="50%"
                  innerRadius={80}
                  outerRadius={120}
                  paddingAngle={5}
                  dataKey="value"
                  stroke="none"
                >
                  {chartData.map((entry, index) => (
                    <Cell key={`cell-${index}`} fill={COLORS[index % COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip 
                  contentStyle={{ background: 'rgba(10,15,25,0.9)', border: '1px solid rgba(255,255,255,0.1)', borderRadius: '12px' }}
                  itemStyle={{ color: '#fff', fontWeight: 600 }}
                />
                <Legend verticalAlign="bottom" height={36} iconType="circle" />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </motion.div>

        <motion.div className="agents-section" initial={{ opacity: 0, x: 20 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: 0.5 }}>
          <div className="stat-label">Agent Network Subnet</div>
          <AnimatePresence>
            {Object.entries(agents).map(([name, a], idx) => (
              <motion.div 
                className="agent-pill" 
                key={name}
                initial={{ opacity: 0, scale: 0.9 }}
                animate={{ opacity: 1, scale: 1 }}
                transition={{ delay: 0.6 + idx * 0.1 }}
              >
                <div className="agent-header">
                  <div className="agent-name">{name}</div>
                  <div className={`status-badge ${a.status === 'RUNNING' ? 'status-active' : ''}`}>
                    {a.status}
                  </div>
                </div>
                <div className="agent-stats">
                  <div className="stat-item">Balance: <span>${a.balance_usdc.toFixed(4)}</span></div>
                  <div className="stat-item">Tx Count: <span>{a.transactions}</span></div>
                  <div className="stat-item" style={{ gridColumn: '1 / -1' }}>
                    Last Action: <span style={{
                      color: a.last_decision === 'BLOCK' ? 'var(--neon-red)' : 
                             a.last_decision === 'ALLOW' ? 'var(--neon-green)' : '#fff'
                    }}>{a.last_decision || 'N/A'}</span>
                  </div>
                </div>
              </motion.div>
            ))}
          </AnimatePresence>
        </motion.div>
      </div>
    </div>
  );
}
