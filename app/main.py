"""FastAPI service for proactive cloud demand prediction and auto-scaling."""

import os
from pathlib import Path
import time
from typing import Dict, List, Optional

from fastapi import FastAPI, HTTPException, Response
import joblib
import pandas as pd
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)
from pydantic import BaseModel, Field

from app.scaler import ClosedLoopAutoScaler

MODELS_DIR = Path(os.getenv("MODELS_DIR", "models"))
CPU_MODEL_PATH = MODELS_DIR / "best_cpu_forecaster.pkl"
CLF_MODEL_PATH = MODELS_DIR / "best_scaling_classifier.pkl"
MEM_MODEL_PATH = MODELS_DIR / "best_memory_forecaster.pkl"
REQ_MODEL_PATH = MODELS_DIR / "best_request_forecaster.pkl"

app = FastAPI(
    title="AI Cloud Resource Demand Predictor & Auto-Scaler",
    version="1.0.0",
    description="Predicts future CPU utilization (t+5m) and computes closed-loop emergency-aware pod scaling decisions.",
)


class PredictRequest(BaseModel):
    features: Dict[str, float] = Field(
        ...,
        description="Dictionary of engineered feature values matching the trained model columns.",
    )


class ScaleDecisionRequest(BaseModel):
    features: Optional[Dict[str, float]] = Field(
        default=None,
        description="Optional engineered features used to predict future CPU if predicted_cpu is omitted.",
    )
    predicted_cpu: Optional[float] = Field(
        default=None,
        description="Pre-computed future CPU (%) prediction. Computed from features if omitted.",
    )
    predicted_memory: Optional[float] = Field(
        default=None,
        description="Pre-computed future Memory (%) prediction. Falls back to memory model or features['memory_usage_percent'].",
    )
    cpu_threshold: float = Field(default=70.0, gt=0, le=100)
    memory_threshold: float = Field(default=75.0, gt=0, le=100)
    actual_pods: Optional[int] = Field(default=None, ge=1)
    current_pods: Optional[int] = Field(default=None, ge=1)


class ResetRequest(BaseModel):
    initial_pods: int = Field(default=6, ge=1)


def _load_optional_model(path: Path):
    return joblib.load(path) if path.exists() else None


cpu_model = _load_optional_model(CPU_MODEL_PATH)
clf_model = _load_optional_model(CLF_MODEL_PATH)
mem_model = _load_optional_model(MEM_MODEL_PATH)
req_model = _load_optional_model(REQ_MODEL_PATH)

FEATURE_NAMES: List[str] = (
    list(getattr(cpu_model, "feature_names_in_", [])) if cpu_model is not None else []
)

autoscaler = ClosedLoopAutoScaler(
    min_pods=int(os.getenv("MIN_PODS", "3")),
    max_pods=int(os.getenv("MAX_PODS", "60")),
    cooldown_steps=int(os.getenv("COOLDOWN_STEPS", "5")),
    initial_pods=int(os.getenv("INITIAL_PODS", "6")),
)

POD_COST_USD_PER_HOUR = float(os.getenv("POD_COST_USD_PER_HOUR", "0.05"))
POD_IDLE_WATTS = float(os.getenv("POD_IDLE_WATTS", "10.0"))
POD_MAX_WATTS = float(os.getenv("POD_MAX_WATTS", "25.0"))

