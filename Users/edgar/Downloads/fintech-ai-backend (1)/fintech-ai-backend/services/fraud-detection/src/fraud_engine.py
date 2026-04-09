"""
FraudEngine
===========
Two-layer fraud detection:
  Layer 1: Rule-based signals (fast, deterministic)
  Layer 2: IsolationForest anomaly detection (ML)

Final score = weighted average of both layers.
"""

import numpy as np
import logging
from collections import defaultdict, deque
from datetime import datetime, timedelta
from sklearn.ensemble import IsolationForest
import threading

logger = logging.getLogger(__name__)

# Fraud decision thresholds
THRESHOLD_DENY  = 0.65   # score >= this → deny
THRESHOLD_REVIEW = 0.45  # score >= this → flag for review

# Velocity window: track transactions per sender in last N seconds
VELOCITY_WINDOW_SECS = 60
VELOCITY_LIMIT = 5  # more than 5 transactions/min is suspicious


class FraudEngine:
    def __init__(self):
        self._lock = threading.Lock()
        self._sender_history = defaultdict(deque)  # sender_id → deque of timestamps
        self._analyzed = 0
        self._denied = 0
        self._model = self._build_model()
        logger.info("FraudEngine initialized (rules + IsolationForest)")

    def _build_model(self):
        """
        Train a lightweight IsolationForest on synthetic data.
        In production: train on real historical fraud data.
        """
        np.random.seed(42)
        # Normal transactions: low amount, low velocity
        normal = np.column_stack([
            np.random.lognormal(mean=4.0, sigma=1.2, size=800),  # amounts 10–1000
            np.random.randint(0, 3, size=800),                    # velocity 0-2
            np.zeros(800),                                        # no high-amount flag
        ])
        # Fraudulent transactions: high amount, high velocity
        fraud = np.column_stack([
            np.random.lognormal(mean=8.0, sigma=0.5, size=200),  # amounts > 2000
            np.random.randint(5, 20, size=200),                   # high velocity
            np.ones(200),                                         # high-amount flag
        ])
        X = np.vstack([normal, fraud])
        model = IsolationForest(contamination=0.2, random_state=42, n_estimators=100)
        model.fit(X)
        logger.info("IsolationForest model trained")
        return model

    def _velocity(self, sender_id: str) -> int:
        """Count recent transactions for a sender within the velocity window."""
        now = datetime.utcnow()
        cutoff = now - timedelta(seconds=VELOCITY_WINDOW_SECS)
        with self._lock:
            history = self._sender_history[sender_id]
            # Remove old entries
            while history and history[0] < cutoff:
                history.popleft()
            count = len(history)
            history.append(now)
        return count

    def _rule_score(self, amount: float, velocity: int, currency: str) -> tuple[float, list]:
        """
        Rule-based scoring. Returns (score 0.0–1.0, list of flags).
        """
        score = 0.0
        flags = []

        # High-value transaction
        if amount > 9000:
            score += 0.50
            flags.append('high_value_transaction')
        elif amount > 5000:
            score += 0.25
            flags.append('elevated_value')
        elif amount > 2000:
            score += 0.10
            flags.append('moderate_value')

        # Velocity check
        if velocity > VELOCITY_LIMIT:
            score += 0.40
            flags.append(f'velocity_exceeded:{velocity}/min')
        elif velocity >= 3:
            score += 0.15
            flags.append(f'elevated_velocity:{velocity}/min')

        # Unusual amount patterns (round numbers sometimes fraudulent)
        if amount > 100 and amount % 1000 == 0:
            score += 0.05
            flags.append('round_amount')

        return min(score, 1.0), flags

    def _ml_score(self, amount: float, velocity: int) -> float:
        """
        ML anomaly score using IsolationForest.
        Returns normalized score 0.0–1.0 (higher = more anomalous).
        """
        high_amount_flag = 1.0 if amount > 5000 else 0.0
        features = np.array([[amount, velocity, high_amount_flag]])
        raw_score = self._model.decision_function(features)[0]
        # IsolationForest: negative = anomalous, positive = normal
        # Normalize to 0–1: more negative → higher fraud score
        normalized = max(0.0, min(1.0, (-raw_score + 0.5)))
        return normalized

    def analyze(self, data: dict) -> dict:
        """
        Full fraud analysis pipeline.
        Returns fraud_score, flags, decision.
        """
        payment_id = data.get('payment_id', 'unknown')
        amount = float(data.get('amount', 0))
        sender_id = str(data.get('sender_id', ''))
        currency = str(data.get('currency', 'USD'))

        # Layer 1: Rules
        velocity = self._velocity(sender_id)
        rule_score, flags = self._rule_score(amount, velocity, currency)

        # Layer 2: ML
        ml_score = self._ml_score(amount, velocity)

        # Combine: rules weighted more (0.6) than ML (0.4)
        final_score = round(0.6 * rule_score + 0.4 * ml_score, 4)

        # Decision
        if final_score >= THRESHOLD_DENY:
            decision = 'deny'
        elif final_score >= THRESHOLD_REVIEW:
            decision = 'review'
            flags.append('manual_review_required')
        else:
            decision = 'approve'

        with self._lock:
            self._analyzed += 1
            if decision == 'deny':
                self._denied += 1

        return {
            'payment_id': payment_id,
            'fraud_score': final_score,
            'rule_score': round(rule_score, 4),
            'ml_score': round(ml_score, 4),
            'flags': flags,
            'decision': decision,
            'velocity': velocity,
            'analyzed_at': datetime.utcnow().isoformat() + 'Z',
        }

    def model_info(self) -> dict:
        return {'type': 'IsolationForest', 'n_estimators': 100, 'contamination': 0.2}

    def get_stats(self) -> dict:
        with self._lock:
            deny_rate = round(self._denied / self._analyzed, 4) if self._analyzed else 0
            return {
                'total_analyzed': self._analyzed,
                'total_denied': self._denied,
                'deny_rate': deny_rate,
                'model': self.model_info(),
            }
