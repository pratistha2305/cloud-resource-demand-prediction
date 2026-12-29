from app.scaler import ClosedLoopAutoScaler

scaler = ClosedLoopAutoScaler(min_pods=3, max_pods=60, cooldown_steps=5, initial_pods=8)
print("Initial pods:", scaler.current_pods)

result = scaler.decide(predicted_cpu=80, predicted_memory=60)
print("\nFirst decision:")
print("Action:", result["action"])
print("Recommended pods:", result["recommended_pods"])
print("Cooldown remaining:", result["cooldown_remaining"])

print("\nCooldown test:")
for step in range(1, 6):
    result = scaler.decide(predicted_cpu=80, predicted_memory=60)
    print(f"Step {step}: Action={result['action']}, Cooldown={result['cooldown_remaining']}")
