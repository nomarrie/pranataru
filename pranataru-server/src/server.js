import http from 'node:http';
import { Server } from 'socket.io';
import app from './app.js';
import config from './config/index.js';
import { setupSocket } from './websocket/index.js';
import { registerSubscribers } from './events/subscribers.js';
import { startNdviJob } from './jobs/ndviScheduler.js';
import db from './database/connection.js';

const server = http.createServer(app);

const io = new Server(server, {
  cors: {
    origin: config.corsOrigin,
    methods: ['GET', 'POST'],
  },
});

// Initialize all systems
setupSocket(io);
registerSubscribers();
startNdviJob();

server.listen(config.port, () => {
  console.log(`
╔══════════════════════════════════════╗
║        PranaTaru — Server           ║
║──────────────────────────────────────║
║  Port : ${config.port.toString().padEnd(4)}                    ║
║  Mode : ${config.isDev ? 'Development'.padEnd(12) : 'Production'.padEnd(12)}       ║
║  DB   : ${config.dbPath}  ║
║  WS   : Socket.IO active            ║
╚══════════════════════════════════════╝
  `);
});

// Graceful shutdown
function shutdown(signal) {
  console.log(`\n[Server] ${signal} received — shutting down...`);
  io.close(() => {
    db.close();
    console.log('[Server] HTTP & WS server closed.');
    process.exit(0);
  });
  setTimeout(() => {
    db.close();
    console.error('[Server] Forced shutdown.');
    process.exit(1);
  }, 10000).unref();
}

process.on('SIGTERM', () => shutdown('SIGTERM'));
process.on('SIGINT', () => shutdown('SIGINT'));
