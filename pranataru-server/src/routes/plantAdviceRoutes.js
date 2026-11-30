import { Router } from 'express';
import multer from 'multer';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import config from '../config/index.js';
import { rateLimiter } from '../middleware/rateLimiter.js';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const uploadsDir = path.resolve(__dirname, '../../uploads');
if (!fs.existsSync(uploadsDir)) fs.mkdirSync(uploadsDir, { recursive: true });

function safeUploadName(originalName) {
  const baseName = path.basename(originalName || 'plant-photo.jpg');
  return baseName.replace(/[^a-zA-Z0-9._-]/g, '_').slice(0, 120) || 'plant-photo.jpg';
}

const storage = multer.diskStorage({
  destination: (_req, _file, cb) => cb(null, uploadsDir),
  filename: (_req, file, cb) => cb(null, `advice-${Date.now()}-${safeUploadName(file.originalname)}`),
});
const ACCEPTED_IMAGE_TYPES = new Set(['image/jpeg', 'image/png', 'image/webp']);
const upload = multer({
  storage,
  limits: { fileSize: 10 * 1024 * 1024 },
  fileFilter: (_req, file, cb) => {
    if (ACCEPTED_IMAGE_TYPES.has(file.mimetype)) return cb(null, true);
    cb(new Error('File harus berupa gambar JPG, PNG, atau WEBP'));
  },
});

function cleanupUploadedFile(file) {
  if (!file?.path) return;
  fs.unlink(file.path, () => {});
}

function isSupportedImage(filePath) {
  const header = fs.readFileSync(filePath).subarray(0, 16);
  const isJpeg = header[0] === 0xff && header[1] === 0xd8 && header[2] === 0xff;
  const isPng = header.subarray(0, 8).equals(Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]));
  const isWebp = header.subarray(0, 4).toString('ascii') === 'RIFF'
    && header.subarray(8, 12).toString('ascii') === 'WEBP';
  return isJpeg || isPng || isWebp;
}

function handleUpload(req, res, next) {
  upload.single('file')(req, res, (err) => {
    if (!err) return next();
    const status = err instanceof multer.MulterError ? 400 : 415;
    return res.status(status).json({ success: false, error: { message: err.message } });
  });
}

const router = Router();

router.post('/', rateLimiter, handleUpload, async (req, res, next) => {
  try {
    if (!req.file) return res.status(400).json({ success: false, error: { message: 'File foto diperlukan' } });
    if (!isSupportedImage(req.file.path)) {
      cleanupUploadedFile(req.file);
      return res.status(415).json({ success: false, error: { message: 'File bukan gambar JPG, PNG, atau WEBP yang valid' } });
    }

    // Read file → base64
    const filePath = req.file.path;
    const buffer = fs.readFileSync(filePath);
    const imageBase64 = buffer.toString('base64');

    // Clean up uploaded file
    cleanupUploadedFile(req.file);

    // Forward to AI server
    if (!config.aiServerUrl) {
      return res.status(503).json({ success: false, error: { message: 'AI server tidak tersedia' } });
    }

    const body = { image_base64: imageBase64 };
    const lat = req.body.lat || req.query.lat;
    const lon = req.body.lon || req.query.lon;
    if (lat && lon) {
      body.lat = parseFloat(lat);
      body.lon = parseFloat(lon);
    }

    const aiRes = await fetch(`${config.aiServerUrl}/api/v1/plant-advice`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
      signal: AbortSignal.timeout(config.aiTimeoutMs),
    });

    if (!aiRes.ok) {
      const errText = await aiRes.text();
      let message = errText || 'Gagal menganalisis foto lahan';
      try {
        const parsed = JSON.parse(errText);
        if (typeof parsed?.detail === 'string' && parsed.detail.trim()) {
          message = parsed.detail.trim();
        } else if (typeof parsed?.error?.message === 'string' && parsed.error.message.trim()) {
          message = parsed.error.message.trim();
        }
      } catch {
        // keep plain text error
      }
      return res.status(aiRes.status).json({ success: false, error: { message } });
    }

    const aiData = await aiRes.json();
    res.json(aiData);
  } catch (err) {
    cleanupUploadedFile(req.file);
    if (err.name === 'TimeoutError' || err.name === 'AbortError') {
      return res.status(504).json({ success: false, error: { message: 'AI server timeout' } });
    }
    next(err);
  }
});

router.post('/llm', rateLimiter, async (req, res, next) => {
  try {
    if (!config.aiServerUrl) {
      return res.status(503).json({ success: false, error: { message: 'AI server tidak tersedia' } });
    }

    // Set a much longer timeout for the LLM call (e.g. 300 seconds / 5 minutes)
    const llmTimeoutMs = 300000;

    const aiRes = await fetch(`${config.aiServerUrl}/api/v1/plant-advice-llm`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(req.body),
      signal: AbortSignal.timeout(llmTimeoutMs),
    });

    if (!aiRes.ok) {
      const errText = await aiRes.text();
      let message = errText || 'Gagal menganalisis foto lahan';
      try {
        const parsed = JSON.parse(errText);
        if (typeof parsed?.detail === 'string' && parsed.detail.trim()) {
          message = parsed.detail.trim();
        } else if (typeof parsed?.error?.message === 'string' && parsed.error.message.trim()) {
          message = parsed.error.message.trim();
        }
      } catch {
        // keep plain text error
      }
      return res.status(aiRes.status).json({ success: false, error: { message } });
    }

    const aiData = await aiRes.json();
    res.json(aiData);
  } catch (err) {
    if (err.name === 'TimeoutError' || err.name === 'AbortError') {
      return res.status(504).json({ success: false, error: { message: 'AI server timeout saat menunggu LLM' } });
    }
    next(err);
  }
});

export default router;
