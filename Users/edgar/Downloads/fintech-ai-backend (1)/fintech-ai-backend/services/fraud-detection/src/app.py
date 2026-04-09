"""
Fraud Detection Service
=======================
Real-time fraud scoring using rule-based engine + ML model (IsolationForest).

Flow:
  Payments API → POST /analyze → FraudEngine → score + decision
"""

from flask import Flask, request, jsonify
import logging
import os
from fraud_engine import FraudEngine

app = Flask(__name__)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s'
)
logger = logging.getLogger(__name__)

engine = FraudEngine()

@app.route('/health', methods=['GET'])
def health():
    return jsonify({'status': 'ok', 'service': 'fraud-detection', 'model': engine.model_info()})

@app.route('/analyze', methods=['POST'])
def analyze():
    data = request.get_json()
    if not data:
        return jsonify({'error': 'No data provided'}), 400

    required = ['payment_id', 'amount', 'sender_id']
    for field in required:
        if field not in data:
            return jsonify({'error': f'Missing field: {field}'}), 400

    result = engine.analyze(data)
    logger.info(f"Analyzed payment {data['payment_id']}: score={result['fraud_score']:.3f} decision={result['decision']}")
    return jsonify(result)

@app.route('/stats', methods=['GET'])
def stats():
    return jsonify(engine.get_stats())

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5001))
    app.run(host='0.0.0.0', port=port, debug=False)
