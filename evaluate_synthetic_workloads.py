import os
import json
import joblib
import pandas as pd
import numpy as np

MODEL_DIR = "models"
INPUT_DIR = os.path.join("data", "synthetic_workloads")
OUTPUT_DIR = os.path.join(INPUT_DIR, "evaluation_results")

CPU_MODEL_PATH = os.path.join(MODEL_DIR, "best_cpu_forecaster.pkl")
SCALING_MODEL_PATH = os.path.join(MODEL_DIR, "best_scaling_classifier.pkl")

SCENARIOS = ["normal", "burst", "gradual"]
DROP_COLUMNS = ["scenario", "timestamp"]


def load_models():
    print("\n[1/5] Loading trained models...")
    if not os.path.exists(CPU_MODEL_PATH):
        raise FileNotFoundError(CPU_MODEL_PATH)
    if not os.path.exists(SCALING_MODEL_PATH):
        raise FileNotFoundError(SCALING_MODEL_PATH)

    cpu_model = joblib.load(CPU_MODEL_PATH)
    scaling_model = joblib.load(SCALING_MODEL_PATH)
    if not hasattr(cpu_model, "feature_names_in_"):
        raise ValueError("CPU model does not expose feature_names_in_.")
    if not hasattr(scaling_model, "feature_names_in_"):
        raise ValueError("Scaling model does not expose feature_names_in_.")

    cpu_features = list(cpu_model.feature_names_in_)
    scaling_features = list(scaling_model.feature_names_in_)
    if cpu_features != scaling_features:
        raise ValueError("CPU and scaling models expect different feature lists.")
    return cpu_model, scaling_model, cpu_features


def evaluate_scenario(scenario, cpu_model, scaling_model, feature_names):
    print(f"\nEvaluating: {scenario.upper()}")
    input_path = os.path.join(INPUT_DIR, f"{scenario}_workload.csv")
    if not os.path.exists(input_path):
        raise FileNotFoundError(input_path)

    df = pd.read_csv(input_path)
    missing = [col for col in feature_names if col not in df.columns]
    if missing:
        raise ValueError(f"Missing model features: {missing}")

    X = df[feature_names].copy()
    if X.isnull().any().any():
        raise ValueError(f"Missing values found in {scenario} features.")

    cpu_predictions = cpu_model.predict(X)
    scaling_predictions = scaling_model.predict(X)
    results = pd.DataFrame({
        "scenario": scenario,
        "timestamp": df["timestamp"],
        "predicted_future_cpu": cpu_predictions,
        "predicted_scaling_required": scaling_predictions,
    })

    if hasattr(scaling_model, "predict_proba"):
        probabilities = scaling_model.predict_proba(X)
        classes = list(scaling_model.classes_)
        if 1 in classes:
            results["scaling_probability"] = probabilities[:, classes.index(1)]

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    output_path = os.path.join(OUTPUT_DIR, f"{scenario}_predictions.csv")
    results.to_csv(output_path, index=False)

    summary = {
        "scenario": scenario,
        "total_observations": len(results),
        "average_predicted_cpu": float(np.mean(cpu_predictions)),
        "maximum_predicted_cpu": float(np.max(cpu_predictions)),
        "minimum_predicted_cpu": float(np.min(cpu_predictions)),
        "predicted_scaling_required": int(np.sum(scaling_predictions == 1)),
        "scaling_prediction_rate_percent": float(np.mean(scaling_predictions == 1) * 100),
    }
    if "scaling_probability" in results.columns:
        summary["average_scaling_probability_percent"] = float(results["scaling_probability"].mean() * 100)
    print("Saved:", output_path)
    return results, summary


def main():
    cpu_model, scaling_model, feature_names = load_models()
    all_results = []
    all_summaries = []
    for scenario in SCENARIOS:
        results, summary = evaluate_scenario(scenario, cpu_model, scaling_model, feature_names)
        all_results.append(results)
        all_summaries.append(summary)

    combined = pd.concat(all_results, ignore_index=True)
    combined.to_csv(os.path.join(OUTPUT_DIR, "all_scenario_predictions.csv"), index=False)

    summary_df = pd.DataFrame(all_summaries)
    summary_df.to_csv(os.path.join(OUTPUT_DIR, "scenario_comparison.csv"), index=False)
    with open(os.path.join(OUTPUT_DIR, "scenario_comparison.json"), "w") as file:
        json.dump(all_summaries, file, indent=4)

    print(summary_df.to_string(index=False))
    print("\nEVALUATION COMPLETED SUCCESSFULLY!")


if __name__ == "__main__":
    main()
