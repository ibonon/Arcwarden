"""
ArcWarden v3.0 — Streamlit Dashboard
Real-time observability: P&L, decisions, risk distribution, MemoClaw patterns, Arc transactions
"""
import sys
import os
import asyncio
import json
import time
from datetime import datetime

# ── Path fix for running dashboard from any directory ──────────────────────────
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import streamlit as st
import plotly.graph_objects as go
import plotly.express as px
import pandas as pd
import httpx
from streamlit_autorefresh import st_autorefresh

# ────────────────────────────────────────────────────────────────────────────────
# Page Config
# ────────────────────────────────────────────────────────────────────────────────

st.set_page_config(
    page_title="ArcWarden — Security Oracle",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ── Auto-refresh every 2 seconds ──────────────────────────────────────────────
st_autorefresh(interval=2000, limit=None, key="arcwarden_refresh")

API_URL = "http://localhost:8000"

# ────────────────────────────────────────────────────────────────────────────────
# CSS — Premium Dark Theme
# ────────────────────────────────────────────────────────────────────────────────

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800&family=JetBrains+Mono:wght@400;500&display=swap');

:root {
    --bg-primary: #0a0d14;
    --bg-card: #111827;
    --bg-card-2: #1a2235;
    --accent-blue: #3b82f6;
    --accent-green: #10b981;
    --accent-red: #ef4444;
    --accent-yellow: #f59e0b;
    --accent-purple: #8b5cf6;
    --text-primary: #f1f5f9;
    --text-secondary: #94a3b8;
    --border: rgba(59,130,246,0.15);
    --glow-blue: 0 0 20px rgba(59,130,246,0.3);
    --glow-green: 0 0 20px rgba(16,185,129,0.3);
    --glow-red: 0 0 20px rgba(239,68,68,0.3);
}

html, body, [data-testid="stApp"] {
    background-color: var(--bg-primary) !important;
    color: var(--text-primary) !important;
    font-family: 'Inter', sans-serif !important;
}

[data-testid="stHeader"] { background: transparent !important; }
[data-testid="block-container"] { max-width: 1400px !important; padding: 1.5rem 2rem !important; }
[data-testid="stVerticalBlock"] { gap: 0.75rem !important; }

.kpi-card {
    background: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: 16px;
    padding: 1.25rem 1.5rem;
    text-align: center;
    transition: transform 0.2s ease, box-shadow 0.2s ease;
    position: relative;
    overflow: hidden;
}
.kpi-card::before {
    content: '';
    position: absolute; top: 0; left: 0; right: 0; height: 2px;
    background: linear-gradient(90deg, transparent, var(--accent-color, #3b82f6), transparent);
}
.kpi-card:hover { transform: translateY(-2px); }

.kpi-label {
    font-size: 0.72rem; font-weight: 600; letter-spacing: 0.1em;
    text-transform: uppercase; color: var(--text-secondary); margin-bottom: 0.5rem;
}
.kpi-value {
    font-size: 2.2rem; font-weight: 800; line-height: 1;
    background: linear-gradient(135deg, #fff, var(--accent-color, #3b82f6));
    -webkit-background-clip: text; -webkit-text-fill-color: transparent;
}
.kpi-sub { font-size: 0.78rem; color: var(--text-secondary); margin-top: 0.4rem; }

.section-title {
    font-size: 0.75rem; font-weight: 700; letter-spacing: 0.12em;
    text-transform: uppercase; color: var(--text-secondary);
    border-left: 3px solid var(--accent-blue);
    padding-left: 0.75rem; margin: 1rem 0 0.75rem 0;
}

.decision-feed {
    background: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 0.75rem 1rem;
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.78rem;
    max-height: 280px;
    overflow-y: auto;
}
.feed-item {
    display: flex; gap: 0.75rem; align-items: center;
    padding: 0.4rem 0; border-bottom: 1px solid rgba(255,255,255,0.04);
}
.feed-item:last-child { border-bottom: none; }

.badge {
    display: inline-block; padding: 0.15rem 0.5rem;
    border-radius: 6px; font-size: 0.7rem; font-weight: 700;
}
.badge-allow  { background: rgba(16,185,129,0.2); color: #10b981; border: 1px solid rgba(16,185,129,0.3); }
.badge-block  { background: rgba(239,68,68,0.2);  color: #ef4444; border: 1px solid rgba(239,68,68,0.3); }
.badge-esc    { background: rgba(245,158,11,0.2); color: #f59e0b; border: 1px solid rgba(245,158,11,0.3); }

.pattern-row {
    background: var(--bg-card-2); border-radius: 8px; padding: 0.6rem 1rem;
    margin-bottom: 0.4rem; display: flex; justify-content: space-between;
    border-left: 3px solid var(--accent-purple);
}

.header-bar {
    background: linear-gradient(135deg, var(--bg-card) 0%, var(--bg-card-2) 100%);
    border: 1px solid var(--border);
    border-radius: 16px; padding: 1.2rem 2rem;
    display: flex; align-items: center; justify-content: space-between;
    margin-bottom: 1.5rem;
    box-shadow: var(--glow-blue);
}

.mode-badge {
    padding: 0.3rem 1rem; border-radius: 20px; font-size: 0.75rem; font-weight: 700;
}
.mode-normal   { background: rgba(16,185,129,0.2); color: #10b981; border: 1px solid #10b981; }
.mode-degraded { background: rgba(245,158,11,0.2); color: #f59e0b; border: 1px solid #f59e0b; }
.mode-emergency{ background: rgba(239,68,68,0.2);  color: #ef4444; border: 1px solid #ef4444; }

[data-testid="stButton"] > button {
    background: linear-gradient(135deg, #3b82f6, #8b5cf6) !important;
    color: white !important; border: none !important; border-radius: 12px !important;
    font-weight: 700 !important; font-size: 0.9rem !important;
    padding: 0.6rem 2rem !important; transition: all 0.2s !important;
    box-shadow: 0 4px 15px rgba(59,130,246,0.4) !important;
}
[data-testid="stButton"] > button:hover {
    transform: translateY(-2px) !important;
    box-shadow: 0 8px 25px rgba(59,130,246,0.6) !important;
}

.stDataFrame { border-radius: 12px !important; overflow: hidden !important; }
div[data-testid="stDataFrame"] { border-radius: 12px !important; }

/* Plotly chart background */
.js-plotly-plot .plotly { border-radius: 12px !important; }

/* Flow Monitor rows */
.flow-row {
    background: var(--bg-card-2);
    border-radius: 10px;
    padding: 0.55rem 1rem;
    margin-bottom: 0.35rem;
    display: flex;
    align-items: center;
    justify-content: space-between;
    border-left: 3px solid var(--accent-blue);
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.78rem;
    transition: background 0.15s;
}
.flow-row:hover { background: #1e2d47; }
.flow-row.danger { border-left-color: var(--accent-red); }
.flow-row.warning { border-left-color: var(--accent-yellow); }

/* Service Registry rows */
.svc-row {
    background: var(--bg-card-2);
    border-radius: 10px;
    padding: 0.55rem 1rem;
    margin-bottom: 0.35rem;
    display: flex;
    align-items: center;
    justify-content: space-between;
    border-left: 3px solid var(--accent-purple);
    font-size: 0.8rem;
    transition: background 0.15s;
}
.svc-row:hover { background: #1e2d47; }
.svc-row.verified  { border-left-color: var(--accent-green); }
.svc-row.suspicious{ border-left-color: var(--accent-yellow); }
.svc-row.malicious { border-left-color: var(--accent-red); }
</style>
""", unsafe_allow_html=True)


# ────────────────────────────────────────────────────────────────────────────────
# Data Fetching
# ────────────────────────────────────────────────────────────────────────────────

@st.cache_data(ttl=2)
def fetch_stats():
    try:
        r = httpx.get(f"{API_URL}/stats", timeout=3.0)
        return r.json()
    except Exception:
        return {
            "decisions": {"allow": 0, "block": 0, "escalate": 0, "total": 0, "usdc_saved": 0.0, "patterns_learned": 0},
            "top_patterns": [],
            "agents_tracked": 0,
            "treasury": {"balance": 0.10, "total_earned": 0.0, "total_spent": 0.0, "net_profit": 0.0, "mode": "NORMAL"},
        }


@st.cache_data(ttl=2)
def fetch_decisions():
    try:
        r = httpx.get(f"{API_URL}/stats", timeout=3.0)
        data = r.json()
        return data
    except Exception:
        return {}


@st.cache_data(ttl=2)
def fetch_recent_decisions():
    """Fetch recent decisions from stats (included in /stats payload)."""
    try:
        import sqlite3, json, os
        db_path = os.path.join(os.path.dirname(__file__), "..", "db", "arcwarden.db")
        if not os.path.exists(db_path):
            return []
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        cur = conn.execute(
            "SELECT * FROM decisions ORDER BY timestamp DESC LIMIT 50"
        )
        rows = [dict(r) for r in cur.fetchall()]
        conn.close()
        return rows
    except Exception:
        return []


@st.cache_data(ttl=2)
def fetch_treasury_log():
    try:
        import sqlite3, os
        db_path = os.path.join(os.path.dirname(__file__), "..", "db", "arcwarden.db")
        if not os.path.exists(db_path):
            return []
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        cur = conn.execute(
            "SELECT * FROM treasury_log ORDER BY timestamp DESC LIMIT 30"
        )
        rows = [dict(r) for r in cur.fetchall()]
        conn.close()
        return rows
    except Exception:
        return []


@st.cache_data(ttl=2)
def fetch_ecosystem_status():
    try:
        r = httpx.get(f"{API_URL}/ecosystem/status", timeout=3.0)
        return r.json()
    except Exception:
        return {"running": False, "agents": {}}


@st.cache_data(ttl=2)
def fetch_flows_active():
    """Fetch active splitting flows from the last 10 minutes."""
    try:
        r = httpx.get(f"{API_URL}/flows/active", timeout=3.0)
        return r.json() if r.status_code == 200 else []
    except Exception:
        return []


@st.cache_data(ttl=2)
def fetch_services_top():
    """Fetch top 10 services by volume from the registry."""
    try:
        r = httpx.get(f"{API_URL}/services/top", timeout=3.0)
        return r.json() if r.status_code == 200 else []
    except Exception:
        return []


# ────────────────────────────────────────────────────────────────────────────────
# Load Data
# ────────────────────────────────────────────────────────────────────────────────

stats_data   = fetch_stats()
decisions    = stats_data.get("decisions", {})
treasury     = stats_data.get("treasury", {})
ecosystem    = fetch_ecosystem_status()
patterns_raw = stats_data.get("top_patterns", [])
recent_rows  = fetch_recent_decisions()
treasury_log = fetch_treasury_log()
flows_active = fetch_flows_active()
services_top = fetch_services_top()

allow_count   = decisions.get("allow", 0)
block_count   = decisions.get("block", 0)
escalate_count= decisions.get("escalate", 0)
total_count   = decisions.get("total", 0)
usdc_saved    = decisions.get("usdc_saved", 0.0)
patterns_cnt  = decisions.get("patterns_learned", 0)

balance     = treasury.get("balance", 0.10)
total_earned= treasury.get("total_earned", 0.0)
total_spent = treasury.get("total_spent", 0.0)
net_profit  = treasury.get("net_profit", 0.0)
mode        = treasury.get("mode", "NORMAL")

# ────────────────────────────────────────────────────────────────────────────────
# Header
# ────────────────────────────────────────────────────────────────────────────────

mode_class = {"NORMAL": "mode-normal", "DEGRADED": "mode-degraded", "EMERGENCY": "mode-emergency"}.get(mode, "mode-normal")
mode_icon  = {"NORMAL": "🟢", "DEGRADED": "🟡", "EMERGENCY": "🔴"}.get(mode, "🟢")

st.markdown(f"""
<div class="header-bar">
  <div>
    <div style="font-size:1.6rem;font-weight:800;letter-spacing:-0.02em">
      🛡️ ArcWarden <span style="color:#3b82f6">Security Oracle</span>
    </div>
    <div style="font-size:0.8rem;color:#94a3b8;margin-top:0.2rem">
      Autonomous Agent · Arc Testnet · x402 · Circle DCW · Claude AI
    </div>
  </div>
  <div style="display:flex;gap:0.75rem;align-items:center">
    <span class="mode-badge {mode_class}">{mode_icon} {mode}</span>
    <span style="font-family:'JetBrains Mono',monospace;font-size:0.75rem;color:#64748b">
      v3.0 · {datetime.now().strftime('%H:%M:%S')}
    </span>
  </div>
</div>
""", unsafe_allow_html=True)


# ────────────────────────────────────────────────────────────────────────────────
# KPI Row 1 — Decisions
# ────────────────────────────────────────────────────────────────────────────────

c1, c2, c3, c4, c5 = st.columns(5)

allow_pct = (allow_count / total_count * 100) if total_count > 0 else 0
block_pct = (block_count / total_count * 100) if total_count > 0 else 0
esc_pct   = (escalate_count / total_count * 100) if total_count > 0 else 0

with c1:
    st.markdown(f"""
    <div class="kpi-card" style="--accent-color:#10b981">
        <div class="kpi-label">✅ Allow</div>
        <div class="kpi-value">{allow_count}</div>
        <div class="kpi-sub">{allow_pct:.1f}% of total</div>
    </div>""", unsafe_allow_html=True)

with c2:
    st.markdown(f"""
    <div class="kpi-card" style="--accent-color:#ef4444">
        <div class="kpi-label">🚨 Block</div>
        <div class="kpi-value">{block_count}</div>
        <div class="kpi-sub">{block_pct:.1f}% of total</div>
    </div>""", unsafe_allow_html=True)

with c3:
    st.markdown(f"""
    <div class="kpi-card" style="--accent-color:#f59e0b">
        <div class="kpi-label">⚠️ Escalate</div>
        <div class="kpi-value">{escalate_count}</div>
        <div class="kpi-sub">{esc_pct:.1f}% · Claude AI</div>
    </div>""", unsafe_allow_html=True)

with c4:
    st.markdown(f"""
    <div class="kpi-card" style="--accent-color:#8b5cf6">
        <div class="kpi-label">💰 USDC Saved</div>
        <div class="kpi-value">${usdc_saved:.2f}</div>
        <div class="kpi-sub">by BLOCK decisions</div>
    </div>""", unsafe_allow_html=True)

with c5:
    st.markdown(f"""
    <div class="kpi-card" style="--accent-color:#3b82f6">
        <div class="kpi-label">⛓️ Arc Tx Total</div>
        <div class="kpi-value">{total_count}</div>
        <div class="kpi-sub">{patterns_cnt} patterns learned</div>
    </div>""", unsafe_allow_html=True)


# ────────────────────────────────────────────────────────────────────────────────
# KPI Row 2 — Treasury (ArcWarden P&L)
# ────────────────────────────────────────────────────────────────────────────────

st.markdown('<div class="section-title">💳 ArcWarden Economy — Real-Time P&L</div>', unsafe_allow_html=True)

t1, t2, t3, t4 = st.columns(4)

profit_color = "#10b981" if net_profit >= 0 else "#ef4444"
profit_sign  = "+" if net_profit >= 0 else ""

with t1:
    st.markdown(f"""
    <div class="kpi-card" style="--accent-color:#10b981">
        <div class="kpi-label">💵 Balance</div>
        <div class="kpi-value">${balance:.4f}</div>
        <div class="kpi-sub">USDC · Circle DCW</div>
    </div>""", unsafe_allow_html=True)

with t2:
    st.markdown(f"""
    <div class="kpi-card" style="--accent-color:#3b82f6">
        <div class="kpi-label">📈 Revenue</div>
        <div class="kpi-value">+${total_earned:.4f}</div>
        <div class="kpi-sub">from client agents</div>
    </div>""", unsafe_allow_html=True)

with t3:
    st.markdown(f"""
    <div class="kpi-card" style="--accent-color:#f59e0b">
        <div class="kpi-label">📉 Expenses</div>
        <div class="kpi-value">-${total_spent:.4f}</div>
        <div class="kpi-sub">Claude + Arc fees</div>
    </div>""", unsafe_allow_html=True)

with t4:
    st.markdown(f"""
    <div class="kpi-card" style="--accent-color:{profit_color}">
        <div class="kpi-label">🏆 Net Profit</div>
        <div class="kpi-value" style="background:linear-gradient(135deg,#fff,{profit_color});-webkit-background-clip:text;-webkit-text-fill-color:transparent">
            {profit_sign}${net_profit:.4f}
        </div>
        <div class="kpi-sub">{"✅ Profitable" if net_profit >= 0 else "⚠️ Negative"}</div>
    </div>""", unsafe_allow_html=True)


# ────────────────────────────────────────────────────────────────────────────────
# Row 3 — Flow Monitor + Service Registry
# ────────────────────────────────────────────────────────────────────────────────

col_flow, col_svc = st.columns([1, 1])

with col_flow:
    st.markdown('<div class="section-title">🌊 Flow Monitor — Splitting Detector (10 min)</div>', unsafe_allow_html=True)

    if flows_active:
        flow_html = '<div style="max-height:260px;overflow-y:auto">'
        for f in flows_active:
            ratio      = f.get("ratio_vs_avg", 0)
            total      = f.get("total_amount", 0)
            count      = f.get("tx_count", 0)
            dest       = f.get("destination", "")[:14]
            agent_raw  = f.get("agent_id", "")
            agent_short = agent_raw.replace("agent_", "")[:12]

            if ratio > 15:
                color_icon = "🔴"
                row_cls    = "danger"
                ratio_color = "#ef4444"
            elif ratio > 8:
                color_icon = "🟡"
                row_cls    = "warning"
                ratio_color = "#f59e0b"
            else:
                color_icon = "🟢"
                row_cls    = ""
                ratio_color = "#10b981"

            flow_html += f"""
            <div class="flow-row {row_cls}">
              <div>
                <span style="color:#e2e8f0;font-weight:600">{color_icon} {agent_short}</span>
                <span style="color:#64748b"> → </span>
                <span style="color:#93c5fd">{dest}…</span>
              </div>
              <div style="display:flex;gap:1.2rem;align-items:center">
                <span style="color:#f1f5f9">${total:.4f}</span>
                <span style="color:#94a3b8">{count} tx</span>
                <span style="color:{ratio_color};font-weight:700">{ratio:.0f}×</span>
              </div>
            </div>"""
        flow_html += '</div>'
        st.markdown(flow_html, unsafe_allow_html=True)
    else:
        st.markdown("""
        <div style="background:#111827;border:1px solid rgba(59,130,246,0.1);border-radius:12px;
                    padding:1.5rem;color:#475569;text-align:center;font-size:0.83rem">
            No active flows in the last 10 min.<br>
            <span style="font-size:0.75rem">Launch the simulation to see splitting patterns emerge.</span>
        </div>""", unsafe_allow_html=True)

with col_svc:
    st.markdown('<div class="section-title">🏪 Service Registry — Destination Reputation</div>', unsafe_allow_html=True)

    TRUST_ICONS = {
        "VERIFIED":   ("✅", "verified"),
        "NEUTRAL":    ("⬜", ""),
        "SUSPICIOUS": ("⚠️", "suspicious"),
        "MALICIOUS":  ("🚨", "malicious"),
    }

    if services_top:
        svc_html = '<div style="max-height:220px;overflow-y:auto">'
        for svc in services_top:
            trust      = svc.get("trust", "NEUTRAL")
            icon, cls  = TRUST_ICONS.get(trust, ("❓", ""))
            name       = svc.get("name") or (svc["address"][:16] + "…")
            cat        = svc.get("category", "unknown")
            recv       = svc.get("total_received_usdc", 0)
            payers     = svc.get("unique_payers", 0)
            complaints = svc.get("complaints", 0)
            complaint_color = "#ef4444" if complaints > 0 else "#64748b"

            svc_html += f"""
            <div class="svc-row {cls}">
              <div>
                <span style="font-weight:600;color:#e2e8f0">{icon} {name}</span>
                <span style="color:#64748b;font-size:0.72rem;margin-left:0.5rem">{cat}</span>
              </div>
              <div style="display:flex;gap:1rem;align-items:center;font-size:0.75rem">
                <span style="color:#10b981">${recv:.4f}</span>
                <span style="color:#94a3b8">{payers}p</span>
                <span style="color:{complaint_color};font-weight:700">{complaints}⚠</span>
              </div>
            </div>"""
        svc_html += '</div>'
        st.markdown(svc_html, unsafe_allow_html=True)
    else:
        st.markdown("""
        <div style="background:#111827;border:1px solid rgba(139,92,246,0.1);border-radius:12px;
                    padding:1.5rem;color:#475569;text-align:center;font-size:0.83rem">
            No services tracked yet.<br>
            <span style="font-size:0.75rem">Starts populating once /evaluate is called.</span>
        </div>""", unsafe_allow_html=True)

    # Demo complaint button
    st.markdown('<div style="margin-top:0.6rem"></div>', unsafe_allow_html=True)
    if st.button("🚨 Simuler une plainte (demo)", key="btn_complain", use_container_width=True):
        # Target the first non-VERIFIED service, or the first result
        target = None
        for svc in services_top:
            if svc.get("trust") not in ("VERIFIED", "MALICIOUS"):
                target = svc["address"]
                break
        if not target and services_top:
            target = services_top[-1]["address"]

        if target:
            try:
                resp = httpx.post(
                    f"{API_URL}/services/complain",
                    params={"agent_id": "demo_judge", "service_address": target,
                            "reason": "demo_complaint_for_judges"},
                    timeout=5.0,
                )
                data = resp.json()
                new_trust = data.get("new_trust_level", "?")
                st.success(f"Complaint filed → trust now **{new_trust}**. Accumulate 5 to reach MALICIOUS.")
            except Exception as e:
                st.error(f"API unreachable: {e}")
        else:
            st.info("No eligible service to complain about yet.")

# ────────────────────────────────────────────────────────────────────────────────
# Row 4 — Live Feed + Risk Distribution
# ────────────────────────────────────────────────────────────────────────────────

col_feed, col_chart = st.columns([3, 2])

with col_feed:
    st.markdown('<div class="section-title">⚡ Live Decision Feed</div>', unsafe_allow_html=True)

    feed_html = '<div class="decision-feed">'
    for row in recent_rows[:20]:
        dec   = row.get("decision", "?")
        agent = row.get("agent_id", "?")
        atype = row.get("action_type", "?")
        amt   = row.get("amount_usdc", 0)
        R     = row.get("risk_score", 0)
        ms    = row.get("processing_time_ms", 0)
        ts    = row.get("timestamp", "")[:19]
        arc   = row.get("arc_tx_hash", "")[:12]

        badge_cls = {"ALLOW": "badge-allow", "BLOCK": "badge-block", "ESCALATE": "badge-esc"}.get(dec, "badge-allow")
        icon = {"ALLOW": "✅", "BLOCK": "🚨", "ESCALATE": "⚠️"}.get(dec, "❓")

        feed_html += f"""
        <div class="feed-item">
          <span class="badge {badge_cls}">{icon} {dec}</span>
          <span style="color:#94a3b8;min-width:100px">{agent[:14]}</span>
          <span style="color:#64748b;min-width:80px">{atype[:12]}</span>
          <span style="color:#f1f5f9;min-width:60px">${amt:.3f}</span>
          <span style="color:#64748b">R={R:.3f}</span>
          <span style="color:#475569;margin-left:auto;font-size:0.7rem">{ms}ms · {arc}...</span>
        </div>"""

    if not recent_rows:
        feed_html += '<div style="color:#64748b;padding:1rem;text-align:center">No decisions yet — run simulation to start</div>'

    feed_html += '</div>'
    st.markdown(feed_html, unsafe_allow_html=True)

with col_chart:
    st.markdown('<div class="section-title">📊 Risk Score Distribution</div>', unsafe_allow_html=True)

    if recent_rows:
        scores = [r.get("risk_score", 0) for r in recent_rows]
        fig = go.Figure()
        fig.add_trace(go.Histogram(
            x=scores,
            nbinsx=20,
            marker=dict(
                color=scores,
                colorscale=[[0, "#10b981"], [0.35, "#10b981"], [0.35, "#f59e0b"],
                            [0.65, "#f59e0b"], [0.65, "#ef4444"], [1, "#ef4444"]],
                line=dict(width=0),
            ),
            hovertemplate="Risk: %{x:.2f}<br>Count: %{y}<extra></extra>",
        ))
        # Threshold lines
        fig.add_vline(x=0.35, line_dash="dash", line_color="#f59e0b", line_width=1, opacity=0.7)
        fig.add_vline(x=0.65, line_dash="dash", line_color="#ef4444", line_width=1, opacity=0.7)
        fig.update_layout(
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(17,24,39,0.5)",
            font=dict(color="#94a3b8", family="Inter"),
            margin=dict(l=10, r=10, t=10, b=30),
            height=230,
            showlegend=False,
            xaxis=dict(title="Risk Score", gridcolor="rgba(255,255,255,0.05)", range=[0, 1]),
            yaxis=dict(title="Count",      gridcolor="rgba(255,255,255,0.05)"),
        )
        st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
    else:
        st.markdown("""
        <div style="background:#111827;border:1px solid rgba(59,130,246,0.1);border-radius:12px;
                    height:230px;display:flex;align-items:center;justify-content:center;color:#475569;">
            Run simulation to see distribution
        </div>""", unsafe_allow_html=True)


# ────────────────────────────────────────────────────────────────────────────────
# Row 4 — MemoClaw Patterns + Treasury Timeline
# ────────────────────────────────────────────────────────────────────────────────

col_pat, col_treas = st.columns([2, 3])

with col_pat:
    st.markdown('<div class="section-title">🧠 MemoClaw — Attack Patterns</div>', unsafe_allow_html=True)

    if patterns_raw:
        for pat in patterns_raw:
            sig = pat.get("signature", "unknown")[:40]
            wt  = pat.get("risk_weight", 0)
            occ = pat.get("occurrences", 0)
            bar_width = int(wt * 100)
            st.markdown(f"""
            <div class="pattern-row">
              <div>
                <div style="font-family:'JetBrains Mono',monospace;font-size:0.72rem;color:#e2e8f0">{sig}</div>
                <div style="margin-top:0.3rem;background:rgba(139,92,246,0.1);border-radius:4px;height:4px;position:relative">
                  <div style="position:absolute;left:0;top:0;height:100%;width:{bar_width}%;background:#8b5cf6;border-radius:4px"></div>
                </div>
              </div>
              <div style="text-align:right;margin-left:1rem">
                <div style="color:#8b5cf6;font-weight:700;font-size:0.85rem">{wt:.2f}</div>
                <div style="color:#64748b;font-size:0.7rem">×{occ}</div>
              </div>
            </div>""", unsafe_allow_html=True)
    else:
        st.markdown("""
        <div style="color:#64748b;font-size:0.85rem;padding:1rem;background:#111827;
                    border-radius:12px;border:1px solid rgba(139,92,246,0.1)">
            No patterns learned yet — run simulation to populate MemoClaw
        </div>""", unsafe_allow_html=True)

with col_treas:
    st.markdown('<div class="section-title">💳 Treasury Timeline</div>', unsafe_allow_html=True)

    if treasury_log:
        df = pd.DataFrame(treasury_log)
        df["timestamp"] = pd.to_datetime(df["timestamp"])
        df["signed_amount"] = df.apply(
            lambda r: r["amount_usdc"] if r["type"] == "revenue" else -r["amount_usdc"], axis=1
        )
        df["cumulative"] = df["signed_amount"].cumsum()

        fig2 = go.Figure()
        colors = ["#10b981" if t == "revenue" else "#ef4444" for t in df["type"]]
        fig2.add_trace(go.Bar(
            x=df["timestamp"], y=df["signed_amount"],
            marker_color=colors, name="Transactions",
            hovertemplate="%{x}<br>%{y:+.6f} USDC<extra></extra>",
        ))
        fig2.add_trace(go.Scatter(
            x=df["timestamp"], y=df["cumulative"],
            mode="lines", name="Cumulative P&L",
            line=dict(color="#3b82f6", width=2),
            hovertemplate="%{x}<br>P&L: %{y:+.6f} USDC<extra></extra>",
        ))
        fig2.update_layout(
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(17,24,39,0.5)",
            font=dict(color="#94a3b8", family="Inter"),
            margin=dict(l=10, r=10, t=10, b=30),
            height=230,
            showlegend=True,
            legend=dict(
                orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1,
                font=dict(size=10), bgcolor="rgba(0,0,0,0)",
            ),
            xaxis=dict(gridcolor="rgba(255,255,255,0.05)"),
            yaxis=dict(gridcolor="rgba(255,255,255,0.05)", tickformat="+.4f"),
            barmode="relative",
        )
        st.plotly_chart(fig2, use_container_width=True, config={"displayModeBar": False})
    else:
        st.markdown("""
        <div style="background:#111827;border:1px solid rgba(59,130,246,0.1);border-radius:12px;
                    height:230px;display:flex;align-items:center;justify-content:center;color:#475569;">
            No treasury events yet
        </div>""", unsafe_allow_html=True)


# ────────────────────────────────────────────────────────────────────────────────
# Row 5 — Arc Transactions Table + Simulate Button
# ────────────────────────────────────────────────────────────────────────────────

col_arc, col_sim = st.columns([3, 1])

with col_arc:
    st.markdown('<div class="section-title">⛓️ Arc Onchain Transactions — Last 10 Decisions</div>', unsafe_allow_html=True)

    if recent_rows:
        df_dec = pd.DataFrame(recent_rows[:10])
        display_cols = ["timestamp", "agent_id", "action_type", "amount_usdc", "decision", "risk_score", "arc_tx_hash", "processing_time_ms"]
        avail = [c for c in display_cols if c in df_dec.columns]
        df_show = df_dec[avail].copy()
        if "arc_tx_hash" in df_show.columns:
            df_show["arc_tx_hash"] = df_show["arc_tx_hash"].str[:20] + "..."
        if "timestamp" in df_show.columns:
            df_show["timestamp"] = pd.to_datetime(df_show["timestamp"]).dt.strftime("%H:%M:%S")
        if "risk_score" in df_show.columns:
            df_show["risk_score"] = df_show["risk_score"].round(3)
        if "amount_usdc" in df_show.columns:
            df_show["amount_usdc"] = df_show["amount_usdc"].round(4)

        st.dataframe(
            df_show,
            use_container_width=True,
            height=220,
            hide_index=True,
        )
    else:
        st.markdown("""
        <div style="background:#111827;border:1px solid rgba(59,130,246,0.1);border-radius:12px;
                    padding:1.5rem;color:#475569;text-align:center;font-size:0.85rem;">
            No Arc transactions yet · Start simulation below
        </div>""", unsafe_allow_html=True)

with col_sim:
    st.markdown('<div class="section-title">🚀 Simulation</div>', unsafe_allow_html=True)
    st.markdown("""
    <div style="background:#111827;border:1px solid rgba(59,130,246,0.15);border-radius:12px;
                padding:1rem;margin-bottom:0.75rem;font-size:0.78rem;color:#94a3b8;line-height:1.6">
        <b style="color:#e2e8f0">10 agents · 70+ tx</b><br>
        • 5 normal agents ✅<br>
        • 1 spammer ⚠️<br>
        • 1 anomalous ⚠️<br>
        • 2 attackers 🚨<br>
        • 1 learner 🔄
    </div>""", unsafe_allow_html=True)

    if st.button("🚀 Launch Simulation", key="sim_btn", use_container_width=True):
        try:
            resp = httpx.post(f"{API_URL}/simulate", timeout=5.0)
            if resp.status_code == 200:
                st.success("✅ Simulation started!")
            else:
                st.error(f"API error: {resp.status_code}")
        except Exception as e:
            st.error(f"Cannot reach API: {e}")
            st.info("Make sure ArcWarden is running:\n`uvicorn main:app --reload`")

    st.markdown("""
    <div style="margin-top:0.5rem;font-size:0.72rem;color:#475569;text-align:center">
        Results appear in 2s auto-refresh
    </div>""", unsafe_allow_html=True)


# ────────────────────────────────────────────────────────────────────────────────
# Footer
# ────────────────────────────────────────────────────────────────────────────────

st.markdown("""
<div style="margin-top:2rem;padding:1rem;border-top:1px solid rgba(59,130,246,0.1);
            text-align:center;color:#475569;font-size:0.72rem">
    <span style="color:#3b82f6;font-weight:700">ArcWarden v3.0</span> ·
    Hackathon: Agentic Economy on ARC · lablab.ai ·
    <i>"ArcWarden is not a firewall. It's an agent that gets paid to protect other agents."</i>
</div>""", unsafe_allow_html=True)


# ────────────────────────────────────────────────────────────────────────────────
# Ecosystem Status
# ────────────────────────────────────────────────────────────────────────────────
st.markdown('<div class="section-title">🤖 Autonomous Ecosystem</div>', unsafe_allow_html=True)
agents = ecosystem.get("agents", {})
if agents:
    eco_rows = []
    for _, row in agents.items():
        eco_rows.append(
            {
                "agent_id": row.get("agent_id"),
                "status": row.get("status"),
                "balance_usdc": row.get("balance_usdc"),
                "transactions": row.get("transactions"),
                "last_decision": row.get("last_decision"),
                "observe_only": row.get("observe_only"),
            }
        )
    st.dataframe(pd.DataFrame(eco_rows), use_container_width=True, hide_index=True)
else:
    st.markdown(
        """
        <div style="background:#111827;border:1px solid rgba(59,130,246,0.1);border-radius:12px;
                    padding:1rem;color:#64748b;text-align:center;">
            Ecosystem not available yet
        </div>
        """,
        unsafe_allow_html=True,
    )