# Prometheus metrics
PREDICTIONS_TOTAL = Counter(
    "autoscaler_predictions_total",
    "Total number of prediction/decision requests handled.",
    ["endpoint"],
)
SCALING_ACTIONS_TOTAL = Counter(
    "autoscaler_scaling_actions_total",
    "Count of scaling decisions grouped by action.",
    ["action"],
)
INFERENCE_DURATION = Histogram(
    "autoscaler_inference_duration_seconds",
    "Time spent running model inference.",
    ["endpoint"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
)

ACTUAL_CPU_GAUGE = Gauge(
    "autoscaler_actual_cpu_percent",
    "Latest observed CPU utilization (%) passed in features.",
)
PREDICTED_CPU_GAUGE = Gauge(
    "autoscaler_predicted_cpu_percent",
    "Latest predicted future CPU utilization (%) at t+5m.",
)
EFFECTIVE_CPU_GAUGE = Gauge(
    "autoscaler_effective_cpu_percent",
    "Closed-loop adjusted CPU utilization (%) used for scaling.",
)
PREDICTED_MEM_GAUGE = Gauge(
    "autoscaler_predicted_memory_percent",
    "Latest predicted or observed memory utilization (%).",
)
EFFECTIVE_MEM_GAUGE = Gauge(
    "autoscaler_effective_memory_percent",
    "Closed-loop adjusted memory utilization (%) used for scaling.",
)
CPU_THRESHOLD_GAUGE = Gauge(
    "autoscaler_cpu_threshold_percent",
    "Active CPU scale-up threshold (%).",
)
MEM_THRESHOLD_GAUGE = Gauge(
    "autoscaler_memory_threshold_percent",
    "Active memory scale-up threshold (%).",
)
ACTUAL_PODS_GAUGE = Gauge(
    "autoscaler_actual_pods",
    "Latest actual pod count reported to the auto-scaler.",
)
RECOMMENDED_PODS_GAUGE = Gauge(
    "autoscaler_recommended_pods",
    "Latest recommended pod count from the auto-scaler.",
)
COOLDOWN_REMAINING_GAUGE = Gauge(
    "autoscaler_cooldown_remaining",
    "Remaining cooldown steps before next non-emergency scale action.",
)
LOW_DEMAND_COUNT_GAUGE = Gauge(
    "autoscaler_low_demand_count",
    "Consecutive low-demand steps accumulated toward scale-down.",
)
SCALING_PROB_GAUGE = Gauge(
    "autoscaler_scaling_probability",
    "Predicted probability that scaling is required (from classifier).",
)
REQUEST_RATE_GAUGE = Gauge(
    "autoscaler_request_rate_rps",
    "Latest observed request rate (req/s) passed in features.",
)
RESPONSE_TIME_GAUGE = Gauge(
    "autoscaler_response_time_ms",
    "Latest observed response time (ms) passed in features.",
)
EST_COST_GAUGE = Gauge(
    "autoscaler_estimated_cost_usd_per_hour",
    "Estimated running cost (USD/hour) for recommended pods.",
)
EST_POWER_GAUGE = Gauge(
    "autoscaler_estimated_power_watts",
    "Estimated power draw (Watts) for recommended pods.",
)

# Initialize stateful gauges so Grafana panels have values immediately after startup
RECOMMENDED_PODS_GAUGE.set(autoscaler.current_pods)
ACTUAL_PODS_GAUGE.set(autoscaler.current_pods)
COOLDOWN_REMAINING_GAUGE.set(autoscaler.cooldown_counter)
LOW_DEMAND_COUNT_GAUGE.set(autoscaler.low_demand_count)
CPU_THRESHOLD_GAUGE.set(70.0)
MEM_THRESHOLD_GAUGE.set(75.0)
EST_COST_GAUGE.set(autoscaler.current_pods * POD_COST_USD_PER_HOUR)
EST_POWER_GAUGE.set(autoscaler.current_pods * POD_IDLE_WATTS)


def _record_input_feature_metrics(features: Optional[Dict[str, float]]) -> None:
    if not features:
        return
    if "cpu_usage_percent" in features:
        ACTUAL_CPU_GAUGE.set(float(features["cpu_usage_percent"]))
    if "request_rate" in features:
        REQUEST_RATE_GAUGE.set(float(features["request_rate"]))
    if "response_time_ms" in features:
        RESPONSE_TIME_GAUGE.set(float(features["response_time_ms"]))


def _record_efficiency_metrics(pods: int, effective_cpu: float) -> None:
    util_frac = max(0.0, min(1.0, effective_cpu / 100.0))
    EST_COST_GAUGE.set(round(pods * POD_COST_USD_PER_HOUR, 4))
    pod_watts = POD_IDLE_WATTS + (POD_MAX_WATTS - POD_IDLE_WATTS) * util_frac
    EST_POWER_GAUGE.set(round(pods * pod_watts, 4))


def _build_feature_frame(features: Dict[str, float]) -> pd.DataFrame:
    if not FEATURE_NAMES:
        raise HTTPException(status_code=503, detail="CPU forecasting model is not loaded.")
    missing = [col for col in FEATURE_NAMES if col not in features]
    if missing:
        raise HTTPException(
            status_code=422,
            detail=f"Missing {len(missing)} required features. First few missing: {missing[:10]}",
        )
    row = {col: float(features[col]) for col in FEATURE_NAMES}
    return pd.DataFrame([row], columns=FEATURE_NAMES)


def _run_prediction(features: Dict[str, float]) -> dict:
    df = _build_feature_frame(features)
    pred_cpu = float(cpu_model.predict(df)[0])

    result = {
        "predicted_cpu": round(pred_cpu, 4),
    }

    if clf_model is not None:
        pred_scale = int(clf_model.predict(df)[0])
        result["scaling_required"] = pred_scale
        if hasattr(clf_model, "predict_proba"):
            result["scaling_probability"] = round(float(clf_model.predict_proba(df)[0][1]), 4)

    if mem_model is not None:
        result["predicted_memory"] = round(float(mem_model.predict(df)[0]), 4)
    elif "memory_usage_percent" in features:
        result["predicted_memory"] = round(float(features["memory_usage_percent"]), 4)

    if req_model is not None:
        result["predicted_request_rate"] = round(float(req_model.predict(df)[0]), 4)

    return result


@app.get("/")
def root() -> dict:
    return {
        "service": "AI Cloud Resource Demand Predictor & Auto-Scaler",
        "status": "running",
        "docs": "/docs",
        "health": "/health",
    }


@app.get("/health")
def health() -> dict:
    ready = cpu_model is not None and clf_model is not None
    if not ready:
        raise HTTPException(status_code=503, detail="Models not loaded")
    return {
        "status": "healthy",
        "models_loaded": {
            "cpu_forecaster": cpu_model is not None,
            "scaling_classifier": clf_model is not None,
            "memory_forecaster": mem_model is not None,
            "request_forecaster": req_model is not None,
        },
        "current_pods": autoscaler.current_pods,
    }


@app.get("/model-info")
def model_info() -> dict:
    return {
        "cpu_model_type": type(cpu_model).__name__ if cpu_model is not None else None,
        "classifier_model_type": type(clf_model).__name__ if clf_model is not None else None,
        "num_features": len(FEATURE_NAMES),
        "feature_names": FEATURE_NAMES,
        "autoscaler_config": {
            "min_pods": autoscaler.min_pods,
            "max_pods": autoscaler.max_pods,
            "cooldown_steps": autoscaler.cooldown_steps,
            "current_pods": autoscaler.current_pods,
        },
    }


@app.get("/metrics")
def metrics() -> Response:
    """Expose Prometheus metrics for scraping."""
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/predict")
def predict(payload: PredictRequest) -> dict:
    start = time.perf_counter()
    result = _run_prediction(payload.features)
    INFERENCE_DURATION.labels(endpoint="/predict").observe(time.perf_counter() - start)
    PREDICTIONS_TOTAL.labels(endpoint="/predict").inc()

    _record_input_feature_metrics(payload.features)
    PREDICTED_CPU_GAUGE.set(result["predicted_cpu"])
    if "predicted_memory" in result:
        PREDICTED_MEM_GAUGE.set(result["predicted_memory"])
    if "scaling_probability" in result:
        SCALING_PROB_GAUGE.set(result["scaling_probability"])
    return result


@app.post("/scale-decision")
def scale_decision(payload: ScaleDecisionRequest) -> dict:
    pred_cpu = payload.predicted_cpu
    pred_mem = payload.predicted_memory
    prediction_details = {}

    if payload.features is not None:
        start = time.perf_counter()
        prediction_details = _run_prediction(payload.features)
        INFERENCE_DURATION.labels(endpoint="/scale-decision").observe(
            time.perf_counter() - start
        )
        _record_input_feature_metrics(payload.features)
        if pred_cpu is None:
            pred_cpu = prediction_details["predicted_cpu"]
        if pred_mem is None:
            pred_mem = prediction_details.get("predicted_memory")

    if pred_cpu is None:
        raise HTTPException(
            status_code=422,
            detail="Provide either 'predicted_cpu' or 'features' so CPU can be predicted.",
        )

    if pred_mem is None:
        pred_mem = 0.0

    actual_pods = payload.actual_pods
    if actual_pods is None and payload.features and "pod_count" in payload.features:
        actual_pods = max(1, int(payload.features["pod_count"]))

    decision = autoscaler.decide(
        predicted_cpu=pred_cpu,
        predicted_memory=pred_mem,
        cpu_threshold=payload.cpu_threshold,
        memory_threshold=payload.memory_threshold,
        actual_pods=actual_pods,
        current_pods_override=payload.current_pods,
    )

    PREDICTIONS_TOTAL.labels(endpoint="/scale-decision").inc()
    SCALING_ACTIONS_TOTAL.labels(action=decision["action"]).inc()
    PREDICTED_CPU_GAUGE.set(decision["predicted_cpu"])
    EFFECTIVE_CPU_GAUGE.set(decision["effective_cpu"])
    PREDICTED_MEM_GAUGE.set(decision["predicted_memory"])
    EFFECTIVE_MEM_GAUGE.set(decision["effective_memory"])
    CPU_THRESHOLD_GAUGE.set(decision["cpu_threshold"])
    MEM_THRESHOLD_GAUGE.set(decision["memory_threshold"])
    ACTUAL_PODS_GAUGE.set(decision["actual_pods"])
    RECOMMENDED_PODS_GAUGE.set(decision["recommended_pods"])
    COOLDOWN_REMAINING_GAUGE.set(decision["cooldown_remaining"])
    LOW_DEMAND_COUNT_GAUGE.set(decision["low_demand_count"])
    if "scaling_probability" in prediction_details:
        SCALING_PROB_GAUGE.set(prediction_details["scaling_probability"])
    _record_efficiency_metrics(decision["recommended_pods"], decision["effective_cpu"])

    if prediction_details:
        decision["model_prediction"] = prediction_details
    return decision


@app.post("/reset")
def reset_scaler(payload: ResetRequest) -> dict:
    autoscaler.reset(initial_pods=payload.initial_pods)
    RECOMMENDED_PODS_GAUGE.set(autoscaler.current_pods)
    ACTUAL_PODS_GAUGE.set(autoscaler.current_pods)
    COOLDOWN_REMAINING_GAUGE.set(autoscaler.cooldown_counter)
    LOW_DEMAND_COUNT_GAUGE.set(autoscaler.low_demand_count)
    EST_COST_GAUGE.set(round(autoscaler.current_pods * POD_COST_USD_PER_HOUR, 4))
    EST_POWER_GAUGE.set(round(autoscaler.current_pods * POD_IDLE_WATTS, 4))
    return {
        "status": "reset",
        "current_pods": autoscaler.current_pods,
        "cooldown_remaining": autoscaler.cooldown_counter,
        "low_demand_count": autoscaler.low_demand_count,
    }
