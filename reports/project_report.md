# AI-Powered Cloud Resource Demand Prediction and Auto-Scaling System

## 1. Abstract

Cloud computing environments experience changing workloads that can cause resource underutilization or performance degradation. Traditional reactive auto-scaling systems respond after resource utilization increases, which may introduce delays.

This project presents an AI-powered cloud resource demand prediction and auto-scaling system that uses machine learning to forecast future CPU utilization and support proactive scaling decisions. The system combines feature engineering, machine learning models, a FastAPI prediction service, Docker containerization, Kubernetes deployment, and monitoring through Prometheus and Grafana.

The project evaluates the prediction models and tests controller behaviour using synthetic normal, burst, and gradual workload scenarios. The objective is to improve resource allocation through predictive decision-making while maintaining configurable scaling limits and cooldown mechanisms.

## 2. Introduction

Cloud computing provides flexible and scalable computing resources. However, allocating resources efficiently remains challenging because application workloads change over time.

Reactive scaling generally depends on current resource utilization. Such systems may respond late to sudden workload increases.

The proposed system uses historical workload information and engineered features to predict CPU utilization five minutes ahead. These predictions are supplied to an auto-scaling decision component that recommends suitable pod-count changes.

The system also provides API-based predictions and monitoring metrics to support evaluation and demonstration.

## 3. Problem Statement

Traditional threshold-based auto-scaling systems may react only after resource utilization crosses a predefined threshold. This can result in delayed scaling decisions during sudden workload increases.

At the same time, excessive resource allocation can increase infrastructure costs.

The problem addressed in this project is to develop a predictive resource-demand forecasting and auto-scaling decision system that can anticipate workload changes and recommend appropriate resource adjustments.

## 4. Objectives and Scope

The main objectives are:

- Analyze historical cloud resource utilization data.
- Perform data cleaning and feature engineering.
- Train machine learning models for future CPU prediction.
- Develop a proactive scaling decision classifier.
- Implement prediction and scaling-decision APIs.
- Containerize the application using Docker.
- Deploy the application in a local Kubernetes environment.
- Export monitoring metrics through Prometheus.
- Visualize system metrics using Grafana.
- Evaluate controller behaviour under synthetic workloads.

The current implementation is a local demonstration and evaluation system, not a production cloud auto-scaling service.

## 5. System Architecture

The system consists of the following major components:

1. Historical workload dataset.
2. Data preprocessing and feature engineering.
3. Machine learning prediction models.
4. FastAPI application.
5. Closed-loop auto-scaling decision component.
6. Docker container.
7. Kubernetes deployment and service.
8. Prometheus monitoring.
9. Grafana visualization.

### System Workflow

Historical Data → Preprocessing → Feature Engineering → ML Prediction → Scaling Decision → API Response → Monitoring Metrics → Grafana Dashboard

The scaling component evaluates predicted resource demand and produces a recommended pod count. Kubernetes workload changes are treated separately from simulated or API-level scaling recommendations.

## 6. Dataset and Preprocessing

The project uses a cloud resource demand dataset containing 66,995 records and 66,994 one-minute intervals.

The dataset includes resource utilization, request-rate information, workload characteristics, time-related information, and scaling-related targets.

Preprocessing includes:

- Handling missing or invalid values.
- Preparing numerical and categorical variables.
- Organizing the data for model training.
- Separating training, validation, and testing datasets.

The dataset is used to study workload patterns and train predictive models.

## 7. Feature Engineering

Feature engineering converts raw workload observations into useful machine learning inputs.

The final engineered model input contains 67 features.

These include:

- CPU and memory utilization information.
- Request-rate metrics.
- Time-based features.
- Cyclical time representations.
- Lag features.
- Rolling workload statistics.
- Workload-related indicators.

Lag and rolling features help the models identify recent workload behaviour and changes in resource demand.

Future target columns are excluded from the model inputs to reduce data leakage.

## 8. Machine Learning Models and Evaluation

The project uses regression for future CPU prediction and classification for proactive scaling decisions.

### 8.1 CPU Forecasting

Three regression algorithms were evaluated:

- Ridge Regression.
- Random Forest Regressor.
- HistGradientBoosting Regressor.

The prediction target is future CPU utilization at t + 5 minutes.

### 8.2 Regression Evaluation

| Model | Test MAE | Test RMSE | Test R² |
|---|---:|---:|---:|
| Ridge Baseline | 5.865% | 7.956% | 0.8254 |
| Random Forest | 5.808% | 7.894% | 0.8281 |
| HistGradientBoosting | 5.810% | 7.881% | 0.8287 |

Random Forest was selected as the CPU forecasting model for the deployed application.

Its test MAE is approximately 5.81 percentage points.

### 8.3 Scaling Classification

The classification model is HistGradientBoostingClassifier.

Its recorded test results are:

| Metric | Result |
|---|---:|
| Accuracy | 89.61% |
| F1-score | 0.6206 |

The classifier predicts whether scaling is required based on the engineered workload features.

Accuracy and F1-score are both reported because accuracy alone may not adequately describe performance when scaling and non-scaling classes are imbalanced.

## 9. FastAPI Implementation

FastAPI provides an interface for interacting with the trained models and scaling logic.

The application exposes seven routes:

