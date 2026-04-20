"""
ArcWarden v3.0 — Arc Client
web3.py wrapper for Arc EVM-compatible L1 testnet
"""
import asyncio
import hashlib
import time
from typing import Optional
from loguru import logger
from config import settings

try:
    from web3 import Web3
    from eth_account import Account
    WEB3_AVAILABLE = True
except ImportError:
    WEB3_AVAILABLE = False
    logger.warning("[ARC] web3.py not available — demo mode active")


class ArcClient:
    """Async wrapper around Arc L1 EVM-compatible testnet."""

    def __init__(self):
        self.rpc_url = settings.arc_rpc_url
        self.chain_id = settings.arc_chain_id
        self.demo_mode = settings.demo_mode
        self._w3: Optional[object] = None
        self._tx_counter = 0
        self._nonce_lock = asyncio.Lock()
        self._used_payment_hashes: set[str] = set()
        self._usdc_token = settings.arc_usdc_token_address
        self._signer_private_key = settings.arc_signer_private_key
        self._signer_address = settings.arc_signer_address

    async def initialize(self):
        if self.demo_mode or not WEB3_AVAILABLE:
            logger.info("[ARC] Running in DEMO mode — transactions simulated")
            return
        try:
            self._w3 = Web3(Web3.HTTPProvider(self.rpc_url))
            if self._w3.is_connected():
                logger.info(f"[ARC] Connected to Arc testnet (chain_id={self.chain_id})")
                if not self._signer_private_key:
                    logger.warning("[ARC] Missing ARC_SIGNER_PRIVATE_KEY — falling back to demo mode")
                    self.demo_mode = True
                elif not self._signer_address:
                    self._signer_address = Account.from_key(self._signer_private_key).address
            else:
                logger.warning("[ARC] Cannot connect — falling back to demo mode")
                self.demo_mode = True
        except Exception as e:
            logger.warning(f"[ARC] Connection failed ({e}) — demo mode active")
            self.demo_mode = True

    @staticmethod
    def _decode_erc20_transfer_input(data_hex: str) -> tuple[str, int] | None:
        if not data_hex or data_hex == "0x":
            return None
        payload = data_hex[2:] if data_hex.startswith("0x") else data_hex
        if len(payload) < 8 + 64 + 64:
            return None
        selector = payload[:8].lower()
        if selector != "a9059cbb":
            return None
        recipient_slot = payload[8:8 + 64]
        amount_slot = payload[8 + 64:8 + 64 + 64]
        recipient = f"0x{recipient_slot[-40:]}"
        amount = int(amount_slot, 16)
        return recipient, amount

    async def _await_confirmations(self, tx_hash: str) -> bool:
        if self._w3 is None:
            return False
        loop = asyncio.get_running_loop()
        deadline = time.time() + settings.arc_receipt_timeout_s
        target_conf = max(1, settings.arc_required_confirmations)
        while time.time() < deadline:
            try:
                receipt = await loop.run_in_executor(None, self._w3.eth.get_transaction_receipt, tx_hash)
                if not receipt or int(receipt.get("status", 0)) != 1:
                    await asyncio.sleep(1.0)
                    continue
                tx_block = int(receipt.get("blockNumber", 0))
                latest_block = await loop.run_in_executor(None, self._w3.eth.block_number)
                if latest_block - tx_block + 1 >= target_conf:
                    return True
            except Exception:
                pass
            await asyncio.sleep(1.0)
        return False

    async def verify_payment(self, tx_hash: str, expected_amount_usdc: float, to_address: str) -> bool:
        """Verify that a payment transaction exists and has correct amount/recipient."""
        if self.demo_mode:
            # In demo mode, always accept payment headers
            return True
        if self._w3 is None:
            return False
        if tx_hash in self._used_payment_hashes:
            logger.warning(f"[ARC] Reused payment hash rejected: {tx_hash}")
            return False
        try:
            loop = asyncio.get_running_loop()
            tx = await loop.run_in_executor(None, self._w3.eth.get_transaction, tx_hash)
            if not tx:
                return False
            confirmed = await self._await_confirmations(tx_hash)
            if not confirmed:
                logger.warning(f"[ARC] Payment tx not confirmed: {tx_hash}")
                return False

            min_units = int(expected_amount_usdc * 1_000_000)
            tx_to = (tx.get("to") or "").lower()
            expected_to = to_address.lower()

            # Prefer strict ERC20 USDC transfer validation when token is configured.
            if self._usdc_token:
                if tx_to != self._usdc_token.lower():
                    return False
                decoded = self._decode_erc20_transfer_input(tx.get("input", ""))
                if not decoded:
                    return False
                recipient, amount = decoded
                valid = recipient.lower() == expected_to and amount >= min_units
            else:
                # Fallback: native transfer validation
                value = int(tx.get("value", 0))
                valid = tx_to == expected_to and value >= min_units

            if valid:
                self._used_payment_hashes.add(tx_hash)
            return valid
        except Exception as e:
            logger.warning(f"[ARC] Payment verification failed: {e}")
            return False

    async def log_decision_onchain(self, action_hash: str, decision: str, risk_score: float) -> str:
        """Log a decision as a transaction on Arc testnet. Returns tx hash."""
        if self.demo_mode:
            # Generate deterministic demo tx hash
            self._tx_counter += 1
            fake_hash = hashlib.sha256(
                f"AW:{action_hash}:{decision}:{risk_score}:{time.time_ns()}".encode()
            ).hexdigest()
            return f"0xSIM_{fake_hash}"

        try:
            if self._w3 is None:
                return f"0xERROR_{action_hash[:8]}"
            data_hex = (
                f"AW:v3:{action_hash[:8]}:{decision}:{risk_score:.3f}"
                .encode()
                .hex()
            )
            async with self._nonce_lock:
                loop = asyncio.get_running_loop()
                nonce = await loop.run_in_executor(
                    None,
                    self._w3.eth.get_transaction_count,
                    self._signer_address,
                    "pending",
                )
                gas_price = await loop.run_in_executor(None, lambda: self._w3.eth.gas_price)
                tx = {
                    "chainId": self.chain_id,
                    "nonce": nonce,
                    "to": self._signer_address,
                    "value": 0,
                    "data": f"0x{data_hex}",
                    "gas": 120000,
                    "gasPrice": int(gas_price),
                }
                signed = Account.sign_transaction(tx, self._signer_private_key)
                sent_hash = await loop.run_in_executor(None, self._w3.eth.send_raw_transaction, signed.raw_transaction)
                tx_hash = self._w3.to_hex(sent_hash)
            confirmed = await self._await_confirmations(tx_hash)
            if not confirmed:
                logger.warning(f"[ARC] Decision log tx unconfirmed: {tx_hash}")
            return tx_hash
        except Exception as e:
            logger.error(f"[ARC] Onchain log failed: {e}")
            return f"0xERROR_{action_hash[:8]}"


arc_client = ArcClient()
