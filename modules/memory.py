"""
ArcWarden v3.0 — MemoClaw (Memory Layer)
aiosqlite-based persistent memory with pattern learning
"""
import asyncio
import aiosqlite
import hashlib
import json
from datetime import datetime, timedelta
from functools import lru_cache
from typing import Optional
from loguru import logger
from config import settings


class MemoClaw:
    """Persistent memory layer — tracks agents, patterns, decisions, attacks."""

    def __init__(self):
        self.db_path = settings.db_path
        self._db: Optional[aiosqlite.Connection] = None
        self._lock = asyncio.Lock()
        # LRU cache for top attack patterns (refreshed every 60s)
        self._pattern_cache: dict[str, float] = {}

    async def initialize(self):
        """Initialize DB + schema."""
        import os
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        self._db = await aiosqlite.connect(self.db_path)
        self._db.row_factory = aiosqlite.Row
        with open("db/schema.sql", "r") as f:
            schema = f.read()
        await self._db.executescript(schema)
        await self._db.commit()
        await self._refresh_pattern_cache()
        logger.info("[MEMOCLAW] Initialized — database ready")

    async def close(self):
        if self._db:
            await self._db.close()

    # ────────────────────────────────────────────────────────────────────────────
    # Agent Profile
    # ────────────────────────────────────────────────────────────────────────────

    async def get_agent(self, agent_id: str) -> dict:
        """Return agent profile or empty default."""
        async with self._lock:
            async with self._db.execute(
                "SELECT * FROM agents WHERE agent_id = ?", (agent_id,)
            ) as cursor:
                row = await cursor.fetchone()
                if row:
                    return dict(row)
                return {
                    "agent_id": agent_id,
                    "wallet_address": "0x0000000000000000000000000000000000000000",
                    "trust_score": 0.5,
                    "tx_count": 0,
                    "avg_amount_usdc": 0.0,
                    "total_blocked": 0,
                }

    async def ensure_agent(self, agent_id: str, wallet_address: str = "0x0000000000000000000000000000000000000000"):
        """Insert agent if not exists."""
        async with self._lock:
            await self._db.execute(
                """INSERT OR IGNORE INTO agents (agent_id, wallet_address)
                   VALUES (?, ?)""",
                (agent_id, wallet_address),
            )
            await self._db.commit()

    async def update_agent_allow(self, agent_id: str, amount_usdc: float):
        """Update trust score and stats after ALLOW."""
        agent = await self.get_agent(agent_id)
        tx_count = agent["tx_count"] + 1
        avg = (agent["avg_amount_usdc"] * agent["tx_count"] + amount_usdc) / tx_count
        trust_gain = 0.01 if tx_count < 10 else 0.005
        new_trust = min(0.90, agent["trust_score"] + trust_gain)
        async with self._lock:
            await self._db.execute(
                """UPDATE agents
                   SET tx_count = ?, avg_amount_usdc = ?, trust_score = ?, last_seen = CURRENT_TIMESTAMP
                   WHERE agent_id = ?""",
                (tx_count, avg, new_trust, agent_id),
            )
            await self._db.commit()

    async def penalize_risky_allow(self, agent_id: str, amount_usdc: float):
        """Penalize trust when a risky action passed as ALLOW."""
        agent = await self.get_agent(agent_id)
        new_trust = max(0.01, agent["trust_score"] - 0.25)
        async with self._lock:
            await self._db.execute(
                """UPDATE agents
                   SET trust_score = ?, total_blocked = total_blocked + 1, last_seen = CURRENT_TIMESTAMP
                   WHERE agent_id = ?""",
                (new_trust, agent_id),
            )
            await self._db.commit()

    async def update_agent_block(self, agent_id: str):
        """Reduce trust score after BLOCK."""
        agent = await self.get_agent(agent_id)
        new_trust = max(0.01, agent["trust_score"] - 0.15)
        new_blocked = agent["total_blocked"] + 1
        async with self._lock:
            await self._db.execute(
                """UPDATE agents
                   SET trust_score = ?, total_blocked = ?, last_seen = CURRENT_TIMESTAMP
                   WHERE agent_id = ?""",
                (new_trust, new_blocked, agent_id),
            )
            await self._db.commit()

    # ────────────────────────────────────────────────────────────────────────────
    # Pattern Detection
    # ────────────────────────────────────────────────────────────────────────────

    def _make_pattern_id(self, action_type: str, dest_prefix: str, amount_range: str) -> str:
        raw = f"{action_type}:{dest_prefix}:{amount_range}"
        return hashlib.sha256(raw.encode()).hexdigest()[:16]

    async def check_pattern(self, action_type: str, destination: str, amount_usdc: float) -> float:
        """Return extra risk weight if a known attack pattern matches. Uses cache."""
        dest_prefix = destination[:8] if destination else "0x000000"
        amount_range = "high" if amount_usdc > 1.0 else "low"
        pattern_id = self._make_pattern_id(action_type, dest_prefix, amount_range)
        return self._pattern_cache.get(pattern_id, 0.0)

    async def record_attack_pattern(self, action_type: str, destination: str, amount_usdc: float):
        """Register or reinforce an attack pattern."""
        dest_prefix = destination[:8] if destination else "0x000000"
        amount_range = "high" if amount_usdc > 1.0 else "low"
        pattern_id = self._make_pattern_id(action_type, dest_prefix, amount_range)
        signature = f"{action_type}|{dest_prefix}|{amount_range}"

        async with self._lock:
            async with self._db.execute(
                "SELECT risk_weight, occurrences FROM patterns WHERE pattern_id = ?",
                (pattern_id,),
            ) as cursor:
                row = await cursor.fetchone()

            if row:
                new_weight = min(0.95, row["risk_weight"] + 0.05)
                new_occ = row["occurrences"] + 1
                await self._db.execute(
                    """UPDATE patterns
                       SET risk_weight = ?, occurrences = ?, last_seen = CURRENT_TIMESTAMP
                       WHERE pattern_id = ?""",
                    (new_weight, new_occ, pattern_id),
                )
            else:
                await self._db.execute(
                    """INSERT INTO patterns (pattern_id, signature, risk_weight, occurrences)
                       VALUES (?, ?, 0.35, 1)""",
                    (pattern_id, signature),
                )
            await self._db.commit()

        # Refresh cache
        await self._refresh_pattern_cache()

    async def _refresh_pattern_cache(self):
        """Refresh in-memory cache with top 20 patterns."""
        async with self._db.execute(
            "SELECT pattern_id, risk_weight FROM patterns ORDER BY risk_weight DESC LIMIT 20"
        ) as cursor:
            rows = await cursor.fetchall()
        self._pattern_cache = {row["pattern_id"]: row["risk_weight"] for row in rows}

    # ────────────────────────────────────────────────────────────────────────────
    # Decision Logging
    # ────────────────────────────────────────────────────────────────────────────

    async def log_decision(
        self,
        agent_id: str,
        action_type: str,
        amount_usdc: float,
        destination: str,
        action_hash: str,
        decision: str,
        risk_score: float,
        confidence: float,
        rules_triggered: list[str],
        arc_tx_hash: str,
        arcwarden_mode: str,
        processing_time_ms: int,
    ):
        async with self._lock:
            await self._db.execute(
                """INSERT INTO decisions
                   (agent_id, action_type, amount_usdc, destination, action_hash,
                    decision, risk_score, confidence, rules_triggered,
                    arc_tx_hash, arcwarden_mode, processing_time_ms)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    agent_id, action_type, amount_usdc, destination, action_hash,
                    decision, risk_score, confidence, json.dumps(rules_triggered),
                    arc_tx_hash, arcwarden_mode, processing_time_ms,
                ),
            )
            await self._db.commit()

    async def log_attack(self, pattern_id: str, agent_id: str, amount_usdc: float):
        async with self._lock:
            await self._db.execute(
                """INSERT INTO attacks (pattern_id, agent_id, amount_attempted_usdc, amount_saved_usdc)
                   VALUES (?, ?, ?, ?)""",
                (pattern_id, agent_id, amount_usdc, amount_usdc),
            )
            await self._db.commit()

    # ────────────────────────────────────────────────────────────────────────────
    # Dashboard Queries
    # ────────────────────────────────────────────────────────────────────────────

    async def get_recent_decisions(self, limit: int = 50) -> list[dict]:
        async with self._db.execute(
            "SELECT * FROM decisions ORDER BY timestamp DESC LIMIT ?", (limit,)
        ) as cursor:
            rows = await cursor.fetchall()
        return [dict(r) for r in rows]

    async def get_stats(self) -> dict:
        async with self._db.execute(
            "SELECT decision, COUNT(*) as cnt FROM decisions GROUP BY decision"
        ) as cursor:
            rows = await cursor.fetchall()
        counts = {r["decision"]: r["cnt"] for r in rows}

        async with self._db.execute(
            "SELECT COALESCE(SUM(amount_saved_usdc), 0) as saved FROM attacks"
        ) as cursor:
            saved = (await cursor.fetchone())["saved"]

        async with self._db.execute(
            "SELECT COUNT(*) as cnt FROM patterns"
        ) as cursor:
            pattern_count = (await cursor.fetchone())["cnt"]

        return {
            "allow": counts.get("ALLOW", 0),
            "block": counts.get("BLOCK", 0),
            "escalate": counts.get("ESCALATE", 0),
            "total": sum(counts.values()),
            "usdc_saved": saved,
            "patterns_learned": pattern_count,
        }

    async def get_top_patterns(self, limit: int = 5) -> list[dict]:
        async with self._db.execute(
            "SELECT * FROM patterns ORDER BY risk_weight DESC LIMIT ?", (limit,)
        ) as cursor:
            rows = await cursor.fetchall()
        return [dict(r) for r in rows]

    async def get_all_agents(self) -> list[dict]:
        async with self._db.execute(
            "SELECT * FROM agents ORDER BY tx_count DESC"
        ) as cursor:
            rows = await cursor.fetchall()
        return [dict(r) for r in rows]

    async def log_episode(
        self,
        agent_id: str,
        action_type: str,
        decision: str,
        risk_score: float,
        policy_source: str,
        outcome_label: str = "unknown",
        notes: str = "",
    ):
        async with self._lock:
            await self._db.execute(
                """INSERT INTO episodic_memory
                   (agent_id, action_type, decision, risk_score, policy_source, outcome_label, notes)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (agent_id, action_type, decision, risk_score, policy_source, outcome_label, notes),
            )
            await self._db.commit()

    async def get_recent_episodes(self, limit: int = 200) -> list[dict]:
        async with self._db.execute(
            "SELECT * FROM episodic_memory ORDER BY timestamp DESC LIMIT ?",
            (limit,),
        ) as cursor:
            rows = await cursor.fetchall()
        return [dict(r) for r in rows]

    async def record_policy_update(
        self,
        allow_threshold: float,
        block_threshold: float,
        rationale: str,
        source: str = "self_critique",
    ):
        async with self._lock:
            await self._db.execute(
                """INSERT INTO policy_updates
                   (allow_threshold, block_threshold, rationale, source)
                   VALUES (?, ?, ?, ?)""",
                (allow_threshold, block_threshold, rationale, source),
            )
            await self._db.commit()

    async def get_latest_policy_update(self) -> dict | None:
        async with self._db.execute(
            "SELECT * FROM policy_updates ORDER BY created_at DESC LIMIT 1"
        ) as cursor:
            row = await cursor.fetchone()
        return dict(row) if row else None

    # ────────────────────────────────────────────────────────────────────────────
    # Consolidation (called every 60s by Agent Core)
    # ────────────────────────────────────────────────────────────────────────────

    async def consolidate_patterns(self):
        """Decay old patterns, refresh cache."""
        cutoff = (datetime.utcnow() - timedelta(days=7)).isoformat()
        async with self._lock:
            await self._db.execute(
                """UPDATE patterns
                   SET risk_weight = MAX(0.05, risk_weight - 0.01)
                   WHERE last_seen < ?""",
                (cutoff,),
            )
            await self._db.commit()
        await self._refresh_pattern_cache()
        logger.debug("[MEMOCLAW] Pattern consolidation complete")


memory = MemoClaw()
