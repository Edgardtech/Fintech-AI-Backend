const Database = require('better-sqlite3');
const path = require('path');
const logger = require('../middleware/logger');

const DB_PATH = process.env.DB_PATH || path.join(__dirname, '../../data/fintech.db');

let db;

function getDB() {
  if (!db) {
    db = new Database(DB_PATH);
    db.pragma('journal_mode = WAL');
    db.pragma('foreign_keys = ON');
  }
  return db;
}

async function initDB() {
  const database = getDB();

  database.exec(`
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
    );

    CREATE TABLE IF NOT EXISTS transactions (
      id TEXT PRIMARY KEY,
      payment_id TEXT NOT NULL,
      event_type TEXT NOT NULL,
      payload TEXT NOT NULL,
      processed_at TEXT NOT NULL,
      FOREIGN KEY (payment_id) REFERENCES payments(id)
    );

    CREATE TABLE IF NOT EXISTS fraud_alerts (
      id TEXT PRIMARY KEY,
      payment_id TEXT NOT NULL,
      sender_id TEXT NOT NULL,
      fraud_score REAL NOT NULL,
      flags TEXT NOT NULL,
      decision TEXT NOT NULL,
      created_at TEXT NOT NULL,
      FOREIGN KEY (payment_id) REFERENCES payments(id)
    );

    CREATE INDEX IF NOT EXISTS idx_payments_sender ON payments(sender_id);
    CREATE INDEX IF NOT EXISTS idx_payments_status ON payments(status);
    CREATE INDEX IF NOT EXISTS idx_transactions_payment ON transactions(payment_id);
  `);

  logger.info('Database initialized');
}

module.exports = { getDB, initDB };