| Endpoint | Purpose |
|---|---|
| `/` | Application status |
| `/health` | Health and model availability |
| `/model-info` | Model and configuration information |
| `/metrics` | Prometheus metrics |
| `/predict` | Future resource prediction |
| `/scale-decision` | Scaling recommendation |
| `/reset` | Reset internal scaling state |

The prediction endpoint accepts engineered features and returns prediction results.

The scaling-decision endpoint evaluates predicted CPU and memory values against configured thresholds and returns a recommended pod count and scaling action.

## 10. Docker and Kubernetes Deployment

Docker is used to package the FastAPI application and its dependencies into a container image.

Kubernetes is used to deploy and manage the application in a local cluster.

The deployment includes:

- AI prediction API deployment.
- Kubernetes service for API access.
- Separate demonstration workload deployment.

The API is exposed through a NodePort service on port 30080 and can also be accessed using kubectl port-forward.

The current environment uses Docker Desktop Kubernetes.

## 11. Closed-Loop Auto-Scaling Algorithm

The closed-loop scaling component evaluates resource demand and maintains an internal recommended pod count.

Its configuration includes:

- Minimum pods: 3.
- Maximum pods: 60.
- Cooldown: 5 steps.
- Initial internal pod count: 6 or configured runtime state.

The controller considers predicted CPU and memory utilization, resource thresholds, and current pod information.

Its decision logic includes:

- Emergency scale-up conditions.
- Normal scale-up decisions.
- Cooldown protection.
- Low-demand tracking before scale-down.
- Minimum and maximum capacity limits.

Scale-down requires a sustained low-demand condition over multiple observations.

The controller's recommended pod count is distinct from the actual Kubernetes replica count. API-level decisions do not automatically prove that Kubernetes workloads have changed.

## 12. Prometheus and Grafana Monitoring

Prometheus collects metrics exposed by the FastAPI application through the `/metrics` endpoint.

A Kubernetes ServiceMonitor is configured to discover the application service and scrape its metrics.

The custom metrics include predicted CPU, predicted memory, scaling actions, recommended pod count, thresholds, cooldown information, and prediction statistics.

Grafana provides dashboards for visualizing application and Kubernetes monitoring information.

The ten core dashboard panels include:

1. CPU Usage by Pod.
2. Total CPU Usage.
3. Memory Usage by Pod.
4. Total Memory Usage.
5. Running Kubernetes Pods.
6. AI Predicted CPU Usage.
7. AI Predicted Memory Usage.
8. AI Scaling Decisions.
9. AI Recommended Pod Count.
10. Predicted CPU vs Scaling Threshold.

These panels support monitoring and demonstration of the system's predictive behaviour and infrastructure metrics.

## 13. Synthetic Workload Experiments and Results

Synthetic workloads are used to evaluate the system under different workload patterns.

Three scenarios are considered:

- Normal workload.
- Burst workload.
- Gradual workload increase.

Each scenario contains 180 observations.

The synthetic controller evaluation produced the following results:

| Scenario | Initial Pods | Final Recommended Pods | Average Pods |
|---|---:|---:|---:|
| Normal | 5 | 7 | 5.73 |
| Burst | 5 | 20 | 11.87 |
| Gradual | 5 | 25 | 9.12 |

The results demonstrate different controller responses under different workload patterns.

The burst scenario produces a faster increase in recommended capacity, while the gradual scenario produces a progressive increase.

These are synthetic controller evaluation results and should not be interpreted as measured production Kubernetes scaling outcomes.

## 14. Limitations

The current project has the following limitations:

- Evaluation is based on historical and synthetic workload data.
- The deployment uses a local Kubernetes environment.
- The internal controller state is maintained in memory.
- Actual production workload behaviour has not been evaluated.
- Cost and power metrics are estimates rather than direct infrastructure measurements.
- Additional model variants and real-world workload testing could improve evaluation.
- The current implementation does not establish a fully automated production-grade Kubernetes scaling loop.

## 15. Future Scope

Possible future improvements include:

- Testing with real cloud workload traces.
- Comparing additional deep learning forecasting models.
- Persistent storage for controller state.
- Integration with a production Kubernetes scaling mechanism.
- Comparison with Kubernetes Horizontal Pod Autoscaler.
- More comprehensive performance and resource-cost evaluation.
- Improved alerting and dashboard analytics.

## 16. Conclusion

The project demonstrates an AI-powered approach to cloud resource demand prediction and proactive auto-scaling decisions.

It combines machine learning, feature engineering, API development, containerization, Kubernetes deployment, and monitoring technologies.

The regression and classification experiments demonstrate the feasibility of predicting future CPU utilization and identifying scaling requirements from workload features.

Synthetic workload experiments further demonstrate how the controller responds to normal, burst, and gradual workload patterns.

Overall, the system provides a foundation for predictive cloud resource management and can be extended through real-world workload testing and deeper Kubernetes integration.

## 17. References

1. Scikit-learn Documentation: https://scikit-learn.org/
2. FastAPI Documentation: https://fastapi.tiangolo.com/
3. Docker Documentation: https://docs.docker.com/
4. Kubernetes Documentation: https://kubernetes.io/docs/
5. Prometheus Documentation: https://prometheus.io/docs/
6. Grafana Documentation: https://grafana.com/docs/
