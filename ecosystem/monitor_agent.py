import json
from datetime import datetime, timezone
from pathlib import Path

from loguru import logger

from config import settings
from ecosystem.base_agent import BaseAutonomousAgent


class MonitorAgent(BaseAutonomousAgent):
    async def run_cycle(self):
        if self._client is None:
            return
        stats = (await self._client.get(f"{self.base_url}/stats")).json()
        treasury = (await self._client.get(f"{self.base_url}/treasury")).json()
        card = (await self._client.get(f"{self.base_url}/.well-known/agent-card")).json()

        protected = float(stats.get("decisions", {}).get("usdc_saved", 0.0))
        security_cost = float(treasury.get("total_spent", 0.0))
        roi = (protected / security_cost) if security_cost > 0 else 0.0
        payload = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "stats": stats,
            "treasury": treasury,
            "agent_card": card,
            "roi": roi,
        }
        metrics_path = Path(settings.ecosystem_metrics_path)
        metrics_path.parent.mkdir(parents=True, exist_ok=True)
        metrics_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

        allow = stats.get("decisions", {}).get("allow", 0)
        block = stats.get("decisions", {}).get("block", 0)
        if (block > allow * 2) and (allow + block > 10):
            logger.warning("[agent_monitor] anomaly detected: BLOCK ratio spike")

