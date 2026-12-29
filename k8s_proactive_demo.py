"""Stage 7 live integration demo: ML prediction Pod -> Closed-Loop AutoScaler -> Kubernetes Deployment scaling."""

import argparse
import json
import math
from pathlib import Path
import subprocess
import sys
import time
import urllib.error
import urllib.request

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.scaler import ClosedLoopAutoScaler  # noqa: E402

NON_FEATURE_COLS = {
    "timestamp",
    "workload_type",
    "scaling_action",
    "demand_level",
    "future_request_rate",
    "future_cpu_usage",
    "future_memory_usage",
    "target_pod_count",
    "resource_demand",
    "scaling_required",
}


def post_json(url: str, payload: dict) -> dict:
    """Send a JSON POST request and handle API/network errors."""
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        if "127.0.0.1" in url or "localhost" in url:
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            response_context = opener.open(req, timeout=15)
        else:
            response_context = urllib.request.urlopen(req, timeout=15)
        with response_context as resp:
            response_text = resp.read().decode("utf-8")
            result = json.loads(response_text)
            if not isinstance(result, dict):
                raise RuntimeError("API response must be a JSON dictionary.")
            return result
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code} from {url}: {body}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Cannot connect to prediction API at {url}: {exc.reason}") from exc
    except TimeoutError as exc:
        raise RuntimeError(f"Prediction API request timed out: {url}") from exc
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Prediction API returned invalid JSON: {exc}") from exc


def scale_k8s_deployment(deployment: str, replicas: int, namespace: str) -> None:
    """Scale a Kubernetes Deployment with clear error handling."""
    command = [
        "kubectl",
        "scale",
        f"deployment/{deployment}",
        f"--replicas={replicas}",
        "-n",
        namespace,
    ]
    try:
        result = subprocess.run(command, check=True, capture_output=True, text=True, timeout=30)
        print(f"Kubernetes scaling successful: {result.stdout.strip()}")
    except subprocess.CalledProcessError as exc:
        error_message = exc.stderr.strip() if exc.stderr else str(exc)
        raise RuntimeError(f"Kubernetes scaling failed for deployment '{deployment}': {error_message}") from exc
    except FileNotFoundError as exc:
        raise RuntimeError("kubectl was not found. Check your Kubernetes CLI installation.") from exc
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"Kubernetes scaling timed out for deployment '{deployment}'.") from exc


def build_feature_payload(row: pd.Series, feature_cols: list[str]) -> dict[str, float]:
    """Build numeric feature dict, including one-hot encoded workload_type and demand_level."""
    features = {col: float(row[col]) for col in feature_cols}
    wt = str(row.get("workload_type", "")).strip().lower()
    for lvl in ("low", "medium", "normal", "spike"):
        features[f"workload_type_{lvl}"] = 1.0 if wt == lvl else 0.0
    dl = str(row.get("demand_level", "")).strip().lower()
    for lvl in ("high", "low", "medium"):
        features[f"demand_level_{lvl}"] = 1.0 if dl == lvl else 0.0
    return features


def extract_predictions(pred: dict, row: pd.Series) -> tuple[float, float]:
    """Extract and validate predicted CPU and memory percentages."""
    if not isinstance(pred, dict):
        raise ValueError("Prediction response must be a dictionary")
    if "predictions" in pred and isinstance(pred["predictions"], dict):
        inner = pred["predictions"]
        pred_cpu = float(inner["future_cpu_usage"])
        pred_mem = float(inner.get("future_memory_usage", row["memory_usage_percent"]))
    else:
        pred_cpu = float(pred["predicted_cpu"])
        pred_mem = float(pred.get("predicted_memory", row["memory_usage_percent"]))
    for name, value in [("CPU", pred_cpu), ("Memory", pred_mem)]:
        if not math.isfinite(value):
            raise ValueError(f"Invalid {name} prediction: {value}")
        if not 0 <= value <= 100:
            raise ValueError(f"{name} prediction outside valid range (0-100): {value}")
    return pred_cpu, pred_mem


