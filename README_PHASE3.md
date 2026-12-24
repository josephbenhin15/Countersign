# Countersign Phase 3 — ML Prediction Engine

Adds a Random Forest model that predicts one of five simulated payment exception categories:
network timeout, duplicate event, gateway failure, ledger sync delay, and suspicious anomaly.

## Run using Docker
From this project directory:
```bash
docker compose up --build
```
The image build installs scikit-learn and trains the model. Then open:
http://127.0.0.1:8000/docs

## Run locally
Activate your Python 3.12 environment and install dependencies:
```bash
python -m pip install -r requirements.txt
python -m ml.train
python -m uvicorn app.main:app --reload
```

## Test the prediction endpoint
POST `/predict-failure` with:
```json
{
  "amount": 10000,
  "gateway_latency_ms": 3500,
  "retry_count": 3,
  "webhook_delay_sec": 45,
  "bank_confirmed": 1,
  "gateway_status_code": 504,
  "ledger_lag_sec": 70,
  "duplicate_event_count": 0,
  "hour_of_day": 14
}
```
The response includes a predicted category and class probabilities.

## Important limitations
The training data is synthetic and labels are generated from illustrative rules. Metrics from this dataset
are not evidence of real-world payment risk performance. Do not use this model to make real payment or
fraud decisions. In a later phase, replace synthetic data with properly governed, representative,
labelled data and use time-based validation, calibration, bias analysis and human review.
The model is advisory only; deterministic policies remain responsible for authorizing actions.
