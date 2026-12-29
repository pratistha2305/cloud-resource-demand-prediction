"""Closed-loop emergency-aware auto-scaling decision engine."""

from dataclasses import dataclass, asdict
import math
from typing import Optional


@dataclass
class ScalingDecision:
    predicted_cpu: float
    predicted_memory: float
    effective_cpu: float
    effective_memory: float
    cpu_threshold: float
    memory_threshold: float
    actual_pods: int
    previous_pods: int
    recommended_pods: int
    action: str
    cooldown_remaining: int
    low_demand_count: int


class ClosedLoopAutoScaler:
    """Proactive closed-loop emergency-aware pod auto-scaler."""

    def __init__(
        self,
        min_pods: int = 3,
        max_pods: int = 60,
        cooldown_steps: int = 5,
        initial_pods: int = 6,
    ) -> None:
        self.min_pods = min_pods
        self.max_pods = max_pods
        self.cooldown_steps = cooldown_steps
        self.current_pods = max(min_pods, min(initial_pods, max_pods))
        self.cooldown_counter = 0
        self.low_demand_count = 0

    def reset(self, initial_pods: int = 6) -> None:
        """Reset stateful counters for a fresh simulation or demo run."""
        self.current_pods = max(self.min_pods, min(initial_pods, self.max_pods))
        self.cooldown_counter = 0
        self.low_demand_count = 0

    def decide(
        self,
        predicted_cpu: float,
        predicted_memory: float,
        cpu_threshold: float = 70.0,
        memory_threshold: float = 75.0,
        actual_pods: Optional[int] = None,
        current_pods_override: Optional[int] = None,
    ) -> dict:
        """Compute the next pod count and scaling action using closed-loop feedback."""
        if current_pods_override is not None:
            self.current_pods = max(self.min_pods, min(current_pods_override, self.max_pods))

        previous_pods = self.current_pods
        ref_pods = max(1, actual_pods if actual_pods is not None else self.current_pods)

        # Closed-loop utilization adjustment
        scale_factor = ref_pods / max(1, self.current_pods)
        effective_cpu = predicted_cpu * scale_factor
        effective_memory = predicted_memory * scale_factor

        emergency = (
            effective_cpu >= cpu_threshold + 15.0
            or effective_memory >= memory_threshold + 10.0
        )
        high_demand = (
            effective_cpu > cpu_threshold
            or effective_memory > memory_threshold
        )
        low_demand = (
            effective_cpu < cpu_threshold - 20.0
            and effective_memory < memory_threshold - 20.0
        )

        if low_demand and not high_demand:
            self.low_demand_count += 1
        else:
            self.low_demand_count = 0

        action = "No Action"

        if emergency:
            if self.current_pods < self.max_pods:
                increase = max(1, int(math.ceil(self.current_pods * 0.10)))
                self.current_pods = min(self.max_pods, self.current_pods + increase)
                action = "Emergency Scale Up"
                self.cooldown_counter = self.cooldown_steps
            else:
                action = "Capacity Limit Reached"
            self.low_demand_count = 0

        elif self.cooldown_counter > 0:
            self.cooldown_counter -= 1
            self.low_demand_count = 0
            action = "Cooldown"

        elif high_demand:
            if self.current_pods >= self.max_pods:
                action = "Capacity Limit Reached"
            else:
                increase = max(1, int(math.ceil(self.current_pods * 0.05)))
                self.current_pods = min(self.max_pods, self.current_pods + increase)
                action = "Scale Up"
                self.cooldown_counter = self.cooldown_steps

        elif self.low_demand_count >= 10:
            if self.current_pods <= self.min_pods:
                action = "Minimum Capacity Reached"
            else:
                decrease = max(1, int(math.ceil(self.current_pods * 0.05)))
                self.current_pods = max(self.min_pods, self.current_pods - decrease)
                action = "Scale Down"
                self.cooldown_counter = self.cooldown_steps
            self.low_demand_count = 0

        decision = ScalingDecision(
            predicted_cpu=round(float(predicted_cpu), 4),
            predicted_memory=round(float(predicted_memory), 4),
            effective_cpu=round(float(effective_cpu), 4),
            effective_memory=round(float(effective_memory), 4),
            cpu_threshold=round(float(cpu_threshold), 4),
            memory_threshold=round(float(memory_threshold), 4),
            actual_pods=int(ref_pods),
            previous_pods=int(previous_pods),
            recommended_pods=int(self.current_pods),
            action=action,
            cooldown_remaining=int(self.cooldown_counter),
            low_demand_count=int(self.low_demand_count),
        )
        return asdict(decision)
