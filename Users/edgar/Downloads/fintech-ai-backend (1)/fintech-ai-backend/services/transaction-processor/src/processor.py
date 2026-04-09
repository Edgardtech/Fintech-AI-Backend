"""
Transaction Processor
=====================
Reads processed payments and produces aggregated reports.
Simulates a downstream consumer from the event pipeline.
"""

import sqlite3
import json
import os
import time
import logging
from datetime import datetime, timedelta
from collections import defaultdict

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)

DB_PATH = os.environ.get('DB_PATH', '../payments-api/data/fintech.db')
REPORT_INTERVAL = int(os.environ.get('REPORT_INTERVAL', 30))  # seconds


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def generate_report():
    try:
        conn = get_db()
        cursor = conn.cursor()

        # Last 24h stats
        since = (datetime.utcnow() - timedelta(hours=24)).isoformat()

        cursor.execute('''
            SELECT
                status,
                COUNT(*) as count,
                ROUND(SUM(amount), 2) as total_amount,
                ROUND(AVG(amount), 2) as avg_amount,
                ROUND(MAX(amount), 2) as max_amount
            FROM payments
            WHERE created_at >= ?
            GROUP BY status
        ''', (since,))

        rows = cursor.fetchall()
        report = {
            'generated_at': datetime.utcnow().isoformat() + 'Z',
            'period': 'last_24h',
            'summary': {}
        }

        for row in rows:
            report['summary'][row['status']] = {
                'count': row['count'],
                'total_amount': row['total_amount'],
                'avg_amount': row['avg_amount'],
                'max_amount': row['max_amount'],
            }

        # Top senders by volume
        cursor.execute('''
            SELECT sender_id, COUNT(*) as tx_count, ROUND(SUM(amount), 2) as total
            FROM payments
            WHERE created_at >= ?
            GROUP BY sender_id
            ORDER BY tx_count DESC
            LIMIT 5
        ''', (since,))
        report['top_senders'] = [dict(r) for r in cursor.fetchall()]

        # Fraud alerts count
        cursor.execute('SELECT COUNT(*) as count FROM fraud_alerts WHERE created_at >= ?', (since,))
        row = cursor.fetchone()
        report['fraud_alerts_24h'] = row['count'] if row else 0

        conn.close()
        return report

    except Exception as e:
        logger.error(f"Report generation failed: {e}")
        return None


def run():
    logger.info(f"Transaction Processor started — reporting every {REPORT_INTERVAL}s")
    while True:
        report = generate_report()
        if report:
            logger.info(f"=== TRANSACTION REPORT ===")
            logger.info(json.dumps(report, indent=2))
        time.sleep(REPORT_INTERVAL)


if __name__ == '__main__':
    run()