def main() -> None:
    parser = argparse.ArgumentParser(description="Live Kubernetes proactive auto-scaling demo.")
    parser.add_argument("--api-url", default="http://127.0.0.1:8001/predict", help="Prediction API /predict URL")
    parser.add_argument("--data", default=str(REPO_ROOT / "data" / "test_features.csv"), help="Path to test_features.csv")
    parser.add_argument("--deployment", default="web-workload", help="Target Kubernetes Deployment to scale")
    parser.add_argument("--namespace", default="default", help="Kubernetes namespace")
    parser.add_argument("--start-row", type=int, default=985, help="Starting row index in test_features.csv")
    parser.add_argument("--steps", type=int, default=35, help="Number of 1-minute telemetry steps to stream")
    parser.add_argument("--interval", type=float, default=1.5, help="Seconds to pause between steps")
    parser.add_argument("--max-k8s-pods", type=int, default=12, help="Safety cap on live Kubernetes replicas")
    parser.add_argument("--live", action="store_true", help="Allow actual Kubernetes scaling")

    args = parser.parse_args()
    args.dry_run = not args.live
    if not 1 <= args.max_k8s_pods <= 60:
        parser.error("--max-k8s-pods must be between 1 and 60")

    df = pd.read_csv(args.data)
    end_row = min(len(df), args.start_row + args.steps)
    window = df.iloc[args.start_row:end_row].reset_index(drop=True)
    if window.empty:
        raise ValueError(f"No rows available at --start-row {args.start_row} (dataset has {len(df)} rows).")

    feature_cols = [c for c in df.columns if c not in NON_FEATURE_COLS]
    initial_pods = max(3, int(window["pod_count"].iloc[0]))
    scaler = ClosedLoopAutoScaler(min_pods=3, max_pods=60, cooldown_steps=5, initial_pods=initial_pods)

    last_k8s_replicas = min(initial_pods, args.max_k8s_pods)
    if not args.dry_run:
        scale_k8s_deployment(args.deployment, last_k8s_replicas, args.namespace)

    print("=" * 102)
    print(f"STAGE 7 LIVE DEMO | API: {args.api_url} | Target: deployment/{args.deployment} | Dry-Run: {args.dry_run}")
    print("=" * 102)
    print(
        f"{'Step':>4} | {'Timestamp':19s} | {'PredCPU':>7s} | {'PredMem':>7s} | "
        f"{'EffCPU':>7s} | {'Thresh':>6s} | {'Action':22s} | {'SimPods':>7s} | {'K8sPods':>7s}"
    )
    print("-" * 102)

    action_counts: dict[str, int] = {}
    for step, row in window.iterrows():
        features = build_feature_payload(row, feature_cols)
        pred = post_json(args.api_url, {"features": features})
        pred_cpu, pred_mem = extract_predictions(pred, row)
        cpu_thresh = float(row["cpu_threshold"])
        mem_thresh = float(row["memory_threshold"])
        actual_pods = max(1, int(row["pod_count"]))
        decision = scaler.decide(
            predicted_cpu=pred_cpu,
            predicted_memory=pred_mem,
            cpu_threshold=cpu_thresh,
            memory_threshold=mem_thresh,
            actual_pods=actual_pods,
        )
        sim_pods = int(decision["recommended_pods"])
        k8s_replicas = min(sim_pods, args.max_k8s_pods)
        action = decision["action"]
        action_counts[action] = action_counts.get(action, 0) + 1
        if not args.dry_run and k8s_replicas != last_k8s_replicas:
            scale_k8s_deployment(args.deployment, k8s_replicas, args.namespace)
            last_k8s_replicas = k8s_replicas
        ts = str(row["timestamp"])[:19]
        print(
            f"{step:4d} | {ts:19s} | {pred_cpu:7.2f} | {pred_mem:7.2f} | "
            f"{decision['effective_cpu']:7.2f} | {cpu_thresh:6.2f} | "
            f"{action:22s} | {sim_pods:7d} | {k8s_replicas:7d}"
        )
        if args.interval > 0 and step < len(window) - 1:
            time.sleep(args.interval)

    print("=" * 102)
    print("Demo Summary:", action_counts)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nDemo stopped by user.")
    except (RuntimeError, ValueError, FileNotFoundError) as exc:
        print(f"\nERROR: {exc}")
    except Exception as exc:
        print(f"\nUNEXPECTED ERROR: {exc}")
