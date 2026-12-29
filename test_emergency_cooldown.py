from app.scaler import ClosedLoopAutoScaler

scaler = ClosedLoopAutoScaler(min_pods=3, max_pods=60, cooldown_steps=5, initial_pods=8)
first = scaler.decide(predicted_cpu=80, predicted_memory=60)
print("First decision:")
print("Action:", first["action"])
print("Cooldown:", first["cooldown_remaining"])

second = scaler.decide(predicted_cpu=100, predicted_memory=95)
print("\nEmergency decision during cooldown:")
print("Action:", second["action"])
print("Previous pods:", second["previous_pods"])
print("Recommended pods:", second["recommended_pods"])
print("Cooldown:", second["cooldown_remaining"])

assert second["action"] == "Emergency Scale Up"
assert second["recommended_pods"] > second["previous_pods"]
print("\nEmergency cooldown verification passed!")
