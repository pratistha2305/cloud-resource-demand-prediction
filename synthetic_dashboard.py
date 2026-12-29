import os
import pandas as pd
import streamlit as st
import plotly.express as px

st.set_page_config(
    page_title="AI Cloud Autoscaling Dashboard",
    page_icon="☁️",
    layout="wide",
)

BASE = "data/synthetic_workloads"
EVAL = os.path.join(BASE, "evaluation_results")
CTRL = os.path.join(BASE, "controller_results")
SCENARIOS = ["normal", "burst", "gradual"]

st.title("☁️ AI-Powered Cloud Resource Demand Prediction")
st.subheader("Synthetic Workload & Closed-Loop Auto-Scaling Evaluation")
st.info(
    "This dashboard presents offline synthetic workload simulations. "
    "It does not modify live Kubernetes deployments."
)


@st.cache_data
def load_data():
    evaluation = {}
    controller = {}
    for scenario in SCENARIOS:
        evaluation[scenario] = pd.read_csv(os.path.join(EVAL, f"{scenario}_predictions.csv"))
        controller[scenario] = pd.read_csv(os.path.join(CTRL, f"{scenario}_controller_results.csv"))
    comparison = pd.read_csv(os.path.join(CTRL, "controller_scenario_comparison.csv"))
    return evaluation, controller, comparison


try:
    evaluation, controller, comparison = load_data()
except Exception as e:
    st.error(f"Could not load evaluation files: {e}")
    st.stop()

st.sidebar.header("Dashboard Controls")
scenario = st.sidebar.selectbox("Select workload scenario", SCENARIOS, format_func=lambda x: x.title())

pred = evaluation[scenario].copy()
ctrl = controller[scenario].copy()
pred["timestamp"] = pd.to_datetime(pred["timestamp"])
ctrl["timestamp"] = pd.to_datetime(ctrl["timestamp"])

st.header(f"{scenario.title()} Workload Analysis")
c1, c2, c3, c4 = st.columns(4)
c1.metric("Observations", len(ctrl))
c2.metric("Initial Pods", int(ctrl.iloc[0]["previous_pods"]))
c3.metric("Final Pods", int(ctrl.iloc[-1]["recommended_pods"]))
c4.metric("Maximum Pods", int(ctrl["recommended_pods"].max()))

st.divider()
st.header("1. Workload Resource Trends")
left, right = st.columns(2)
with left:
    cpu_col = "predicted_future_cpu" if "predicted_future_cpu" in ctrl.columns else "predicted_cpu"
    fig = px.line(ctrl, x="timestamp", y=cpu_col, title="Predicted Future CPU Usage", labels={"timestamp": "Time", cpu_col: "CPU (%)"})
    fig.add_hline(y=70, line_dash="dash", annotation_text="Reference CPU threshold: 70%")
    st.plotly_chart(fig, use_container_width=True)
with right:
    fig = px.line(ctrl, x="timestamp", y="current_memory_proxy", title="Current Memory Usage Proxy", labels={"timestamp": "Time", "current_memory_proxy": "Memory (%)"})
    st.plotly_chart(fig, use_container_width=True)
st.caption("Memory is a current-usage proxy, not a future memory prediction.")

st.divider()
st.header("2. Machine Learning Predictions")
if "predicted_future_cpu" in pred.columns:
    st.metric("Maximum Predicted CPU", f"{pred['predicted_future_cpu'].max():.2f}%")
if "predicted_scaling_required" in pred.columns:
    st.metric("Predicted Scaling Events", int(pred["predicted_scaling_required"].sum()))
if "scaling_probability" in pred.columns:
    fig = px.line(pred, x="timestamp", y="scaling_probability", title="Scaling Probability Over Time")
    st.plotly_chart(fig, use_container_width=True)

st.divider()
st.header("3. Closed-Loop Controller Decisions")
action_counts = ctrl["action"].value_counts().reset_index()
action_counts.columns = ["Action", "Count"]
left, right = st.columns(2)
with left:
    fig = px.bar(action_counts, x="Action", y="Count", title="Controller Action Distribution", text="Count")
    st.plotly_chart(fig, use_container_width=True)
with right:
    fig = px.line(ctrl, x="timestamp", y="recommended_pods", title="Pod Scaling Timeline", markers=True)
    st.plotly_chart(fig, use_container_width=True)

st.divider()
st.header("4. Emergency Scale-Up Events")
emergency = ctrl[ctrl["action"] == "Emergency Scale Up"]
st.metric("Total Emergency Events", len(emergency))
if len(emergency) > 0:
    display_cols = ["timestamp", "predicted_future_cpu", "current_memory_proxy", "previous_pods", "recommended_pods", "action"]
    st.dataframe(emergency[display_cols], use_container_width=True, hide_index=True)
else:
    st.success("No emergency scale-up events in this scenario.")

st.divider()
st.header("5. Compare All Workload Scenarios")
st.dataframe(comparison, use_container_width=True, hide_index=True)
fig = px.bar(comparison, x="scenario", y="final_pods", title="Final Pod Count by Scenario", text="final_pods")
st.plotly_chart(fig, use_container_width=True)
fig = px.bar(comparison, x="scenario", y="emergency_scale_up", title="Emergency Scaling Comparison", text="emergency_scale_up")
st.plotly_chart(fig, use_container_width=True)

with st.expander("View detailed controller results"):
    st.dataframe(ctrl, use_container_width=True)

st.divider()
st.success("Synthetic workload evaluation dashboard loaded successfully.")
st.caption("AI-Powered Cloud Resource Demand Prediction and Auto-Scaling System")
