import os
import joblib
import pandas as pd

from app.scaler import ClosedLoopAutoScaler

MODEL_DIR = "models"
INPUT_DIR = os.path.join("data", "synthetic_workloads")
OUTPUT_DIR = os.path.join(INPUT_DIR, "controller_results")

CPU_MODEL_PATH = os.path.join(MODEL_DIR, "best_cpu_forecaster.pkl")
SCALING_MODEL_PATH = os.path.join(MODEL_DIR, "best_scaling_classifier.pkl")

SCENARIOS = ["normal", "burst", "gradual"]
MIN_PODS = 3
MAX_PODS = 60
COOLDOWN_STEPS = 5


def load_models():
    cpu_model = joblib.load(CPU_MODEL_PATH)
    scaling_model = joblib.load(SCALING_MODEL_PATH)
    cpu_features = list(cpu_model.feature_names_in_)
    scaling_features = list(scaling_model.feature_names_in_)
    if cpu_features != scaling_features:
        raise ValueError("CPU and classifier feature lists do not match.")
    return cpu_model, scaling_model, cpu_features


def evaluate_scenario(scenario, cpu_model, scaling_model, feature_names):
    input_path = os.path.join(INPUT_DIR, f"{scenario}_workload.csv")
    df = pd.read_csv(input_path)
    required_columns = [
        "timestamp",
        "memory_usage_percent",
        "pod_count",
        "cpu_threshold",
        "memory_threshold",
    ]
    missing = [col for col in required_columns if col not in df.columns]
    if missing:
        raise ValueError(f"Missing columns: {missing}")

    X = df[feature_names].copy()
    if X.isnull().any().any():
        raise ValueError(f"Missing model features in {scenario}.")

    initial_pods = int(df.iloc[0]["pod_count"])
    controller = ClosedLoopAutoScaler(
        min_pods=MIN_PODS,
        max_pods=MAX_PODS,
        cooldown_steps=COOLDOWN_STEPS,
        initial_pods=initial_pods,
    )

    cpu_predictions = cpu_model.predict(X)
    scaling_predictions = scaling_model.predict(X)
    if hasattr(scaling_model, "predict_proba"):
        probabilities = scaling_model.predict_proba(X)
        classes = list(scaling_model.classes_)
        scaling_probabilities = probabilities[:, classes.index(1)] if 1 in classes else [None] * len(df)
    else:
        scaling_probabilities = [None] * len(df)

    decisions = []
    for i, row in df.iterrows():
        predicted_cpu = float(cpu_predictions[i])
        memory_proxy = float(row["memory_usage_percent"])
        cpu_threshold = float(row["cpu_threshold"])
        memory_threshold = float(row["memory_threshold"])
        decision = controller.decide(
            predicted_cpu=predicted_cpu,
            predicted_memory=memory_proxy,
            cpu_threshold=cpu_threshold,
            memory_threshold=memory_threshold,
            actual_pods=controller.current_pods,
        )
        decisions.append({
            "scenario": scenario,
            "timestamp": row["timestamp"],
            "current_cpu": row["cpu_usage_percent"],
            "predicted_future_cpu": predicted_cpu,
            "current_memory_proxy": memory_proxy,
            "cpu_threshold": cpu_threshold,
            "memory_threshold": memory_threshold,
            "classifier_scaling_prediction": int(scaling_predictions[i]),
            "classifier_scaling_probability": scaling_probabilities[i],
            "previous_pods": decision["previous_pods"],
            "recommended_pods": decision["recommended_pods"],
            "action": decision["action"],
            "cooldown_remaining": decision["cooldown_remaining"],
            "low_demand_count": decision["low_demand_count"],
        })

    results = pd.DataFrame(decisions)
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    output_path = os.path.join(OUTPUT_DIR, f"{scenario}_controller_results.csv")
    results.to_csv(output_path, index=False)

    action_counts = results["action"].value_counts()
    summary = {
        "scenario": scenario,
        "observations": len(results),
        "initial_pods": initial_pods,
        "final_pods": int(results.iloc[-1]["recommended_pods"]),
        "average_pods": round(results["recommended_pods"].mean(), 2),
        "maximum_pods": int(results["recommended_pods"].max()),
        "scale_up": int(action_counts.get("Scale Up", 0)),
        "emergency_scale_up": int(action_counts.get("Emergency Scale Up", 0)),
        "scale_down": int(action_counts.get("Scale Down", 0)),
        "no_action": int(action_counts.get("No Action", 0)),
        "cooldown": int(action_counts.get("Cooldown", 0)),
        "capacity_limit": int(action_counts.get("Capacity Limit Reached", 0)),
    }
    return results, summary


def main():
    cpu_model, scaling_model, feature_names = load_models()
    all_results = []
    summaries = []
    for scenario in SCENARIOS:
        results, summary = evaluate_scenario(scenario, cpu_model, scaling_model, feature_names)
        all_results.append(results)
        summaries.append(summary)

    combined = pd.concat(all_results, ignore_index=True)
    combined.to_csv(os.path.join(OUTPUT_DIR, "all_controller_results.csv"), index=False)

    summary_df = pd.DataFrame(summaries)
    summary_df.to_csv(os.path.join(OUTPUT_DIR, "controller_scenario_comparison.csv"), index=False)
    print(summary_df.to_string(index=False))
    print("\nEVALUATION COMPLETED SUCCESSFULLY!")


if __name__ == "__main__":
    main()
