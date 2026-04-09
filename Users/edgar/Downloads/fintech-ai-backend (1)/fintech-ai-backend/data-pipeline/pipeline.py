"""
Data Pipeline
=============
Batch ingestion and ETL pipeline for historical transaction data.
Simulates loading from CSV/JSON sources into the fintech DB.
"""

import sqlite3
import json
import csv
import os
import uuid
import random
import logging
from datetime import datetime, timedelta

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)

DB_PATH = os.environ.get('DB_PATH', '../services/payments-api/data/fintech.db')


def get_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    return conn


def generate_seed_data(n=200):
    """Generate synthetic transaction data for demo/testing."""
    senders = [f'user_{name}' for name in ['alice', 'bob', 'carlos', 'diana', 'eve', 'frank']]
    receivers = [f'merchant_{i:03d}' for i in range(1, 6)]
    currencies = ['USD', 'EUR', 'BRL']
    statuses = ['approved', 'approved', 'approved', 'denied', 'pending']  # weighted

    records = []
    base_time = datetime.utcnow() - timedelta(days=7)

    for i in range(n):
        created = base_time + timedelta(seconds=random.randint(0, 604800))
        amount = round(random.lognormal(mean=5.5, sigma=1.5), 2)
        status = random.choice(statuses)
        fraud_score = round(random.uniform(0.6, 0.95), 4) if status == 'denied' else round(random.uniform(0.0, 0.4), 4)

        records.append({
            'id': str(uuid.uuid4()),
            'amount': amount,
            'currency': random.choice(currencies),
            'sender_id': random.choice(senders),
            'receiver_id': random.choice(receivers),
            'description': f'Seeded transaction #{i+1}',
            'status': status,
            'fraud_score': fraud_score,
            'fraud_flags': json.dumps(['high_value_transaction'] if status == 'denied' else []),
            'created_at': created.isoformat(),
            'updated_at': created.isoformat(),
        })

    return records


def ingest(records):
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS payments (
            id TEXT PRIMARY KEY,
            amount REAL NOT NULL,
            currency TEXT NOT NULL DEFAULT 'USD',
            sender_id TEXT NOT NULL,
            receiver_id TEXT NOT NULL,
            description TEXT,
            status TEXT NOT NULL DEFAULT 'pending',
            fraud_score REAL DEFAULT NULL,
            fraud_flags TEXT DEFAULT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    ''')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS transactions (
            id TEXT PRIMARY KEY,
            payment_id TEXT NOT NULL,
            event_type TEXT NOT NULL,
            payload TEXT NOT NULL,
            processed_at TEXT NOT NULL
        )
    ''')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS fraud_alerts (
            id TEXT PRIMARY KEY,
            payment_id TEXT NOT NULL,
            sender_id TEXT NOT NULL,
            fraud_score REAL NOT NULL,
            flags TEXT NOT NULL,
            decision TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    ''')
    conn.commit()

    inserted = 0
    for rec in records:
        try:
            cursor.execute('''
                INSERT OR IGNORE INTO payments
                (id, amount, currency, sender_id, receiver_id, description, status, fraud_score, fraud_flags, created_at, updated_at)
                VALUES (:id, :amount, :currency, :sender_id, :receiver_id, :description, :status, :fraud_score, :fraud_flags, :created_at, :updated_at)
            ''', rec)
            if cursor.rowcount > 0:
                cursor.execute('''
                    INSERT INTO transactions (id, payment_id, event_type, payload, processed_at)
                    VALUES (?, ?, ?, ?, ?)
                ''', (str(uuid.uuid4()), rec['id'], f"payment.{rec['status']}", json.dumps(rec), rec['created_at']))
                inserted += 1
        except Exception as e:
            logger.warning(f"Skipping record {rec['id']}: {e}")

    conn.commit()
    conn.close()
    return inserted


def run():
    logger.info("Starting data pipeline...")
    records = generate_seed_data(200)
    logger.info(f"Generated {len(records)} synthetic records")
    inserted = ingest(records)
    logger.info(f"Pipeline complete — {inserted} records ingested into {DB_PATH}")

    # Export summary to JSON
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('SELECT status, COUNT(*) as count, ROUND(SUM(amount),2) as total FROM payments GROUP BY status')
    summary = {row[0]: {'count': row[1], 'total_amount': row[2]} for row in cursor.fetchall()}
    conn.close()

    with open('pipeline_report.json', 'w') as f:
        json.dump({'run_at': datetime.utcnow().isoformat(), 'summary': summary}, f, indent=2)
    logger.info(f"Report saved to pipeline_report.json")


if __name__ == '__main__':
    run()
