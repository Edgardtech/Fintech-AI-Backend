const express = require('express');
const router = express.Router();
const { v4: uuidv4 } = require('uuid');
const Joi = require('joi');
const { getDB } = require('../models/database');
const { publishEvent } = require('../queue/eventBus');
const logger = require('../middleware/logger');

// Validation schema
const paymentSchema = Joi.object({
  amount: Joi.number().positive().max(1_000_000).required(),
  currency: Joi.string().valid('USD', 'EUR', 'BRL', 'GBP').default('USD'),
  sender_id: Joi.string().alphanum().min(3).max(64).required(),
  receiver_id: Joi.string().alphanum().min(3).max(64).required(),
  description: Joi.string().max(255).optional(),
});

// POST /payments - Create a new payment
router.post('/', async (req, res, next) => {
  try {
    const { error, value } = paymentSchema.validate(req.body);
    if (error) {
      return res.status(400).json({ error: 'Validation failed', details: error.details[0].message });
    }

    const { amount, currency, sender_id, receiver_id, description } = value;

    const payment = {
      id: uuidv4(),
      amount,
      currency,
      sender_id,
      receiver_id,
      description: description || null,
      status: 'pending',
      fraud_score: null,
      fraud_flags: null,
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
    };

    const db = getDB();
    db.prepare(`
      INSERT INTO payments (id, amount, currency, sender_id, receiver_id, description, status, fraud_score, fraud_flags, created_at, updated_at)
      VALUES (@id, @amount, @currency, @sender_id, @receiver_id, @description, @status, @fraud_score, @fraud_flags, @created_at, @updated_at)
    `).run(payment);

    // Log transaction event
    db.prepare(`
      INSERT INTO transactions (id, payment_id, event_type, payload, processed_at)
      VALUES (?, ?, ?, ?, ?)
    `).run(uuidv4(), payment.id, 'payment.created', JSON.stringify(payment), new Date().toISOString());

    // Publish to event queue for async fraud check
    await publishEvent('payment.created', payment);

    logger.info('Payment created', { payment_id: payment.id, amount, sender_id });

    res.status(202).json({
      payment_id: payment.id,
      status: 'pending',
      message: 'Payment accepted and queued for fraud analysis',
      _links: { self: `/payments/${payment.id}` }
    });
  } catch (err) {
    next(err);
  }
});

// GET /payments/:id - Get payment status
router.get('/:id', (req, res, next) => {
  try {
    const db = getDB();
    const payment = db.prepare('SELECT * FROM payments WHERE id = ?').get(req.params.id);

    if (!payment) {
      return res.status(404).json({ error: 'Payment not found' });
    }

    // Parse JSON fields
    if (payment.fraud_flags) {
      try { payment.fraud_flags = JSON.parse(payment.fraud_flags); } catch (_) {}
    }

    res.json(payment);
  } catch (err) {
    next(err);
  }
});

// GET /payments - List payments (with optional filters)
router.get('/', (req, res, next) => {
  try {
    const { sender_id, status, limit = 20, offset = 0 } = req.query;
    const db = getDB();

    let query = 'SELECT * FROM payments WHERE 1=1';
    const params = [];

    if (sender_id) { query += ' AND sender_id = ?'; params.push(sender_id); }
    if (status) { query += ' AND status = ?'; params.push(status); }

    query += ' ORDER BY created_at DESC LIMIT ? OFFSET ?';
    params.push(Number(limit), Number(offset));

    const payments = db.prepare(query).all(...params);
    const total = db.prepare('SELECT COUNT(*) as count FROM payments').get().count;

    res.json({ data: payments, total, limit: Number(limit), offset: Number(offset) });
  } catch (err) {
    next(err);
  }
});

// GET /payments/:id/transactions - Get all events for a payment
router.get('/:id/transactions', (req, res, next) => {
  try {
    const db = getDB();
    const payment = db.prepare('SELECT id FROM payments WHERE id = ?').get(req.params.id);
    if (!payment) return res.status(404).json({ error: 'Payment not found' });

    const transactions = db.prepare(
      'SELECT * FROM transactions WHERE payment_id = ? ORDER BY processed_at ASC'
    ).all(req.params.id);

    res.json({ payment_id: req.params.id, events: transactions });
  } catch (err) {
    next(err);
  }
});

// POST /payments/simulate - Simulate a batch of transactions (demo endpoint)
router.post('/simulate/batch', async (req, res, next) => {
  try {
    const count = Math.min(req.body.count || 5, 50);
    const senders = ['user_alice', 'user_bob', 'user_carlos', 'user_diana', 'user_eve'];
    const receivers = ['merchant_001', 'merchant_002', 'merchant_003', 'store_xyz'];
    const results = [];

    const db = getDB();
    const insertPayment = db.prepare(`
      INSERT INTO payments (id, amount, currency, sender_id, receiver_id, description, status, fraud_score, fraud_flags, created_at, updated_at)
      VALUES (@id, @amount, @currency, @sender_id, @receiver_id, @description, @status, @fraud_score, @fraud_flags, @created_at, @updated_at)
    `);
    const insertTx = db.prepare(`
      INSERT INTO transactions (id, payment_id, event_type, payload, processed_at) VALUES (?, ?, ?, ?, ?)
    `);

    for (let i = 0; i < count; i++) {
      const payment = {
        id: uuidv4(),
        amount: parseFloat((Math.random() * 9500 + 0.5).toFixed(2)),
        currency: ['USD', 'EUR', 'BRL'][Math.floor(Math.random() * 3)],
        sender_id: senders[Math.floor(Math.random() * senders.length)],
        receiver_id: receivers[Math.floor(Math.random() * receivers.length)],
        description: `Simulated transaction #${i + 1}`,
        status: 'pending',
        fraud_score: null,
        fraud_flags: null,
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
      };

      insertPayment.run(payment);
      insertTx.run(uuidv4(), payment.id, 'payment.created', JSON.stringify(payment), new Date().toISOString());
      await publishEvent('payment.created', payment);
      results.push({ payment_id: payment.id, amount: payment.amount, sender_id: payment.sender_id });
    }

    logger.info(`Simulated ${count} transactions`);
    res.json({ simulated: count, payments: results });
  } catch (err) {
    next(err);
  }
});

module.exports = router;
