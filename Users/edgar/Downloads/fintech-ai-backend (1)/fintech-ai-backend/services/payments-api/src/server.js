require('dotenv').config();
const express = require('express');
const { initDB } = require('./models/database');
const paymentsRouter = require('./routes/payments');
const logger = require('./middleware/logger');
const errorHandler = require('./middleware/errorHandler');
const { startQueueWorker } = require('./queue/eventBus');

const app = express();
const PORT = process.env.PORT || 3000;

app.use(express.json());
app.use(logger.httpLogger);

// Health check
app.get('/health', (req, res) => {
  res.json({ status: 'ok', service: 'payments-api', timestamp: new Date().toISOString() });
});

// Routes
app.use('/payments', paymentsRouter);

// Error handler
app.use(errorHandler);

// Boot
async function start() {
  await initDB();
  startQueueWorker();
  app.listen(PORT, () => {
    logger.info(`Payments API running on port ${PORT}`);
    logger.info(`Event queue worker started`);
  });
}

start().catch(err => {
  logger.error('Failed to start server', { error: err.message });
  process.exit(1);
});

module.exports = app;
