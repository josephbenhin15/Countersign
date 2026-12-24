from pathlib import Path
import joblib
import numpy as np

MODEL_PATH = Path(__file__).resolve().parents[1] / "artifacts" / "payment_failure_model.joblib"
_bundle = None

def load_model():
    global _bundle
    if _bundle is None:
        if not MODEL_PATH.exists():
            raise RuntimeError(
                f"Model artifact not found at {MODEL_PATH}. Run: python -m ml.train"
            )
        _bundle = joblib.load(MODEL_PATH)
    return _bundle

def predict(features: dict):
    bundle = load_model()
    ordered = [float(features[name]) for name in bundle["features"]]
    model = bundle["model"]
    probabilities = model.predict_proba(np.asarray([ordered]))[0]
    classes = model.named_steps["classifier"].classes_
    best = int(np.argmax(probabilities))
    return {
        "predicted_failure_type": str(classes[best]),
        "model_probability": round(float(probabilities[best]), 4),
        "class_probabilities": {
            str(label): round(float(prob), 4)
            for label, prob in zip(classes, probabilities)
        },
        "model_version": "countersign-rf-v1",
        "disclaimer": "Prediction is advisory; it does not authorize payment actions."
    }
