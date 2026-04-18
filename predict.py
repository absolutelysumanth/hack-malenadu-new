import json
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import accuracy_score, classification_report

# -------------------------------
# LOAD DATA
# -------------------------------
with open("machine_history_7days.json") as f:
    raw_data = json.load(f)

# -------------------------------
# CONVERT TO DATAFRAME
# -------------------------------
rows = []

for entry in raw_data:
    rows.append({
        "machine_id": entry["machine_id"],
        "timestamp": entry["timestamp"],
        "temperature_C": entry["temperature_C"],
        "vibration_mm_s": entry["vibration_mm_s"],
        "rpm": entry["rpm"],
        "current_A": entry["current_A"]
    })

df = pd.DataFrame(rows)

# -------------------------------
# FEATURES
# -------------------------------
features = ["temperature_C", "vibration_mm_s", "rpm", "current_A"]
X = df[features]

# -------------------------------
# SCALE DATA
# -------------------------------
scaler = StandardScaler()
X_scaled = scaler.fit_transform(X)

# -------------------------------
# MODEL (Isolation Forest)
# -------------------------------
model = IsolationForest(
    n_estimators=100,
    contamination=0.1,
    random_state=42
)

model.fit(X_scaled)

# -------------------------------
# PREDICTIONS
# -------------------------------
scores = model.decision_function(X_scaled)   # normality score
anomalies = model.predict(X_scaled)          # -1 = anomaly

# -------------------------------
# CONVERT TO RISK (0–100)
# -------------------------------
risk_scores = 1 - (scores - scores.min()) / (scores.max() - scores.min())
df["risk"] = (risk_scores * 100).round(2)
df["anomaly"] = anomalies

# -------------------------------
# HANDLE NOISE (TEMPORAL SMOOTHING)
# -------------------------------
df["timestamp"] = pd.to_datetime(df["timestamp"])
df = df.sort_values(["machine_id", "timestamp"])

df["risk_smooth"] = df.groupby("machine_id")["risk"].transform(
    lambda x: x.rolling(window=5, min_periods=1).mean()
)

# detect sudden spikes (noise)
df["is_spike"] = (df["risk"] - df["risk_smooth"]).abs() > 20

# -------------------------------
# EVALUATION (PROXY METRICS)
# -------------------------------
def rule_based_label(row):
    if row["temperature_C"] > 80 or row["vibration_mm_s"] > 5:
        return -1   # anomaly
    return 1        # normal

df["true_label"] = df.apply(rule_based_label, axis=1)

accuracy = accuracy_score(df["true_label"], df["anomaly"])

print("\n📊 MODEL EVALUATION")
print("Proxy Accuracy:", round(accuracy, 4))

print("\nClassification Report:")
print(classification_report(df["true_label"], df["anomaly"]))

# anomaly percentage
anomaly_percentage = (df["anomaly"] == -1).mean() * 100
print(f"\nAnomaly Percentage: {round(anomaly_percentage, 2)}%")

# -------------------------------
# STATUS LOGIC (USE SMOOTHED RISK)
# -------------------------------
def get_status(risk):
    if risk > 70:
        return "fault"
    elif risk > 40:
        return "warning"
    else:
        return "running"

df["status"] = df["risk_smooth"].apply(get_status)

# -------------------------------
# GET LATEST ENTRY PER MACHINE
# -------------------------------
# -------------------------------
# FILTER LAST N DAYS (CHANGE HERE)
# -------------------------------
days = 15 # you can change this (e.g., 1, 3, 7)

cutoff_time = df["timestamp"].max() - pd.Timedelta(days=days)

filtered_df = df[df["timestamp"] >= cutoff_time]

# -------------------------------
# BUILD OUTPUT JSON
# -------------------------------
output = []

for _, row in filtered_df.iterrows():
    output.append({
        "machine_id": row["machine_id"],
        "timestamp": row["timestamp"].isoformat(),
        "temperature_C": float(row["temperature_C"]),
        "vibration_mm_s": float(row["vibration_mm_s"]),
        "rpm": float(row["rpm"]),
        "current_A": float(row["current_A"]),
        "risk_score": float(row["risk_smooth"]),  # smoothed risk
        "status": row["status"],
        "is_spike": bool(row["is_spike"])  # noise indicator
    })

# -------------------------------
# SAVE OUTPUT
# -------------------------------
with open("output.json", "w") as f:
    json.dump(output, f, indent=4)

print("\n✅ Prediction complete. Output saved to output.json")