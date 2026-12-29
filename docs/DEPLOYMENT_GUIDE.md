# Deployment Guide — Docker, Kubernetes, Prometheus & Grafana

This guide covers how to run the **AI Cloud Resource Demand Prediction & Proactive Auto-Scaling** API locally, in Docker, and on Kubernetes with Prometheus + Grafana monitoring.

---

## 1. Prerequisites

- Python 3.10+ (Docker image uses Python 3.13-slim)
- Docker Desktop (with Kubernetes enabled) *or* Minikube / Kind
- `kubectl` configured against your local or cloud cluster
- Prometheus and Grafana (for live monitoring dashboards)

---

## 2. Generate Models (if not already present)

The serving API expects trained models under `models/`:
- `models/best_cpu_forecaster.pkl`
- `models/best_scaling_classifier.pkl`

If they are not in your local checkout yet, generate them:

```powershell
python src/preprocess_and_eda.py
python src/features.py
python src/train_models.py
```

---

## 3. Build the Docker Image

From the repository root (note the trailing `.`):

```powershell
docker build -t ai-cloud-autoscaling:latest .
```

Optional local container test:

```powershell
docker run --rm -p 8000:8000 ai-cloud-autoscaling:latest
```

Verify:
- `http://localhost:8000/health`
- `http://localhost:8000/docs`
- `http://localhost:8000/metrics`

---

## 4. Deploy to Kubernetes

If you are using **Minikube** or **Kind**, load the locally built image into the cluster first:

```powershell
# Minikube:
minikube image load ai-cloud-autoscaling:latest

# Kind:
kind load docker-image ai-cloud-autoscaling:latest
```

*(Docker Desktop Kubernetes shares your local Docker image cache directly.)*

Apply the manifests:

```powershell
kubectl apply -f deployment.yaml
kubectl apply -f service.yaml
kubectl apply -f k8s/workload-deployment.yaml
```

Restart after rebuilding `:latest`:

```powershell
kubectl rollout restart deployment/ai-cloud-autoscaling
kubectl get pods -l app=ai-cloud-autoscaling -o wide
```

---

## 5. Access the API

- **NodePort:** `http://localhost:30080/health`
- **Port-forward (works on all clusters):**
  ```powershell
  kubectl port-forward svc/ai-cloud-autoscaling-service 8001:8000
  ```
  Then verify Prometheus metrics:
  ```powershell
  curl.exe -s http://localhost:8001/metrics | findstr autoscaler_
  ```

---

## 6. Prometheus & Grafana Monitoring

1. `deployment.yaml` includes standard pod scrape annotations:
   - `prometheus.io/scrape: "true"`
   - `prometheus.io/path: "/metrics"`
   - `prometheus.io/port: "8000"`
2. If your Prometheus instance does not auto-discover annotated pods, add the job from [`monitoring/prometheus_scrape_config.yml`](../monitoring/prometheus_scrape_config.yml) to your `prometheus.yml`.
3. In Grafana:
   - Go to **Dashboards → New → Import → Upload JSON file**
   - Upload [`monitoring/grafana_ai_autoscaling_dashboard.json`](../monitoring/grafana_ai_autoscaling_dashboard.json)
   - Select your **Prometheus** datasource and click **Import**

### Key Custom Metrics Exported at `/metrics`

| Metric | Type | Description |
|---|---|---|
| `autoscaler_actual_cpu_percent` | Gauge | Latest observed CPU (%) passed in request features |
| `autoscaler_predicted_cpu_percent` | Gauge | Predicted CPU (%) at `t + 5m` |
| `autoscaler_effective_cpu_percent` | Gauge | Closed-loop adjusted CPU (%) used for scaling |
| `autoscaler_cpu_threshold_percent` | Gauge | Active CPU scale-up threshold (%) |
| `autoscaler_actual_pods` / `autoscaler_recommended_pods` | Gauge | Reported vs. AI-recommended pod count |
| `autoscaler_scaling_actions_total{action}` | Counter | Counts per action (`Scale Up`, `Emergency Scale Up`, `Scale Down`, `Cooldown`, `No Action`) |
| `autoscaler_estimated_cost_usd_per_hour` | Gauge | Estimated cost (`POD_COST_USD_PER_HOUR`, default `0.05`) |
| `autoscaler_estimated_power_watts` | Gauge | Estimated power draw (`POD_IDLE_WATTS=10`, `POD_MAX_WATTS=25`) |
| `autoscaler_inference_duration_seconds{endpoint}` | Histogram | Model inference latency |

---

## 7. Run Synthetic Workload Evaluation

```powershell
python synthetic_workload_generator.py
python evaluate_synthetic_workloads.py
python evaluate_synthetic_controller.py
python synthetic_dashboard.py
```

---

## 8. Environment Variables

| Variable | Default | Purpose |
|---|---|---|
| `MODELS_DIR` | `models` (`/app/models` in Docker) | Directory containing `.pkl` models |
| `MIN_PODS` / `MAX_PODS` | `3` / `60` | Replica bounds for `ClosedLoopAutoScaler` |
| `COOLDOWN_STEPS` | `5` | Cooldown window between scaling actions |
| `INITIAL_PODS` | `6` | Starting replica count |
| `POD_COST_USD_PER_HOUR` | `0.05` | Unit cost for cost metric estimation |
| `POD_IDLE_WATTS` / `POD_MAX_WATTS` | `10.0` / `25.0` | Power model bounds per pod |
