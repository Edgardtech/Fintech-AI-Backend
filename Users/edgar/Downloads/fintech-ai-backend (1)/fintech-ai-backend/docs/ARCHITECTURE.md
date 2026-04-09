# Architecture Overview

## System Design

```
Client
  │
  ▼
┌─────────────────────┐
│   Payments API      │  Node.js + Express
│   POST /payments    │  Port 3000
│   GET  /payments/:id│
└────────┬────────────┘
         │ publishEvent('payment.created')
         ▼
┌─────────────────────┐
│   Event Queue       │  In-memory (Kafka-simulated)
│   topic: payments   │  200ms polling interval
└────────┬────────────┘
         │ POST /analyze
         ▼
┌─────────────────────┐
│  Fraud Detection    │  Python + Flask + sklearn
│  Rules Engine       │  Port 5001
│  IsolationForest    │
└────────┬────────────┘
         │ fraud_score + decision
         ▼
┌─────────────────────┐
│   SQLite / Postgres │
│   - payments        │
│   - transactions    │
│   - fraud_alerts    │
└─────────────────────┘
         │
         ▼
┌─────────────────────┐
│ Transaction Processor│  Python — reports every 30s
│ Aggregated Reports  │
└─────────────────────┘
```

## Fraud Scoring Logic

```
Input: amount, sender_id, currency
        │
        ├──► Rule Engine (weight: 0.6)
        │    ├─ amount > 9000  → +0.50
        │    ├─ amount > 5000  → +0.25
        │    ├─ velocity > 5/min → +0.40
        │    └─ round amount  → +0.05
        │
        └──► IsolationForest (weight: 0.4)
             └─ trained on synthetic normal + fraud data

Final Score = 0.6 × rule_score + 0.4 × ml_score

≥ 0.65 → DENY
≥ 0.45 → REVIEW (manual)
< 0.45 → APPROVE
```

## Event Pipeline

```
POST /payments
  → Create payment (status: pending)
  → INSERT into DB
  → publishEvent('payment.created') → queue
  → Return 202 Accepted

Queue Worker (every 200ms):
  → Dequeue event
  → POST /analyze to Fraud Service
  → Receive { fraud_score, flags, decision }
  → UPDATE payment status (approved/denied)
  → INSERT transaction event
  → If denied → INSERT fraud_alert
```

## Services

| Service              | Language   | Port | Description                         |
|----------------------|------------|------|-------------------------------------|
| payments-api         | Node.js    | 3000 | Core API, event publisher           |
| fraud-detection      | Python     | 5001 | ML scoring, rules engine            |
| transaction-processor| Python     | —    | Batch reports, downstream consumer  |

## Performance Targets

- ~5,000 requests/min (horizontal scaling with k8s replicas)
- <100ms p95 latency for POST /payments
- Fraud analysis async (non-blocking)
- Fallback rules if fraud service is unavailable
