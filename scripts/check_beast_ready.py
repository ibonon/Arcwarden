import argparse
import json
import sys
from pathlib import Path

import httpx


def load_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        values[k.strip()] = v.strip()
    return values


def check(base_url: str, env_path: Path) -> int:
    issues: list[str] = []
    notes: list[str] = []

    env = load_env(env_path)
    demo_mode = env.get("DEMO_MODE", "true").lower() == "true"
    if demo_mode:
        issues.append("DEMO_MODE=true in .env (set false for real onchain proof).")
    else:
        notes.append("DEMO_MODE=false in .env")

    required_when_real = [
        "CIRCLE_API_KEY",
        "ARCWARDEN_WALLET_ID",
        "ARCWARDEN_WALLET_ADDRESS",
        "PAYER_WALLET_ID",
        "ATTACKER_WALLET_ID",
        "LEARNER_WALLET_ID",
        "ARC_USDC_TOKEN_ADDRESS",
        "ARC_SIGNER_PRIVATE_KEY",
        "ARC_SIGNER_ADDRESS",
    ]
    if not demo_mode:
        for key in required_when_real:
            v = env.get(key, "")
            if not v or v in {"demo_key", "demo_wallet_id"}:
                issues.append(f"Missing or demo value for {key} in .env")

    client = httpx.Client(timeout=10)
    try:
        health = client.get(f"{base_url}/health").json()
        if health.get("status") != "ok":
            issues.append("/health returned non-ok status")
        if not demo_mode and health.get("demo_mode", True):
            issues.append("/health still reports demo_mode=true")
        arc_runtime_mode = health.get("arc_runtime_mode")
        if not demo_mode and arc_runtime_mode != "real":
            issues.append(f"/health arc_runtime_mode is {arc_runtime_mode}, expected real")
        if demo_mode and arc_runtime_mode != "demo":
            issues.append(f"/health arc_runtime_mode is {arc_runtime_mode}, expected demo")
        notes.append(f"Health OK: mode={health.get('mode')} demo_mode={health.get('demo_mode')}")
    except Exception as exc:
        issues.append(f"Cannot query /health: {exc}")
        client.close()
        _print(issues, notes, None)
        return 1

    report = None
    try:
        report = client.get(f"{base_url}/demo/report").json()
        onchain = report.get("onchain_proof", {})
        tx_count = int(onchain.get("confirmed_onchain_tx_count", onchain.get("valid_tx_count", 0)))
        simulated_tx_count = int(onchain.get("simulated_tx_count", 0))
        target_met = bool(onchain.get("target_50_met", False))
        notes.append(f"demo/report confirmed_onchain_tx_count={tx_count} simulated_tx_count={simulated_tx_count}")
        decisions = report.get("economics", {}).get("treasury", {})
        if decisions == {}:
            issues.append("report missing economics.treasury state")
        # Require defensive behavior evidence in run.
        stats = client.get(f"{base_url}/stats").json().get("decisions", {})
        if int(stats.get("block", 0)) <= 0:
            issues.append("No BLOCK decisions observed; defense behavior not demonstrated.")
        if int(stats.get("escalate", 0)) <= 0:
            issues.append("No ESCALATE decisions observed; escalation behavior not demonstrated.")
        if int(stats.get("patterns_learned", 0)) <= 0:
            issues.append("No learned patterns observed; memory loop not demonstrated.")
        if tx_count < 50:
            issues.append("valid_tx_count < 50 (run ecosystem longer for compliance).")
        if not target_met:
            issues.append("target_50_met=false in /demo/report.")
        if not demo_mode and simulated_tx_count > 0:
            issues.append("Non-zero simulated_tx_count while DEMO_MODE=false.")
    except Exception as exc:
        issues.append(f"Cannot query /demo/report: {exc}")

    client.close()
    _print(issues, notes, report)
    return 1 if issues else 0


def _print(issues: list[str], notes: list[str], report: dict | None):
    print("\n=== ArcWarden Beast Readiness ===")
    for note in notes:
        print(f"[OK] {note}")
    for issue in issues:
        print(f"[ISSUE] {issue}")
    if report:
        pricing = report.get("pricing", {})
        print(f"[INFO] evaluate_usdc={pricing.get('evaluate_usdc')} escalate_usdc={pricing.get('escalate_usdc')}")
    print(f"\nResult: {'READY' if not issues else 'NOT READY'}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Check ArcWarden hackathon readiness.")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--env-path", default=".env")
    args = parser.parse_args()
    raise SystemExit(check(args.base_url, Path(args.env_path)))

