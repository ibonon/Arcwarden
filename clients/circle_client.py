"""
ArcWarden v3.0 — Circle Client
Circle Developer-Controlled Wallets REST API wrapper (async httpx)
"""
import httpx
from loguru import logger
from config import settings


CIRCLE_BASE_URL = "https://api.circle.com/v1"


class CircleClient:
    """Async httpx wrapper for Circle Developer-Controlled Wallets API."""

    def __init__(self):
        self.api_key = settings.circle_api_key
        self.wallet_id = settings.arcwarden_wallet_id
        self.demo_mode = settings.demo_mode
        self._simulated_balances: dict[str, float] = {
            self.wallet_id: settings.initial_balance_usdc
        }

    async def get_wallet_balance(self, wallet_id: str | None = None) -> float:
        """Return USDC balance of the requested wallet."""
        target_wallet_id = wallet_id or self.wallet_id
        if self.demo_mode or self.api_key == "demo_key":
            if target_wallet_id not in self._simulated_balances:
                self._simulated_balances[target_wallet_id] = settings.initial_balance_usdc
            return self._simulated_balances[target_wallet_id]

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(
                    f"{CIRCLE_BASE_URL}/developer/wallets/{target_wallet_id}/balances",
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Content-Type": "application/json",
                    },
                )
                resp.raise_for_status()
                data = resp.json()
                # Parse USDC balance from Circle response
                balances = data.get("data", {}).get("tokenBalances", [])
                for bal in balances:
                    if bal.get("token", {}).get("symbol") == "USDC":
                        return float(bal.get("amount", 0))
                return 0.0
        except Exception as e:
            logger.warning(f"[CIRCLE] Balance fetch failed: {e} — returning simulated balance")
            if target_wallet_id not in self._simulated_balances:
                self._simulated_balances[target_wallet_id] = settings.initial_balance_usdc
            return self._simulated_balances[target_wallet_id]

    async def transfer_usdc(
        self,
        destination_address: str,
        amount_usdc: float,
        description: str = "",
        source_wallet_id: str | None = None,
        user_id: str = "arcwarden",
    ) -> dict:
        """Transfer USDC from a Circle wallet to destination."""
        target_wallet_id = source_wallet_id or self.wallet_id
        if self.demo_mode or self.api_key == "demo_key":
            if target_wallet_id not in self._simulated_balances:
                self._simulated_balances[target_wallet_id] = settings.initial_balance_usdc
            self._simulated_balances[target_wallet_id] = max(
                0.0, self._simulated_balances[target_wallet_id] - amount_usdc
            )
            logger.info(f"[CIRCLE] DEMO transfer: ${amount_usdc:.6f} → {destination_address[:12]}... ({description})")
            return {
                "status": "complete",
                "demo": True,
                "amount": amount_usdc,
                "source_wallet_id": target_wallet_id,
                "txHash": f"0xdemo_{abs(hash((target_wallet_id, destination_address, amount_usdc))) :x}",
            }

        try:
            import uuid
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(
                    f"{CIRCLE_BASE_URL}/developer/transactions/transfer",
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "idempotencyKey": str(uuid.uuid4()),
                        "sourceWalletId": target_wallet_id,
                        "destinationAddress": destination_address,
                        "amounts": [str(amount_usdc)],
                        "tokenId": "usdc",
                        "blockchain": "ARC-TESTNET",
                        "userId": user_id,
                    },
                )
                resp.raise_for_status()
                return resp.json().get("data", {})
        except Exception as e:
            logger.error(f"[CIRCLE] Transfer failed: {e}")
            return {"status": "failed", "error": str(e)}

    def add_revenue(self, amount: float):
        """Record incoming revenue in demo mode."""
        if self.demo_mode:
            if self.wallet_id not in self._simulated_balances:
                self._simulated_balances[self.wallet_id] = settings.initial_balance_usdc
            self._simulated_balances[self.wallet_id] += amount

    def spend(self, amount: float):
        """Record outgoing spend in demo mode."""
        if self.demo_mode:
            if self.wallet_id not in self._simulated_balances:
                self._simulated_balances[self.wallet_id] = settings.initial_balance_usdc
            self._simulated_balances[self.wallet_id] = max(
                0.0, self._simulated_balances[self.wallet_id] - amount
            )


circle_client = CircleClient()
