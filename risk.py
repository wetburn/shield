import os

def thresholds_from_env():
    scam = float(os.getenv("RISK_SCAM_MIN", "0.60"))
    high = float(os.getenv("RISK_HIGH_MIN", "0.40"))
    med  = float(os.getenv("RISK_MED_MIN",  "0.25"))
    low  = float(os.getenv("RISK_LOW_MIN",  "0.15"))
    lvls = sorted([("SCAM", scam), ("HIGH", high), ("MED", med), ("LOW", low)], key=lambda x: x[1], reverse=True)
    return lvls

def classify_bundle(share: float | None, holder_count: int | None):
    if share is None or holder_count is None or holder_count < 2:
        return ("NONE", "🟢")
    for label, thr in thresholds_from_env():
        if share >= thr:
            emoji = {"SCAM":"🚨","HIGH":"🔴","MED":"🟠","LOW":"🟡"}[label]
            return (label, emoji)
    return ("NONE", "🟢")

def risk_interval_seconds(label: str):
    label = (label or "NONE").upper()
    if label == "SCAM":
        return int(os.getenv("CHECK_INT_SCAM", "60"))
    if label == "HIGH":
        return int(os.getenv("CHECK_INT_HIGH", "120"))
    if label == "MED":
        return int(os.getenv("CHECK_INT_MED", "300"))
    if label == "LOW":
        return int(os.getenv("CHECK_INT_LOW", "600"))
    return 0
