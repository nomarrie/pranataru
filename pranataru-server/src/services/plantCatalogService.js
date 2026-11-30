import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const catalogPath = path.resolve(__dirname, '../../../pranataru-ai/data/bali_plants.json');

let cachedCatalog = null;

function loadCatalog() {
  if (cachedCatalog) return cachedCatalog;
  try {
    const raw = fs.readFileSync(catalogPath, 'utf-8');
    cachedCatalog = JSON.parse(raw);
  } catch (err) {
    console.warn(`[PlantCatalog] Failed to load Bali catalog: ${err.message}`);
    cachedCatalog = { region: 'Bali, Indonesia', plants: [] };
  }
  return cachedCatalog;
}

function statusCategoryBonus(status, category, areaType) {
  const high = new Set(['peneduh', 'konservasi']);
  const medium = new Set(['peneduh', 'buah', 'konservasi']);
  const low = new Set(['hias', 'herbal', 'buah']);

  if (areaType === 'pantai' && category === 'pantai') return 18;
  if (areaType === 'hotel' && category === 'hias') return 16;
  if (areaType === 'hutan' && category === 'konservasi') return 18;
  if (status === 'Tinggi' && high.has(category)) return 16;
  if (status === 'Sedang' && medium.has(category)) return 13;
  if (status === 'Rendah' && low.has(category)) return 11;
  return 0;
}

function areaMatches(plant, areaType) {
  const areas = plant.area || [];
  const normalizedArea = areaType === 'kota' ? 'urban' : areaType;
  if (areas.includes(areaType)) return true;
  if (normalizedArea === 'urban' && (areas.includes('hotel') || areas.includes('urban') || areas.includes('kota'))) return true;
  if (normalizedArea === 'hotel' && areas.includes('urban')) return true;
  if (areaType === 'hutan' && areas.includes('desa')) return true;
  return false;
}

function buildReason(plant, areaType, status) {
  const parts = [];
  const sentence = (text) => {
    if (!text) return '';
    return /[.!?]$/.test(text) ? text : `${text}.`;
  };
  if (plant.manfaat) parts.push(sentence(plant.manfaat));
  if (areaMatches(plant, areaType)) parts.push(`Cocok untuk konteks ${areaType}.`);
  if (
    status === 'Tinggi'
    && (Number(plant.co2PerYear || 0) >= 45 || ['peneduh', 'konservasi', 'pantai'].includes(plant.category))
  ) {
    parts.push('Diprioritaskan karena kontribusi peneduh/karbon lebih tinggi.');
  }
  if (plant.tips) parts.push(`Tips: ${sentence(plant.tips)}`);
  return parts.join(' ');
}

export function getPlantRecommendations(areaType = 'unknown', status = 'Rendah', limit = 4) {
  const catalog = loadCatalog();
  const plants = catalog.plants || [];
  const safeArea = areaType || 'unknown';
  const safeStatus = ['Rendah', 'Sedang', 'Tinggi'].includes(status) ? status : 'Rendah';

  const scored = plants.map(plant => {
    const areaScore = areaMatches(plant, safeArea) ? 42 : 0;
    const categoryScore = statusCategoryBonus(safeStatus, plant.category, safeArea);
    const carbonScore = Math.min(20, (Number(plant.co2PerYear || 0) / 100) * 20);
    const smallSpaceScore = ['kota', 'urban', 'hotel'].includes(safeArea) && Number(plant.spaceM2 || 99) <= 1.5 ? 8 : 0;
    const directUseScore = plant.area?.includes(safeArea) ? 8 : 0;
    const suitability = Math.round((areaScore + categoryScore + carbonScore + smallSpaceScore + directUseScore) * 10) / 10;

    return {
      ...plant,
      suitability,
    };
  });

  scored.sort((a, b) => {
    if (b.suitability !== a.suitability) return b.suitability - a.suitability;
    return Number(b.co2PerYear || 0) - Number(a.co2PerYear || 0);
  });

  return scored.slice(0, limit).map(plant => ({
    id: plant.id,
    nama: plant.nama,
    namaLatin: plant.namaLatin,
    alasan: buildReason(plant, safeArea, safeStatus),
    co2KgPerTahun: Number(plant.co2PerYear || 0),
    category: plant.category,
    manfaat: plant.manfaat || '',
    tips: plant.tips || '',
    spaceM2: plant.spaceM2 || null,
    suitability_score: plant.suitability,
    source: 'bali_plants_demo_catalog',
  }));
}

export function getPlantCatalogSummary() {
  const catalog = loadCatalog();
  return {
    region: catalog.region || 'Bali, Indonesia',
    count: catalog.plants?.length || 0,
    categories: catalog.categories || {},
    source: 'pranataru-ai/data/bali_plants.json',
  };
}
