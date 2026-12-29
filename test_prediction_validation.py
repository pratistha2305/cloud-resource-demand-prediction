import pandas as pd
from k8s_proactive_demo import extract_predictions

row = pd.Series({"memory_usage_percent": 60})
tests = [(101, 70), (85, -1), (float("nan"), 70)]

for cpu, memory in tests:
    try:
        extract_predictions(
            {"predictions": {"future_cpu_usage": cpu, "future_memory_usage": memory}},
            row,
        )
        print("UNEXPECTED: accepted")
    except ValueError as e:
        print("Rejected:", e)
