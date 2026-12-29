"""Smoke test for the AI prediction and closed-loop auto-scaling API."""

import argparse
import json
import urllib.request

import pandas as pd


def request_json(url: str, method: str = "GET", payload: dict | None = None) -> dict:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if payload is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    if "127.0.0.1" in url or "localhost" in url:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser(description="Test the AI autoscaler API.")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    base = args.base_url.rstrip("/")

    health = request_json(f"{base}/health")
    info = request_json(f"{base}/model-info")
    print("Health:", health)
    print("Model info:", info["cpu_model_type"], "|", info["classifier_model_type"], "| features:", info["num_features"])

    df = pd.read_csv("data/test_features.csv", nrows=3)
    feature_names = info["feature_names"]
    request_json(f"{base}/reset", method="POST", payload={"initial_pods": int(df["pod_count"].iloc[0])})

    for idx, row in df.iterrows():
        features = {col: float(row[col]) for col in feature_names}
        pred = request_json(f"{base}/predict", method="POST", payload={"features": features})
        decision = request_json(
            f"{base}/scale-decision",
            method="POST",
            payload={
                "features": features,
                "cpu_threshold": float(row["cpu_threshold"]),
                "memory_threshold": float(row["memory_threshold"]),
                "actual_pods": int(row["pod_count"]),
            },
        )
        print(f"Row {idx} /predict ->", pred)
        print(f"Row {idx} /scale-decision ->", {
            "action": decision["action"],
            "recommended_pods": decision["recommended_pods"],
            "effective_cpu": decision["effective_cpu"],
            "cpu_threshold": decision["cpu_threshold"],
        })


if __name__ == "__main__":
    main()
