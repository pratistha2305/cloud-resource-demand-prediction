import requests
from kubernetes import client, config

API_URL = "http://localhost:8002/predict"
DEPLOYMENT_NAME = "web-workload"
NAMESPACE = "default"

MIN_REPLICAS = 3
MAX_REPLICAS = 12

CPU_THRESHOLD = 70
MEMORY_THRESHOLD = 75

features = {
    "hour": 14,
    "day_of_week": 2,
    "request_rate": 150,
    "active_users": 100,
    "cpu_usage_percent": 45,
    "memory_usage_percent": 60,
    "disk_usage_percent": 50,
    "network_in_mbps": 20,
    "network_out_mbps": 15,
    "response_time_ms": 120,
    "error_rate_percent": 1,
    "queue_length": 10,
    "pod_count": 8,
    "is_weekend": 0,
    "is_holiday": 0,
    "environmental_factor": 1,
    "workload_type_low": 0,
    "workload_type_medium": 0,
    "workload_type_normal": 1,
    "workload_type_spike": 0,
    "demand_level_high": 0,
    "demand_level_low": 0,
    "demand_level_medium": 1
}

config.load_kube_config()
apps_api = client.AppsV1Api()


def get_predictions():
    response = requests.post(
        API_URL,
        json={"features": features},
        timeout=15
    )
    response.raise_for_status()
    return response.json()["predictions"]


def calculate_replicas(predictions, current_replicas):
    cpu = predictions["future_cpu_usage"]
    memory = predictions["future_memory_usage"]

    if cpu > CPU_THRESHOLD or memory > MEMORY_THRESHOLD:
        return min(current_replicas + 1, MAX_REPLICAS)

    if cpu < 35 and memory < 50:
        return max(current_replicas - 1, MIN_REPLICAS)

    return current_replicas


def test_scaling_logic():
    print("\n--- SCALING LOGIC TESTS ---")
    current_replicas = 8
    high_demand = {"future_cpu_usage": 85, "future_memory_usage": 80}
    low_demand = {"future_cpu_usage": 25, "future_memory_usage": 40}
    normal_demand = {"future_cpu_usage": 50, "future_memory_usage": 60}

    print("High demand:", calculate_replicas(high_demand, current_replicas))
    print("Low demand:", calculate_replicas(low_demand, current_replicas))
    print("Normal demand:", calculate_replicas(normal_demand, current_replicas))
    print("\n--- SAFE UPDATE TEST ---")
    update_replicas(9)


DRY_RUN = True


def update_replicas(desired_replicas):
    if not isinstance(desired_replicas, int):
        raise ValueError("Replica count must be an integer")
    if not MIN_REPLICAS <= desired_replicas <= MAX_REPLICAS:
        raise ValueError("Replica count is outside allowed limits")
    if DRY_RUN:
        print("DRY RUN: Kubernetes scaling skipped.")
        print("Would update replicas to:", desired_replicas)
        return
    apps_api.patch_namespaced_deployment_scale(
        name=DEPLOYMENT_NAME,
        namespace=NAMESPACE,
        body={"spec": {"replicas": desired_replicas}}
    )
    print("Kubernetes replicas updated to:", desired_replicas)


def main():
    try:
        deployment = apps_api.read_namespaced_deployment_scale(
            name=DEPLOYMENT_NAME,
            namespace=NAMESPACE
        )
        current_replicas = deployment.spec.replicas
        predictions = get_predictions()
        desired_replicas = calculate_replicas(predictions, current_replicas)
        print("\nAI Predictions:")
        print(predictions)
        print("Current replicas:", current_replicas)
        print("Recommended replicas:", desired_replicas)
        update_replicas(desired_replicas)
        print("Mode: DRY RUN - Kubernetes will NOT be changed.")
    except Exception as error:
        print("Controller error:", error)


if __name__ == "__main__":
    main()
