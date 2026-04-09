/**
 * EventBus - Simulates Kafka-like event streaming
 * In production: replace with node-rdkafka or kafkajs
 *
 * Flow: Payment → Event → Fraud Check → Result → DB Update
 */
const axios = require('axios');
const logger = require('../middleware/logger');
const { getDB } = require('../models/database');
const { v4: uuidv4 } = require('uuid');

const FRAUD_SERVICE_URL = process.env.FRAUD_SERVICE_URL || 'http://fraud-detection:5001';

// In-memory queue (simulates Kafka topic)
const eventQueue = [];
let isProcessing = false;

async function publishEvent(eventType, payload) {
  const event = {
    id: uuidv4(),
    type: eventType,
    payload,
    timestamp: new Date().toISOString(),
  };
  eventQueue.push(event);
  logger.info(`Event published: ${eventType}`, { event_id: event.id, payment_id: payload.id });
}

async function processEvent(event) {
  const { type, payload } = event;
  logger.info(`Processing event: ${type}`, { payment_id: payload.id });

  if (type === 'payment.created') {
    await runFraudCheck(payload);
  }
}

async function runFraudCheck(payment) {
  const db = getDB();

  try {
    const response = await axios.post(`${FRAUD_SERVICE_URL}/analyze`, {
      payment_id: payment.id,
      amount: payment.amount,
      currency: payment.currency,
      sender_id: payment.sender_id,
      receiver_id: payment.receiver_id,
    }, { timeout: 5000 });

    const { fraud_score, flags, decision } = response.data;
    const status = decision === 'approve' ? 'approved' : 'denied';

    db.prepare(`
      UPDATE payments
      SET status = ?, fraud_score = ?, fraud_flags = ?, updated_at = ?
      WHERE id = ?
    `).run(status, fraud_score, JSON.stringify(flags), new Date().toISOString(), payment.id);

    db.prepare(`
      INSERT INTO transactions (id, payment_id, event_type, payload, processed_at)
      VALUES (?, ?, ?, ?, ?)
    `).run(
      uuidv4(), payment.id, `payment.${status}`,
      JSON.stringify({ fraud_score, flags, decision }),
      new Date().toISOString()
    );

    if (status === 'denied') {
      db.prepare(`
        INSERT INTO fraud_alerts (id, payment_id, sender_id, fraud_score, flags, decision, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
      `).run(uuidv4(), payment.id, payment.sender_id, fraud_score, JSON.stringify(flags), decision, new Date().toISOString());
    }

    logger.info(`Fraud check complete`, { payment_id: payment.id, status, fraud_score });
  } catch (err) {
    // Fallback: if fraud service is down, auto-approve with warning
    logger.warn(`Fraud service unavailable, applying fallback rules`, { payment_id: payment.id, error: err.message });

    const fallbackScore = payment.amount > 5000 ? 0.6 : 0.1;
    const fallbackStatus = fallbackScore > 0.5 ? 'denied' : 'approved';

    db.prepare(`
      UPDATE payments SET status = ?, fraud_score = ?, fraud_flags = ?, updated_at = ? WHERE id = ?
    `).run(fallbackStatus, fallbackScore, JSON.stringify(['fallback_rules']), new Date().toISOString(), payment.id);

    db.prepare(`
      INSERT INTO transactions (id, payment_id, event_type, payload, processed_at)
      VALUES (?, ?, ?, ?, ?)
    `).run(uuidv4(), payment.id, `payment.${fallbackStatus}_fallback`, JSON.stringify({ fallbackScore }), new Date().toISOString());
  }
}

function startQueueWorker() {
  setInterval(async () => {
    if (isProcessing || eventQueue.length === 0) return;
    isProcessing = true;

    const event = eventQueue.shift();
    try {
      await processEvent(event);
    } catch (err) {
      logger.error('Queue worker error', { error: err.message });
    } finally {
      isProcessing = false;
    }
  }, 200); // Poll every 200ms

  logger.info('Event queue worker started (Kafka-simulated)');
}

module.exports = { publishEvent, startQueueWorker };
