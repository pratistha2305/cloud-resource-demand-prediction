from app.scaler import ClosedLoopAutoScaler

scaler = ClosedLoopAutoScaler(min_pods=3, max_pods=60, cooldown_steps=5, initial_pods=20)
print("Initial pods:", scaler.current_pods)

for step in range(1, 11):
    result = scaler.decide(predicted_cpu=10, predicted_memory=10)
    print(
        f"Step {step}: Action={result['action']}, Pods={result['recommended_pods']}, "
        f"Low demand count={result['low_demand_count']}, Cooldown={result['cooldown_remaining']}"
    )

print("\nFinal pods:", scaler.current_pods)
assert scaler.current_pods < 20
assert scaler.current_pods >= 3
print("\nLow-demand scale-down verification passed!")
