import os
import pandas as pd
import numpy as np

DATA_DIR = "data"
os.makedirs(DATA_DIR, exist_ok=True)

def build_features(input_csv="cleaned_cloud_resource_demand_dataset.csv"):
    print("=" * 60)
    print("PHASE 3: TIME-SERIES FEATURE ENGINEERING PIPELINE")
    print("=" * 60)

    # 1. Load Cleaned Dataset
    print(f"\n[1/4] Loading cleaned dataset: {input_csv}")
    df = pd.read_csv(input_csv)
    df['timestamp'] = pd.to_datetime(df['timestamp'])
    df = df.sort_values('timestamp').reset_index(drop=True)
    print(f"      Loaded {len(df):,} records spanning from {df['timestamp'].min()} to {df['timestamp'].max()}")

    # 2. Cyclical Temporal Encodings
    print("\n[2/4] Engineering cyclical temporal features...")
    # 24-hour diurnal cycle
    df['hour_sin'] = np.sin(2 * np.pi * df['hour'] / 24.0)
    df['hour_cos'] = np.cos(2 * np.pi * df['hour'] / 24.0)
    
    # 7-day weekly cycle
    df['day_sin'] = np.sin(2 * np.pi * df['day_of_week'] / 7.0)
    df['day_cos'] = np.cos(2 * np.pi * df['day_of_week'] / 7.0)

    # 3. Lag Features & Rolling Window Statistics
    print("\n[3/4] Constructing multi-step lags and rolling window aggregates...")
    
    # Lags for key workload and resource telemetry
    lag_cols = ['request_rate', 'cpu_usage_percent', 'active_users', 'memory_usage_percent', 'queue_length']
    lag_intervals = [1, 2, 5, 10, 15, 30]  # in minutes (since data is 1-minute cadence)

    for col in lag_cols:
        for lag in lag_intervals:
            df[f'{col}_lag_{lag}m'] = df[col].shift(lag)

    # Rate of change / momentum (Delta over 5m and 15m)
    df['request_rate_delta_5m'] = df['request_rate'] - df['request_rate_lag_5m']
    df['request_rate_delta_15m'] = df['request_rate'] - df['request_rate_lag_15m']
    df['cpu_delta_5m'] = df['cpu_usage_percent'] - df['cpu_usage_percent_lag_5m']
    df['cpu_delta_15m'] = df['cpu_usage_percent'] - df['cpu_usage_percent_lag_15m']

    # Rolling Window Averages & Volatility (5m, 15m, 60m)
    # Using closed='left' logic via shift(1) to avoid data leakage from current step
    df['request_rate_roll_mean_5m'] = df['request_rate'].shift(1).rolling(window=5).mean()
    df['request_rate_roll_std_5m'] = df['request_rate'].shift(1).rolling(window=5).std()
    
    df['request_rate_roll_mean_15m'] = df['request_rate'].shift(1).rolling(window=15).mean()
    df['request_rate_roll_std_15m'] = df['request_rate'].shift(1).rolling(window=15).std()
    
    df['request_rate_roll_mean_60m'] = df['request_rate'].shift(1).rolling(window=60).mean()

    df['cpu_roll_mean_5m'] = df['cpu_usage_percent'].shift(1).rolling(window=5).mean()
    df['cpu_roll_std_5m'] = df['cpu_usage_percent'].shift(1).rolling(window=5).std()
    df['cpu_roll_mean_15m'] = df['cpu_usage_percent'].shift(1).rolling(window=15).mean()
    df['cpu_roll_mean_60m'] = df['cpu_usage_percent'].shift(1).rolling(window=60).mean()

    # Drop early rows that contain NaNs from the 60m rolling window
    initial_rows = len(df)
    df = df.dropna().reset_index(drop=True)
    print(f"      Dropped first 60 warmup rows (due to 60m rolling window). Remaining: {len(df):,} rows")

    # 4. Strict Chronological Train / Validation / Test Split
    print("\n[4/4] Partitioning data chronologically (70% Train, 15% Val, 15% Test)...")
    total_len = len(df)
    train_end = int(total_len * 0.70)
    val_end = int(total_len * 0.85)

    train_df = df.iloc[:train_end].copy()
    val_df = df.iloc[train_end:val_end].copy()
    test_df = df.iloc[val_end:].copy()

    print(f"      - Training Set   : {len(train_df):,} samples ({train_df['timestamp'].min()} to {train_df['timestamp'].max()})")
    print(f"      - Validation Set : {len(val_df):,} samples ({val_df['timestamp'].min()} to {val_df['timestamp'].max()})")
    print(f"      - Test Set       : {len(test_df):,} samples ({test_df['timestamp'].min()} to {test_df['timestamp'].max()})")

    # Save to data directory
    train_path = os.path.join(DATA_DIR, "train_features.csv")
    val_path = os.path.join(DATA_DIR, "val_features.csv")
    test_path = os.path.join(DATA_DIR, "test_features.csv")

    train_df.to_csv(train_path, index=False)
    val_df.to_csv(val_path, index=False)
    test_df.to_csv(test_path, index=False)

    print(f"\nSaved split feature datasets:")
    print(f"  -> {train_path}")
    print(f"  -> {val_path}")
    print(f"  -> {test_path}")

    # Display engineered feature summary
    feature_count = df.shape[1]
    print(f"\nTotal columns in feature dataset: {feature_count}")
    print("Feature engineering completed successfully!")
    print("=" * 60)

if __name__ == "__main__":
    build_features()
