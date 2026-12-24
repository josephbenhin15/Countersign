from pathlib import Path
import joblib
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import classification_report, accuracy_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.impute import SimpleImputer

FEATURES = [
    "amount", "gateway_latency_ms", "retry_count", "webhook_delay_sec",
    "bank_confirmed", "gateway_status_code", "ledger_lag_sec",
    "duplicate_event_count", "hour_of_day"
]
LABELS = [
    "NETWORK_TIMEOUT",
    "DUPLICATE_EVENT",
    "GATEWAY_FAILURE",
    "LEDGER_SYNC_DELAY",
    "SUSPICIOUS_ANOMALY"
]

def make_dataset(n=12000, seed=42):
    rng = np.random.default_rng(seed)
    rows = []
    labels = []
    for _ in range(n):
        amount = float(np.clip(rng.lognormal(8.2, 1.0), 100, 500000))
        latency = float(np.clip(rng.gamma(2.2, 350), 20, 8000))
        retries = int(rng.integers(0, 6))
        webhook_delay = float(np.clip(rng.exponential(12), 0, 300))
        bank_confirmed = int(rng.random() < 0.82)
        gateway_code = int(rng.choice([200, 201, 400, 402, 429, 500, 502, 504],
                                      p=[.42,.12,.07,.05,.06,.10,.08,.10]))
        ledger_lag = float(np.clip(rng.exponential(18), 0, 600))
        duplicates = int(rng.choice([0,1,2,3,4], p=[.78,.14,.05,.02,.01]))
        hour = int(rng.integers(0,24))

        # Synthetic labels are generated from observable patterns with some noise.
        scores = {
            "NETWORK_TIMEOUT": (latency > 2200) * 2.5 + (gateway_code == 504) * 2 + (retries >= 3) * 1.2,
            "DUPLICATE_EVENT": (duplicates >= 1) * 3.5 + (retries >= 2) * .3,
            "GATEWAY_FAILURE": (gateway_code in [400,402,429,500,502]) * 2.5 + (not bank_confirmed) * .8,
            "LEDGER_SYNC_DELAY": (bank_confirmed == 1) * 1.1 + (ledger_lag > 45) * 2.2 + (webhook_delay > 30) * .8,
            "SUSPICIOUS_ANOMALY": (amount > 180000) * 1.1 + (hour in [0,1,2,3,4]) * .6 + (retries >= 4) * .7
        }
        # Select the strongest pattern, with controlled label noise to avoid a perfect toy dataset.
        label = max(scores, key=scores.get)
        if rng.random() < 0.08:
            label = str(rng.choice(LABELS))
        rows.append([amount, latency, retries, webhook_delay, bank_confirmed,
                     gateway_code, ledger_lag, duplicates, hour])
        labels.append(label)
    return np.asarray(rows, dtype=float), np.asarray(labels)

def train():
    X, y = make_dataset()
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )
    model = Pipeline([
        ("imputer", SimpleImputer(strategy="median")),
        ("classifier", RandomForestClassifier(
            n_estimators=220, max_depth=14, min_samples_leaf=3,
            class_weight="balanced", random_state=42, n_jobs=-1
        ))
    ])
    model.fit(X_train, y_train)
    predictions = model.predict(X_test)
    print("Held-out synthetic test accuracy:", round(accuracy_score(y_test, predictions), 4))
    print(classification_report(y_test, predictions, zero_division=0))
    out = Path(__file__).resolve().parents[1] / "artifacts" / "payment_failure_model.joblib"
    out.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump({"model": model, "features": FEATURES, "labels": LABELS}, out)
    print(f"Saved model to {out}")
    return out

if __name__ == "__main__":
    train()
