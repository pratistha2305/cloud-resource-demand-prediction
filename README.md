# AI-Powered Cloud Resource Demand Prediction & Proactive Auto-Scaling System

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![FastAPI](https://img.shields.io/badge/API-FastAPI-009688.svg)](https://fastapi.tiangolo.com/)
[![Kubernetes](https://img.shields.io/badge/Orchestration-Kubernetes-326CE5.svg)](https://kubernetes.io/)
[![Prometheus & Grafana](https://img.shields.io/badge/Monitoring-Prometheus%20%2B%20Grafana-E6522C.svg)](https://grafana.com/)

An end-to-end intelligent cloud infrastructure management framework that predicts future computing resource demand **5 minutes ahead (`t + 5m`)** and performs closed-loop, emergency-aware proactive auto-scaling on Kubernetes.

Traditional reactive auto-scalers (such as threshold-based Kubernetes HPA) only react *after* traffic surges breach resource limits, leading to spin-up lag, queue buildup, and SLA violations. This system forecasts upcoming CPU utilization and scaling needs in advance, adjusts pod replicas with cooldown and hysteresis protection, exposes Prometheus metrics, and visualizes everything in Grafana.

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
   • /predict, /scale-decision, /health, /model-info, /reset, /metrics
   • ClosedLoopAutoScaler (emergency scale-up, cooldown, scale-down hysteresis)
                  │
                  ▼
[ Kubernetes + Prometheus + Grafana ]    (deployment.yaml, service.yaml, monitoring/)
   • Containerized API & web-workload pods
   • Live pod, prediction, scaling, cost & power dashboards
```

---

## Repository Structure

```text
cloud-resource-demand-prediction/
├── app/
│   ├── __init__.py
│   ├── main.py                      # FastAPI prediction, scaling & Prometheus /metrics API
│   └── scaler.py                    # ClosedLoopAutoScaler decision engine
├── controller/
│   └── controller.py                # Kubernetes scaling controller script (dry-run safe)
├── docs/
│   └── DEPLOYMENT_GUIDE.md          # Docker, Kubernetes, Prometheus & Grafana setup guide
├── k8s/
│   └── workload-deployment.yaml     # Sample web-workload Deployment & Service
├── monitoring/
│   ├── grafana_ai_autoscaling_dashboard.json  # Ready-to-import 13-panel Grafana dashboard
│   └── prometheus_scrape_config.yml           # Prometheus static scrape config snippet
├── reports/
│   ├── figures/                     # EDA & model evaluation plots
│   └── model_performance_report.md  # ML benchmark results
├── src/
│   ├── preprocess_and_eda.py        # Data cleaning & EDA
│   ├── features.py                  # Lag & rolling time-series feature pipeline
│   └── train_models.py              # Model training & evaluation
├── Dockerfile                       # Container image for FastAPI serving
├── .dockerignore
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

## Model Benchmark Summary (`t + 5m` Forecast)

From [`reports/model_performance_report.md`](reports/model_performance_report.md):

| Model Algorithm | Test MAE (%) | Test RMSE (%) | Test R² Score | Status |
|---|---|---|---|---|
| Ridge Baseline | 5.865% | 7.956% | 0.8254 | Benchmark |
| **Random Forest** | **5.808%** | **7.894%** | **0.8281** | **Selected** |
| HistGradientBoosting | 5.810% | 7.881% | 0.8287 | Benchmark |

- **Proactive Scaling Classifier:** `HistGradientBoostingClassifier` — **89.61%** test accuracy, **0.6206** F1-score.

---

## Project Status

- [x] **Phase 1: Telemetry Dataset & Documentation** (~67k 1-minute records, 30 features)
- [x] **Phase 2: Data Cleaning, Imputation & EDA** (`src/preprocess_and_eda.py`)
- [x] **Phase 3: Time-Series Feature Engineering** (`src/features.py`, chronological split)
- [x] **Phase 4: Predictive Model Benchmarking** (`src/train_models.py`, `reports/model_performance_report.md`)
- [x] **Phase 5: Closed-Loop Proactive Auto-Scaler & FastAPI Service** (`app/`, `Dockerfile`, `test_*.py`)
- [x] **Phase 6: Kubernetes Deployment, Prometheus `/metrics` & Grafana Dashboard** (`deployment.yaml`, `service.yaml`, `monitoring/`)
- [x] **Phase 7: Synthetic Workload Generation & Evaluation** (`normal`, `burst`, `gradual` traces)
- [ ] **Remaining:** Head-to-head Reactive HPA vs. Proactive AI comparative report, SLA/cost/energy summary plots, final dissertation & research paper draft.

---

## Quick Start

### 1. Clone & install
```bash
git clone https://github.com/pratistha2305/cloud-resource-demand-prediction.git
cd cloud-resource-demand-prediction
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# Linux/macOS:
source .venv/bin/activate

pip install -r requirements.txt
```

### 2. Run the training pipeline (recreates `data/*_features.csv` and `models/*.pkl`)
```bash
python src/preprocess_and_eda.py
python src/features.py
python src/train_models.py
```

### 3. Run the FastAPI service locally
```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000
```
- API Docs: `http://localhost:8000/docs`
- Health Check: `http://localhost:8000/health`
- Prometheus Metrics: `http://localhost:8000/metrics`

### 4. Deploy to Kubernetes & Grafana
See [`docs/DEPLOYMENT_GUIDE.md`](docs/DEPLOYMENT_GUIDE.md) for full Docker, Kubernetes, Prometheus, and Grafana setup instructions.

---

## License
This project is licensed under the MIT License.
