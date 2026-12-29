from app.scaler import ClosedLoopAutoScaler

scaler = ClosedLoopAutoScaler(min_pods=3, max_pods=60, initial_pods=8)
scaler.current_pods = 59
result = scaler.decide(predicted_cpu=100, predicted_memory=95)
print("Maximum limit test:")
print("Action:", result["action"])
print("Recommended pods:", result["recommended_pods"])

scaler.current_pods = 3
scaler.cooldown_counter = 0
result = scaler.decide(predicted_cpu=10, predicted_memory=10)
print("\nMinimum limit test:")
print("Action:", result["action"])
print("Recommended pods:", result["recommended_pods"])

assert 3 <= result["recommended_pods"] <= 60
assert 3 <= scaler.current_pods <= 60
print("\nReplica bounds verification passed!")
