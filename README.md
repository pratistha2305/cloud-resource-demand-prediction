# AI-Powered Cloud Resource Demand Prediction & Proactive Auto-Scaling System

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![FastAPI](https://img.shields.io/badge/API-FastAPI-009688.svg)](https://fastapi.tiangolo.com/)
[![Kubernetes](https://img.shields.io/badge/Orchestration-Kubernetes-326CE5.svg)](https://kubernetes.io/)
[![Prometheus & Grafana](https://img.shields.io/badge/Monitoring-Prometheus%20%2B%20Grafana-E6522C.svg)](https://grafana.com/)

An end-to-end intelligent cloud infrastructure management framework that predicts future computing resource demand **5 minutes ahead (`t + 5m`)** and performs closed-loop, emergency-aware proactive auto-scaling on Kubernetes.

Traditional reactive auto-scalers (such as threshold-based Kubernetes HPA) only react *after* traffic surges breach resource limits, leading to spin-up lag, queue buildup, and SLA violations. This system forecasts upcoming CPU utilization and scaling needs in advance, adjusts pod replicas with cooldown and hysteresis protection, exposes Prometheus metrics, and visualizes live behavior in Grafana.

---

## Architecture

```text
[ Cloud Telemetry / Synthetic Workloads ]
                  │
                  ▼
[ Preprocessing & Feature Engineering ]  (src/preprocess_and_eda.py, src/features.py)
   • Imputation, cleaning & EDA plots
   • Multi-horizon lags & rolling statistics (chronological 70 / 15 / 15 split)
                  │
                  ▼
[ ML Forecasting & Classification ]      (src/train_models.py)
   • Ridge Baseline, Random Forest & HistGradientBoosting
   • Predicts future CPU (t + 5m) and proactive scaling_required
                  │
                  ▼
[ FastAPI Inference & Scaling Engine ]   (app/main.py, app/scaler.py)
   • /, /health, /model-info, /metrics, /predict, /scale-decision, /reset
   • ClosedLoopAutoScaler (emergency scale-up, cooldown, scale-down hysteresis)
                  │
                  ▼
[ Kubernetes + Prometheus + Grafana ]    (deployment.yaml, service.yaml, monitoring/)
   • Containerized API & web-workload pods
   • ServiceMonitor scraping /metrics → live Grafana dashboards
```

---

## ML Models & Performance (`t + 5m` Forecast)

From [`reports/model_performance_report.md`](reports/model_performance_report.md) (chronological 70 / 15 / 15 train / validation / test split on ~67k 1-minute telemetry records):

### Regression Benchmark — Future CPU Utilization (%)

| Model Algorithm | Test MAE (%) | Test RMSE (%) | Test R² Score | Status |
|---|---:|---:|---:|---|
| Ridge Baseline | 5.865% | 7.956% | 0.8254 | Benchmark |
| **Random Forest** | **5.808%** | **7.894%** | **0.8281** | **Selected (`best_cpu_forecaster.pkl`)** |
| HistGradientBoosting | 5.810% | 7.881% | 0.8287 | Benchmark |

### Classification Benchmark — Proactive Scaling Decision (`scaling_required`)

| Model Algorithm | Test Accuracy | Test F1-Score | Saved Artifact |
|---|---:|---:|---|
| **HistGradientBoostingClassifier** | **89.61%** | **0.6206** | `models/best_scaling_classifier.pkl` |

### Key Takeaways
- **Low Forecast Error:** Random Forest achieves a test MAE of **5.808%** (R² = **0.8281**) predicting CPU utilization 5 minutes ahead, giving the cluster time to scale before saturation hits.
- **High-Value Features:** Lag features (`cpu_usage_percent_lag_1m`, `request_rate_lag_5m`) and rolling momentum statistics drive most of the predictive power.
- **Optional Auxiliary Models:** `app/main.py` also supports optional `best_memory_forecaster.pkl` and `best_request_forecaster.pkl` artifacts when present (falling back to observed `memory_usage_percent` from request features if omitted).

---

## FastAPI Prediction & Auto-Scaling Endpoints

Implemented in [`app/main.py`](app/main.py):

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/` | Service banner, running status, and links to `/docs` and `/health` |
| `GET` | `/health` | Readiness probe reporting loaded models (`cpu_forecaster`, `scaling_classifier`, `memory_forecaster`, `request_forecaster`) and `current_pods`; returns `503` if core models are missing |
| `GET` | `/model-info` | Loaded model class names, expected `feature_names` count/list, and active `ClosedLoopAutoScaler` configuration |
| `GET` | `/metrics` | Exposes Prometheus metrics in standard exposition format (`CONTENT_TYPE_LATEST`) |
| `POST` | `/predict` | Accepts `{"features": {...}}`; returns `predicted_cpu`, `scaling_required`, `scaling_probability` (if classifier supports `predict_proba`), and optional `predicted_memory` / `predicted_request_rate` |
| `POST` | `/scale-decision` | Accepts `features` and/or pre-computed `predicted_cpu` / `predicted_memory`, thresholds (`cpu_threshold=70.0`, `memory_threshold=75.0`), `actual_pods`, and optional `current_pods`; runs closed-loop scaling logic, updates all Prometheus gauges/counters, and returns the full decision payload |
| `POST` | `/reset` | Resets `ClosedLoopAutoScaler` state (`initial_pods`, default `6`), cooldown counter, low-demand streak, and corresponding Prometheus gauges for clean simulation/demo runs |

Interactive Swagger docs are served at `http://localhost:8000/docs`.

---

## Docker & Kubernetes Deployment

Full step-by-step instructions are in [`docs/DEPLOYMENT_GUIDE.md`](docs/DEPLOYMENT_GUIDE.md).

### 1. Build & Run Locally with Docker
[`Dockerfile`](Dockerfile) uses `python:3.13-slim`, installs lightweight serving dependencies from [`requirements-serve.txt`](requirements-serve.txt), copies `app/` and `models/`, and launches Uvicorn on port `8000`:

```powershell
docker build -t ai-cloud-autoscaling:latest .
docker run --rm -p 8000:8000 ai-cloud-autoscaling:latest
```

### 2. Deploy to Kubernetes
```powershell
# If using Kind or Minikube, load the local image first:
# kind load docker-image ai-cloud-autoscaling:latest
# minikube image load ai-cloud-autoscaling:latest

kubectl apply -f deployment.yaml
kubectl apply -f service.yaml
kubectl apply -f k8s/workload-deployment.yaml
```

- **`deployment.yaml`**: Runs `ai-prediction-api` (`ai-cloud-autoscaling:latest`, `imagePullPolicy: IfNotPresent`) on container port `8000` with `prometheus.io/*` annotations.
- **`service.yaml`**: Exposes `ai-cloud-autoscaling-service` as a `NodePort` (`8000:30080`). For Prometheus Operator `ServiceMonitor` discovery, ensure the live Service carries label `app: ai-cloud-autoscaling` and port name `http` (e.g. matching `selector.matchLabels` and `endpoints[].port`).
- **`k8s/workload-deployment.yaml`**: Deploys the target `web-workload` (`python:3.13-slim` HTTP server on port `8080`, CPU request `25m` / limit `100m`, memory request `32Mi` / limit `64Mi`, `ClusterIP` service `web-workload-svc`).

### 3. Access the API
- **NodePort:** `http://localhost:30080/health`
- **Port-forward:**
  ```powershell
  kubectl port-forward svc/ai-cloud-autoscaling-service 8001:8000
  curl.exe -s http://localhost:8001/metrics | findstr autoscaler_
  ```

### Environment Variables

| Variable | Default | Purpose |
|---|---|---|
| `MODELS_DIR` | `models` (`/app/models` in Docker) | Directory containing `.pkl` models |
| `MIN_PODS` / `MAX_PODS` | `3` / `60` | Replica bounds for `ClosedLoopAutoScaler` |
| `COOLDOWN_STEPS` | `5` | Cooldown window between non-emergency scaling actions |
| `INITIAL_PODS` | `6` | Starting replica count |
| `POD_COST_USD_PER_HOUR` | `0.05` | Unit cost for `autoscaler_estimated_cost_usd_per_hour` |
| `POD_IDLE_WATTS` / `POD_MAX_WATTS` | `10.0` / `25.0` | Linear per-pod power model bounds for `autoscaler_estimated_power_watts` |

---

## Prometheus Monitoring & Grafana Panels

### Prometheus Scrape Setup
- With **kube-prometheus-stack** (Prometheus Operator), create a `ServiceMonitor` in namespace `default` with label `release: monitoring`, targeting `app: ai-cloud-autoscaling` on port name `http` at path `/metrics` (interval `30s`).
- For standalone Prometheus without pod annotation auto-discovery, use [`monitoring/prometheus_scrape_config.yml`](monitoring/prometheus_scrape_config.yml).

### Custom Metrics Exported at `/metrics`

| Metric | Type | Description |
|---|---|---|
| `autoscaler_predictions_total{endpoint}` | Counter | Total `/predict` and `/scale-decision` requests handled |
| `autoscaler_scaling_actions_total{action}` | Counter | Count of scaling decisions by action (`Scale Up`, `Emergency Scale Up`, `Scale Down`, `Cooldown`, `No Action`, etc.) |
| `autoscaler_inference_duration_seconds{endpoint}` | Histogram | Model inference latency distribution |
| `autoscaler_actual_cpu_percent` | Gauge | Latest observed CPU (%) passed in features |
| `autoscaler_predicted_cpu_percent` | Gauge | Predicted CPU (%) at `t + 5m` |
| `autoscaler_effective_cpu_percent` | Gauge | Closed-loop adjusted CPU (%) used for scaling |
| `autoscaler_predicted_memory_percent` / `autoscaler_effective_memory_percent` | Gauge | Predicted and closed-loop adjusted memory (%) |
| `autoscaler_cpu_threshold_percent` / `autoscaler_memory_threshold_percent` | Gauge | Active scale-up thresholds (%) |
| `autoscaler_actual_pods` / `autoscaler_recommended_pods` | Gauge | Reported vs. AI-recommended pod count |
| `autoscaler_cooldown_remaining` / `autoscaler_low_demand_count` | Gauge | Cooldown steps left & consecutive low-demand streak |
| `autoscaler_scaling_probability` | Gauge | Classifier probability that scaling is required |
| `autoscaler_request_rate_rps` / `autoscaler_response_time_ms` | Gauge | Latest observed request rate & response latency |
| `autoscaler_estimated_cost_usd_per_hour` | Gauge | Estimated hourly running cost for recommended pods |
| `autoscaler_estimated_power_watts` | Gauge | Estimated power draw (Watts) using idle/max pod wattage model |

### Grafana Dashboard (10 Core AI & Autoscaling Panels)
Import [`monitoring/grafana_ai_autoscaling_dashboard.json`](monitoring/grafana_ai_autoscaling_dashboard.json) into Grafana and select your Prometheus datasource.

The **10 core panels** monitor KPIs, forecasts, scaling decisions, and workload behavior:

| # | Panel Title | Type | Signal |
|---:|---|---|---|
| 1 | Running Pods | Stat | Live running `web-workload` pods (fallback: `autoscaler_actual_pods`) |
| 2 | Recommended Pods (AI) | Stat | `autoscaler_recommended_pods` |
| 3 | Predicted CPU (t+5m) | Stat | `autoscaler_predicted_cpu_percent` |
| 4 | Effective CPU (Closed-Loop) | Stat | `autoscaler_effective_cpu_percent` |
| 5 | Est. Cost / Hour | Stat | `autoscaler_estimated_cost_usd_per_hour` |
| 6 | Est. Power Draw | Stat | `autoscaler_estimated_power_watts` |
| 7 | Actual vs. Predicted CPU Utilization (t+5m) | Timeseries | Observed vs. forecasted vs. effective CPU against threshold |
| 8 | Actual vs. Recommended Pod Replicas | Timeseries | Reported pod count vs. AI recommendation |
| 9 | Scaling Actions (per 5m window) | Timeseries | Rate of scale-up, emergency scale-up, scale-down & cooldown events |
| 10 | Response Time & Request Rate | Timeseries | Observed `response_time_ms` and `request_rate_rps` |

> **Note:** [`monitoring/grafana_ai_autoscaling_dashboard.json`](monitoring/grafana_ai_autoscaling_dashboard.json) also includes 3 bonus Kubernetes infrastructure & API health panels (`11`: `web-workload CPU Usage (mCPU)`, `12`: `Memory Usage by Pod (MiB)`, `13`: `API Inference Latency`), for 13 panels total in the JSON template.

---

## Synthetic Workload Evaluation

Three synthetic 180-step workload traces (`normal`, `burst`, `gradual`) are generated via [`synthetic_workload_generator.py`](synthetic_workload_generator.py) and evaluated through both the ML models and the closed-loop controller.

### Model Predictions by Scenario
From [`data/synthetic_workloads/evaluation_results/scenario_comparison.csv`](data/synthetic_workloads/evaluation_results/scenario_comparison.csv):

| Scenario | Obs. | Avg Predicted CPU | Max Predicted CPU | Min Predicted CPU | `scaling_required` Count | Scaling Rate | Avg Scaling Prob. |
|---|---:|---:|---:|---:|---:|---:|---:|
| `normal` | 180 | 51.65% | 82.86% | 40.33% | 1 | 0.56% | 5.41% |
| `burst` | 180 | 62.28% | 93.46% | 42.39% | 30 | 16.67% | 26.37% |
| `gradual` | 180 | 60.92% | 94.57% | 40.33% | 68 | 37.78% | 35.74% |

### Closed-Loop Controller Response by Scenario
From [`data/synthetic_workloads/controller_results/controller_scenario_comparison.csv`](data/synthetic_workloads/controller_results/controller_scenario_comparison.csv) (starting from `initial_pods = 5`):

| Scenario | Obs. | Final Pods | Avg Pods | Max Pods | Scale Up | Emergency Scale Up | Scale Down | No Action | Cooldown | Capacity Limit |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `normal` | 180 | 7 | 5.73 | 7 | 2 | 0 | 0 | 168 | 10 | 0 |
| `burst` | 180 | 20 | 11.87 | 20 | 11 | 2 | 0 | 111 | 56 | 0 |
| `gradual` | 180 | 25 | 9.12 | 25 | 11 | 6 | 0 | 109 | 54 | 0 |

Reproduce these results locally:
```powershell
python synthetic_workload_generator.py
python evaluate_synthetic_workloads.py
python evaluate_synthetic_controller.py
python synthetic_dashboard.py
```

---

## Autoscaling Decisions & Limitations

### Decision Logic (`ClosedLoopAutoScaler` in [`app/scaler.py`](app/scaler.py))
At each decision step, the controller adjusts predicted utilization using closed-loop feedback from reported pod counts:

```text
scale_factor     = ref_pods / max(1, current_pods)
effective_cpu    = predicted_cpu * scale_factor
effective_memory = predicted_memory * scale_factor
```

Actions are evaluated in strict priority order:
1. **Emergency Scale Up** *(bypasses cooldown)*: if `effective_cpu >= cpu_threshold + 15` (default `85%`) **or** `effective_memory >= memory_threshold + 10` (default `85%`), increase replicas by `ceil(current_pods * 0.10)` (minimum `+1`), clamped to `max_pods` (`60`), and reset cooldown (`5` steps).
2. **Cooldown**: if `cooldown_counter > 0`, decrement cooldown, reset low-demand streak, and hold replicas.
3. **Scale Up**: if `effective_cpu > cpu_threshold` (default `70%`) **or** `effective_memory > memory_threshold` (default `75%`), increase replicas by `ceil(current_pods * 0.05)` (minimum `+1`), clamped to `max_pods`, and start cooldown.
4. **Scale Down** *(hysteresis)*: if both `effective_cpu < cpu_threshold - 20` (`50%`) **and** `effective_memory < memory_threshold - 20` (`55%`) for **10 consecutive steps**, decrease replicas by `ceil(current_pods * 0.05)` (minimum `-1`), clamped to `min_pods` (`3`), and start cooldown.
5. **No Action**: otherwise keep replicas steady. If a scale action hits `min_pods` or `max_pods`, the controller reports `Minimum Capacity Reached` or `Capacity Limit Reached`.

### Known Limitations
- **No Scale-Down Observed in 180-Step Synthetic Runs:** All three synthetic evaluation scenarios ended with `scale_down = 0` because sustained low demand never lasted 10 consecutive steps without interruption after scaling up.
- **In-Memory Controller State:** `current_pods`, `cooldown_counter`, and `low_demand_count` live in process memory inside the FastAPI pod. Restarting the pod resets them to `INITIAL_PODS` (`6`) and `0`.
- **Single-Node Local Cluster & Demo Workload:** Kubernetes integration and Grafana monitoring were validated on a local Docker Desktop cluster with `web-workload` running `python -m http.server`, not a multi-node production cluster under real user traffic.
- **Estimated Cost & Power Metrics:** `autoscaler_estimated_cost_usd_per_hour` and `autoscaler_estimated_power_watts` use configurable linear formulas (`POD_COST_USD_PER_HOUR`, `POD_IDLE_WATTS`, `POD_MAX_WATTS`) rather than cloud billing APIs or hardware power meters.
- **Forecast-Only Default Models:** The repo ships `best_cpu_forecaster.pkl` and `best_scaling_classifier.pkl`; memory and request forecasters are optional and fall back to observed feature values when absent.
- **Legacy `controller/controller.py` vs. `/scale-decision`:** The standalone helper script in [`controller/controller.py`](controller/controller.py) still references an older `/predict` payload shape (`predictions.future_cpu_usage`); live closed-loop decisions should call `POST /scale-decision`.
- **Local `service.yaml` Manifest Drift:** Remember to keep `metadata.labels.app: ai-cloud-autoscaling` and `spec.ports[0].name: http` in [`service.yaml`](service.yaml) before re-applying so Prometheus Operator `ServiceMonitor` discovery keeps matching the Service.
- **No Head-to-Head HPA Benchmark Yet:** A formal comparative report measuring SLA violation rate, cost, and energy savings of Proactive AI vs. Reactive Kubernetes HPA remains a future deliverable.

---

## Repository Structure

```text
AI-Cloud-Autoscaling/
├── app/
│   ├── __init__.py
│   ├── main.py                      # FastAPI prediction, scaling & Prometheus /metrics API
│   └── scaler.py                    # ClosedLoopAutoScaler decision engine
├── controller/
│   └── controller.py                # Legacy standalone Kubernetes controller script
├── data/
│   └── synthetic_workloads/         # Synthetic traces & evaluation/controller CSVs
├── docs/
│   └── DEPLOYMENT_GUIDE.md          # Docker, Kubernetes, Prometheus & Grafana setup guide
├── k8s/
│   └── workload-deployment.yaml     # Sample web-workload Deployment & Service
├── models/                          # Trained CPU forecaster & scaling classifier (.pkl)
├── monitoring/
│   ├── grafana_ai_autoscaling_dashboard.json  # Importable Grafana dashboard JSON
│   └── prometheus_scrape_config.yml           # Standalone Prometheus scrape config snippet
├── reports/
│   ├── figures/                     # EDA & model evaluation plots
│   └── model_performance_report.md  # ML benchmark results
├── src/
│   ├── preprocess_and_eda.py        # Data cleaning & EDA
│   ├── features.py                  # Lag & rolling time-series feature pipeline
│   └── train_models.py              # Model training & evaluation
├── Dockerfile                       # Container image for FastAPI serving
├── deployment.yaml                  # Kubernetes Deployment (with Prometheus annotations)
├── service.yaml                     # Kubernetes NodePort Service (port 8000 / 30080)
├── requirements.txt                 # Full training & analysis dependencies
├── requirements-serve.txt           # Lightweight API serving dependencies
├── synthetic_workload_generator.py  # Normal, burst & gradual workload trace generator
├── evaluate_synthetic_workloads.py  # Model evaluation on synthetic scenarios
├── evaluate_synthetic_controller.py # Closed-loop controller evaluation on synthetic traces
├── synthetic_dashboard.py           # Local dashboard for synthetic evaluation results
├── k8s_proactive_demo.py            # Live Kubernetes proactive scaling demo script
├── test_*.py                        # API, cooldown, limit, validation & error-handling tests
├── dataset_documentation.md
├── srs_sds_predictive_autoscaling.pdf.pdf
└── README.md
```

---

## Quick Start

```bash
git clone https://github.com/pratistha2305/cloud-resource-demand-prediction.git
cd cloud-resource-demand-prediction
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# Linux/macOS:
source .venv/bin/activate

pip install -r requirements.txt

# Recreate features and models (optional if already present):
python src/preprocess_and_eda.py
python src/features.py
python src/train_models.py

# Run FastAPI locally:
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Run the unit/integration test scripts:
```powershell
python test_api.py
python test_cooldown.py
python test_emergency_cooldown.py
python test_replica_limits.py
python test_scale_down.py
python test_prediction_validation.py
python test_invalid_json.py
python test_api_timeout.py
python test_k8s_error.py
```

---

## License
This project is licensed under the MIT License.
