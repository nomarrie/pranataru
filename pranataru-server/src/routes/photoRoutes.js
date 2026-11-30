import { Router } from 'express';
import { v4 as uuid } from 'uuid';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import db from '../database/connection.js';
import multer from 'multer';
import { computeAndSave } from '../services/scoringService.js';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const uploadsDir = path.join(__dirname, '../../uploads');
if (!fs.existsSync(uploadsDir)) fs.mkdirSync(uploadsDir, { recursive: true });

const storage = multer.diskStorage({
  destination: (_req, _file, cb) => cb(null, uploadsDir),
  filename: (_req, file, cb) => {
    const safeName = file.originalname.replace(/[^a-zA-Z0-9._-]/g, '_');
    cb(null, `${Date.now()}-${safeName}`);
  },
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

const findLocation = db.prepare('SELECT id FROM locations WHERE id = ?');
const insertPhoto = db.prepare(`
  INSERT INTO photos (id, location_id, filename, area_type_result, confidence, vision_source)
  VALUES (?, ?, ?, ?, ?, ?)
`);
const getPhotos = db.prepare('SELECT * FROM photos WHERE location_id = ? ORDER BY uploaded_at DESC');

const router = Router();

function cleanupUploadedFile(file) {
  if (!file?.path) return;
  try { fs.unlinkSync(file.path); } catch {}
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

router.post('/:id/photos', handleUpload, async (req, res, next) => {
  try {
    const locationId = req.params.id;
    const file = req.file;
    if (!file) return res.status(400).json({ success: false, error: { message: 'No file uploaded' } });
    if (!findLocation.get(locationId)) {
      cleanupUploadedFile(file);
      return res.status(404).json({ success: false, error: { message: 'Location not found' } });
    }
    if (!isSupportedImage(file.path)) {
      cleanupUploadedFile(file);
      return res.status(415).json({ success: false, error: { message: 'File bukan gambar JPG, PNG, atau WEBP yang valid' } });
    }

    const id = uuid();
    insertPhoto.run(id, locationId, file.filename, null, null, null);

    // Optional: send to AI server for classification
    let areaResult = null;
    const { default: config } = await import('../config/index.js');
    if (config.aiServerUrl) {
      try {
        const imgBuffer = fs.readFileSync(file.path);
        const base64 = imgBuffer.toString('base64');
        const aiRes = await fetch(`${config.aiServerUrl}/api/v1/classify-image`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ image_base64: base64, filename: file.filename }),
          signal: AbortSignal.timeout(10000),
        });
        if (aiRes.ok) {
          const aiData = await aiRes.json();
          if (aiData.success) {
            areaResult = aiData.data;
            db.prepare(`
              UPDATE photos
              SET area_type_result = ?, confidence = ?, vision_source = ?,
                vision_reasoning = ?, soil = ?, sunlight = ?, moisture = ?, ground = ?
              WHERE id = ?
            `).run(
              areaResult.area_type, areaResult.confidence, areaResult.source || 'heuristic',
              areaResult.reasoning || '', areaResult.soil || null, areaResult.sunlight || null,
              areaResult.moisture || null, areaResult.ground || null, id,
            );
            db.prepare('UPDATE locations SET area_type = ? WHERE id = ?')
              .run(areaResult.area_type, locationId);
          }
        }
      } catch (e) {
        console.warn('[Photo] AI classify failed:', e.message);
      }
    }

    const score = await computeAndSave(locationId);

    res.status(201).json({
      success: true,
      data: {
        id,
        filename: file.filename,
        area_type_result: areaResult?.area_type || null,
        confidence: areaResult?.confidence || null,
        vision_source: areaResult?.source || null,
        vision_reasoning: areaResult?.reasoning || '',
        score,
      },
    });
  } catch (err) {
    cleanupUploadedFile(req.file);
    next(err);
  }
});

router.get('/:id/photos', (req, res, next) => {
  try {
    const photos = getPhotos.all(req.params.id);
    res.json({ success: true, data: photos });
  } catch (err) { next(err); }
});

export default router;
