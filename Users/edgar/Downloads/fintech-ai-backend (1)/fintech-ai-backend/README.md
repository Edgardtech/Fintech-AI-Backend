# fintech-ai-backend

> High-performance fintech backend with real-time fraud detection and event-driven architecture.

[![Node.js](https://img.shields.io/badge/Node.js-20-green)](https://nodejs.org)
[![Python](https://img.shields.io/badge/Python-3.11-blue)](https://python.org)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED)](https://docker.com)
[![License](https://img.shields.io/badge/License-MIT-yellow)](LICENSE)

---

## 🏗️ Architecture

```
Client → Payments API → Event Queue → Fraud Detection → DB → Transaction Processor
```

```
Client
  │
  ▼
┌─────────────────────┐
│   Payments API      │  Node.js + Express  :3000
│   POST /payments    │
│   GET  /payments/:id│
└────────┬────────────┘
         │  publishEvent('payment.created')
         ▼
┌─────────────────────┐
│   Event Queue       │  Kafka-simulated (in-memory)
│   topic: payments   │  → production-ready for kafkajs
└────────┬────────────┘
         │  POST /analyze
         ▼
┌─────────────────────┐
│  Fraud Detection    │  Python + Flask + scikit-learn  :5001
│  Rules Engine       │  IsolationForest ML model
│  Velocity Check     │
└────────┬────────────┘
         │  fraud_score + decision
         ▼
┌─────────────────────┐
│   SQLite Database   │  payments / transactions / fraud_alerts
└────────┬────────────┘
         ▼
┌─────────────────────┐
│ Transaction Processor│  Aggregated reports every 30s
└─────────────────────┘
```

---

## 📊 Performance

| Metric | Value |
|---|---|
| Throughput | ~5,000 req/min (3 replicas) |
| API latency (p95) | < 100ms |
| Fraud analysis | Async, non-blocking |
| Fraud model | IsolationForest + Rules (2-layer) |
| Uptime target | 99.9% |

---

## 🔥 Features

- **Payments API** (Node.js) — create, query, list payments with full validation
- **Event-driven pipeline** — async fraud check via internal event queue (Kafka-ready)
- **AI Fraud Detection** (Python + sklearn) — 2-layer scoring: rules engine + IsolationForest
- **Velocity tracking** — detects burst transaction patterns per sender
- **Fallback rules** — fraud service circuit breaker (auto-approves safe transactions if ML service is down)
- **Full audit trail** — every payment state change logged as a transaction event
- **Docker Compose** — one command to run the entire system
- **Kubernetes ready** — deployment manifests included

---

## 🚀 Quick Start

### Prerequisites

- [Docker](https://docs.docker.com/get-docker/) + [Docker Compose](https://docs.docker.com/compose/)

### Run everything

```bash
git clone https://github.com/edgardferreira/fintech-ai-backend
cd fintech-ai-backend
docker-compose up --build
```

Services will be available at:
- Payments API: http://localhost:3000
- Fraud Detection: http://localhost:5001

---

## 📡 API Reference

### Create Payment

```bash
POST /payments
Content-Type: application/json

{
  "amount": 1500.00,
  "currency": "USD",
  "sender_id": "user_alice",
  "receiver_id": "merchant_001",
  "description": "Order #4521"
}
```

Response `202 Accepted`:
```json
{
  "payment_id": "3f7a2b1c-...",
  "status": "pending",
  "message": "Payment accepted and queued for fraud analysis",
  "_links": { "self": "/payments/3f7a2b1c-..." }
}
```

### Get Payment Status

```bash
GET /payments/:id
```

Response:
```json
{
  "id": "3f7a2b1c-...",
  "amount": 1500.00,
  "currency": "USD",
  "sender_id": "user_alice",
  "receiver_id": "merchant_001",
  "status": "approved",
  "fraud_score": 0.12,
  "fraud_flags": [],
  "created_at": "2024-01-15T10:30:00Z",
  "updated_at": "2024-01-15T10:30:01Z"
}
```

### List Payments

```bash
GET /payments?sender_id=user_alice&status=approved&limit=10
```

### Get Payment Events

```bash
GET /payments/:id/transactions
```

### Simulate Batch

```bash
POST /payments/simulate/batch
Content-Type: application/json

{ "count": 20 }
```

### Fraud Analysis (direct)

```bash
POST http://localhost:5001/analyze
Content-Type: application/json

{
  "payment_id": "abc-123",
  "amount": 9500.00,
  "currency": "USD",
  "sender_id": "user_bob"
}
```

Response:
```json
{
  "payment_id": "abc-123",
  "fraud_score": 0.78,
  "rule_score": 0.90,
  "ml_score": 0.58,
  "flags": ["high_value_transaction", "velocity_exceeded:6/min"],
  "decision": "deny",
  "velocity": 6,
  "analyzed_at": "2024-01-15T10:30:00Z"
}
```

---

## 🤖 Fraud Detection Logic

Two-layer scoring system:

**Layer 1 — Rules Engine (weight: 60%)**

| Rule | Condition | Score |
|---|---|---|
| High value | amount > $9,000 | +0.50 |
| Elevated value | amount > $5,000 | +0.25 |
| Velocity exceeded | > 5 tx/min (same sender) | +0.40 |
| Elevated velocity | 3–5 tx/min | +0.15 |
| Round amount | amount > $100 and divisible by 1000 | +0.05 |

**Layer 2 — ML Model (weight: 40%)**

- Algorithm: `IsolationForest` (scikit-learn)
- Features: `amount`, `velocity`, `high_amount_flag`
- Trained on 1,000 synthetic transactions (800 normal / 200 fraud)
- Contamination: 20%

**Final Decision**

```
score ≥ 0.65  →  DENY
score ≥ 0.45  →  REVIEW (manual intervention)
score < 0.45  →  APPROVE
```

---

## 🗄️ Database Schema

```sql
payments        -- core payment records with fraud_score
transactions    -- full audit log of all state changes
fraud_alerts    -- denied payments flagged for review
```

---

## 📁 Project Structure

```
fintech-ai-backend/
├── services/
│   ├── payments-api/           # Node.js — core API
│   │   └── src/
│   │       ├── server.js
│   │       ├── routes/payments.js
│   │       ├── queue/eventBus.js   ← Kafka-simulated pipeline
│   │       ├── middleware/
│   │       └── models/database.js
│   ├── fraud-detection/        # Python — ML fraud scoring
│   │   └── src/
│   │       ├── app.py
│   │       └── fraud_engine.py ← Rules + IsolationForest
│   └── transaction-processor/  # Python — reporting consumer
│       └── src/processor.py
├── infrastructure/
│   ├── docker/                 # Dockerfiles per service
│   └── k8s/deployment.yml      # Kubernetes manifests
├── data-pipeline/
│   └── pipeline.py             # Batch ingestion + seeding
├── docs/
│   └── ARCHITECTURE.md
├── docker-compose.yml
└── README.md
```

---

## 🐳 Docker

```bash
# Start all services
docker-compose up --build

# Run in background
docker-compose up -d

# View logs
docker-compose logs -f payments-api
docker-compose logs -f fraud-detection

# Stop
docker-compose down
```

---

## ☸️ Kubernetes

```bash
kubectl apply -f infrastructure/k8s/deployment.yml
kubectl get pods
kubectl get svc payments-api-svc
```

Scale horizontally:
```bash
kubectl scale deployment payments-api --replicas=5
```

---

## 🔧 Local Development (without Docker)

**Payments API:**
```bash
cd services/payments-api
cp .env.example .env
npm install
npm run dev
```

**Fraud Detection:**
```bash
cd services/fraud-detection
pip install -r requirements.txt
python src/app.py
```

**Seed database:**
```bash
cd data-pipeline
python pipeline.py
```

---

## 📈 Roadmap

- [ ] Replace simulated queue with real Kafka (kafkajs)
- [ ] Migrate SQLite → PostgreSQL for production
- [ ] Add JWT authentication middleware
- [ ] Prometheus metrics + Grafana dashboard
- [ ] Retrain fraud model with real labeled data
- [ ] Add WebSocket for real-time payment status updates

---

## 👤 Author

**Edgard Ferreira Rodrigues** — Senior Python Developer  
[LinkedIn](https://linkedin.com/in/edgard-ferreira) · [GitHub](https://github.com/edgardferreira)

---

## License

MIT
