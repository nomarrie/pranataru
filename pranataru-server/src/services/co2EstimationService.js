import * as locationService from './locationService.js';

export function estimateForLocation(locationId) {
  const rec = locationService.getLatestRecommendation(locationId);
  if (!rec) {
    return {
      totalCo2KgPerYear: 0,
      plants: [],
      methodology: 'Belum ada rekomendasi tanaman untuk lokasi ini.',
    };
  }

  const plants = JSON.parse(rec.plant_list);
  const survivalRate = 0.8;
  const totalRaw = plants.reduce((sum, p) => sum + (p.co2KgPerTahun || 0), 0);
  const totalCo2KgPerYear = Math.round(totalRaw * survivalRate);

  return {
    totalCo2KgPerYear,
    plants: plants.map(p => ({
      nama: p.nama,
      namaLatin: p.namaLatin,
      co2KgPerYear: p.co2KgPerTahun,
      effectiveCo2KgPerYear: Math.round(p.co2KgPerTahun * survivalRate),
    })),
    methodology: `Estimasi berdasarkan ${plants.length} jenis tanaman dengan tingkat survival ${survivalRate * 100}%.`,
  };
}
