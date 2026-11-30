import express from 'express';
import helmet from 'helmet';
import cors from 'cors';
import morgan from 'morgan';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import config from './config/index.js';
import { errorHandler } from './middleware/errorHandler.js';

const __dirname = path.dirname(fileURLToPath(import.meta.url));

// Routes
import readingRoutes from './routes/readingRoutes.js';
import locationRoutes from './routes/locationRoutes.js';
import dashboardRoutes from './routes/dashboardRoutes.js';
import exportRoutes from './routes/exportRoutes.js';
import compassRoutes from './routes/compassRoutes.js';
import aiRoutes from './routes/aiRoutes.js';
import photoRoutes from './routes/photoRoutes.js';
import assessRoutes from './routes/assessRoutes.js';
import plantAdviceRoutes from './routes/plantAdviceRoutes.js';
import deviceRoutes from './routes/deviceRoutes.js';
import externalRoutes from './routes/externalRoutes.js';
import iotRoutes from './routes/iotRoutes.js';

const app = express();

// Global middleware
app.use(helmet({ contentSecurityPolicy: false })); // disable CSP so PDFs can open inline
app.use(cors({ origin: config.corsOrigin }));
app.use(morgan(config.isDev ? 'dev' : 'combined'));
app.use(express.json());

// API routes
app.use('/api/v1/readings', readingRoutes);
app.use('/api/v1/locations', locationRoutes);
app.use('/api/v1/dashboard', dashboardRoutes);
app.use('/api/v1/export', exportRoutes);
app.use('/api/v1/compass', compassRoutes);
app.use('/api/v1/locations', photoRoutes);
app.use('/api/v1/ai', aiRoutes);
app.use('/api/v1/assess', assessRoutes);
app.use('/api/v1/plant-advice', plantAdviceRoutes);
app.use('/api/v1/devices', deviceRoutes);
app.use('/api/v1/external', externalRoutes);
app.use('/api/v1/iot', iotRoutes);

// Static files: serve journal PDFs so frontend can link directly
// Path: /jurnal/<filename>.pdf → resolves to <project-root>/jurnal/<filename>.pdf
const jurnalDir = path.resolve(__dirname, '..', '..', 'jurnal');
app.use('/jurnal', express.static(jurnalDir, {
  setHeaders: (res, filePath) => {
    if (filePath.endsWith('.pdf')) {
      res.setHeader('Content-Type', 'application/pdf');
      res.setHeader('Content-Disposition', 'inline');
    }
  },
}));

// Static files: serve images
const tanamanDir = path.resolve(__dirname, '..', '..', 'images', 'tanaman');
app.use('/images/tanaman', express.static(tanamanDir));

// Health check
app.get('/api/v1/health', (_req, res) => {
  res.json({ success: true, data: { status: 'ok', timestamp: new Date().toISOString() } });
});

// Error handler (must be last)
app.use(errorHandler);

export default app;
