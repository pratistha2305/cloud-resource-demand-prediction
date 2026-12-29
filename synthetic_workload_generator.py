import os
import numpy as np
import pandas as pd

SOURCE_FILE = "cleaned_cloud_resource_demand_dataset.csv"
TRAIN_FEATURES = os.path.join("data", "train_features.csv")
OUTPUT_DIR = os.path.join("data", "synthetic_workloads")

SEED = 42
DURATION_MINUTES = 240

os.makedirs(OUTPUT_DIR, exist_ok=True)
rng = np.random.default_rng(SEED)


def engineer_features(df):
    df = df.copy()
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    df["hour"] = df["timestamp"].dt.hour
    df["day_of_week"] = df["timestamp"].dt.dayofweek
    df["is_weekend"] = (df["day_of_week"] >= 5).astype(int)

    df["hour_sin"] = np.sin(2 * np.pi * df["hour"] / 24.0)
    df["hour_cos"] = np.cos(2 * np.pi * df["hour"] / 24.0)
    df["day_sin"] = np.sin(2 * np.pi * df["day_of_week"] / 7.0)
    df["day_cos"] = np.cos(2 * np.pi * df["day_of_week"] / 7.0)

    lag_cols = [
        "request_rate",
        "cpu_usage_percent",
        "active_users",
        "memory_usage_percent",
        "queue_length",
    ]
    lag_intervals = [1, 2, 5, 10, 15, 30]
    for col in lag_cols:
        for lag in lag_intervals:
            df[f"{col}_lag_{lag}m"] = df[col].shift(lag)

    df["request_rate_delta_5m"] = df["request_rate"] - df["request_rate_lag_5m"]
    df["request_rate_delta_15m"] = df["request_rate"] - df["request_rate_lag_15m"]
    df["cpu_delta_5m"] = df["cpu_usage_percent"] - df["cpu_usage_percent_lag_5m"]
    df["cpu_delta_15m"] = df["cpu_usage_percent"] - df["cpu_usage_percent_lag_15m"]

    df["request_rate_roll_mean_5m"] = df["request_rate"].shift(1).rolling(5).mean()
    df["request_rate_roll_std_5m"] = df["request_rate"].shift(1).rolling(5).std()
    df["request_rate_roll_mean_15m"] = df["request_rate"].shift(1).rolling(15).mean()
    df["request_rate_roll_std_15m"] = df["request_rate"].shift(1).rolling(15).std()
    df["request_rate_roll_mean_60m"] = df["request_rate"].shift(1).rolling(60).mean()

    df["cpu_roll_mean_5m"] = df["cpu_usage_percent"].shift(1).rolling(5).mean()
    df["cpu_roll_std_5m"] = df["cpu_usage_percent"].shift(1).rolling(5).std()
    df["cpu_roll_mean_15m"] = df["cpu_usage_percent"].shift(1).rolling(15).mean()
    df["cpu_roll_mean_60m"] = df["cpu_usage_percent"].shift(1).rolling(60).mean()

    return df.dropna().reset_index(drop=True)


def create_scenario(source, scenario, start_timestamp):
    df = source.copy().reset_index(drop=True)
    t = np.arange(len(df))

    if scenario == "normal":
        multiplier = 1.0 + 0.05 * np.sin(2 * np.pi * t / 60)
    elif scenario == "burst":
        multiplier = np.ones(len(df))
        multiplier[60:105] = 1.8
        recovery = np.linspace(1.8, 1.0, len(df) - 105)
        multiplier[105:] = recovery
    elif scenario == "gradual":
        multiplier = np.linspace(0.75, 1.8, len(df))
    else:
        raise ValueError(f"Unknown scenario: {scenario}")

    df["request_rate"] *= multiplier
    df["active_users"] *= multiplier
    df["network_in_mbps"] *= multiplier
    df["network_out_mbps"] *= multiplier
    df["cpu_usage_percent"] += (multiplier - 1) * 28
    df["memory_usage_percent"] += (multiplier - 1) * 14
    df["container_cpu_usage"] *= multiplier
    df["container_memory_usage"] *= multiplier
    df["queue_length"] *= multiplier ** 2
    df["response_time_ms"] *= multiplier
    df["error_rate_percent"] *= multiplier

    bounded_columns = {
        "request_rate": (0, 17092.83),
        "active_users": (0, 25338),
        "cpu_usage_percent": (0, 100),
        "memory_usage_percent": (0, 100),
        "network_in_mbps": (0, 395.42),
        "network_out_mbps": (0, 1471.27),
        "response_time_ms": (0, 7049.77),
        "error_rate_percent": (0, 20.08),
        "queue_length": (0, 4063.07),
    }
    for col, limits in bounded_columns.items():
        df[col] = df[col].clip(lower=limits[0], upper=limits[1])

    df["timestamp"] = pd.date_range(start=start_timestamp, periods=len(df), freq="min")
    return df


def main():
    print("=" * 65)
    print("SYNTHETIC CLOUD WORKLOAD GENERATOR")
    print("=" * 65)
    historical = pd.read_csv(SOURCE_FILE)
    if len(historical) < DURATION_MINUTES + 60:
        raise ValueError("Not enough historical rows for generation.")
    historical["timestamp"] = pd.to_datetime(historical["timestamp"])
    historical = historical.sort_values("timestamp").reset_index(drop=True)

    start = int(rng.integers(0, len(historical) - DURATION_MINUTES - 60))
    reference = historical.iloc[start : start + DURATION_MINUTES].copy()
    synthetic_start = pd.Timestamp("2026-03-01 00:00:00")

    scenarios = ["normal", "burst", "gradual"]
    training_columns = pd.read_csv(TRAIN_FEATURES, nrows=1).columns.tolist()
    drop_cols = [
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
    ]
    feature_columns = [col for col in training_columns if col not in drop_cols]
    if len(feature_columns) != 67:
        raise ValueError(f"Expected 67 features, found {len(feature_columns)}")

    for scenario in scenarios:
        generated = create_scenario(reference, scenario, synthetic_start)
        generated = engineer_features(generated)
        missing = [col for col in feature_columns if col not in generated.columns]
        if missing:
            raise ValueError(f"Missing model features: {missing}")
        output = generated[["timestamp"] + feature_columns].copy()
        output.insert(0, "scenario", scenario)
        output = output.replace([np.inf, -np.inf], np.nan).dropna().reset_index(drop=True)
        output_path = os.path.join(OUTPUT_DIR, f"{scenario}_workload.csv")
        output.to_csv(output_path, index=False)
        print(f"Saved: {output_path} | Rows: {len(output)} | Features: {len(feature_columns)}")

    for scenario in scenarios:
        path = os.path.join(OUTPUT_DIR, f"{scenario}_workload.csv")
        result = pd.read_csv(path)
        assert len(result) > 0
        assert result["scenario"].nunique() == 1
        assert result["scenario"].iloc[0] == scenario
        assert all(col in result.columns for col in feature_columns)
        print(f"{scenario}: PASS | {len(result)} rows | {len(feature_columns)} features")

    print("\nGENERATION COMPLETED SUCCESSFULLY!")


if __name__ == "__main__":
    main()
