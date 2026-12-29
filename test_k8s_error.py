from unittest.mock import patch
import subprocess
from k8s_proactive_demo import scale_k8s_deployment

try:
    with patch(
        "subprocess.run",
        side_effect=subprocess.TimeoutExpired(cmd="kubectl scale", timeout=30)
    ):
        scale_k8s_deployment(deployment="web-workload", replicas=10, namespace="default")
except RuntimeError as exc:
    print("TEST RESULT:", exc)
