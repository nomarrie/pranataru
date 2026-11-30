import * as locationService from './locationService.js';
import config from '../config/index.js';

const OSM_BASE = 'https://nominatim.openstreetmap.org';

// Map OSM tags to PranaTaru area types
function osmToAreaType(osmData) {
  const tags = {
    category: osmData.category || '',
    type: osmData.type || '',
    addresstype: osmData.addresstype || '',
  };

  // Coast/beach
  if (tags.category === 'water' || tags.type === 'beach' ||
      tags.category === 'natural' && ['coastline', 'beach'].includes(tags.type)) {
    return 'pantai';
  }

  // Urban
  if (['city', 'town', 'suburb', 'neighbourhood'].includes(tags.addresstype) ||
      tags.category === 'building' || tags.type === 'apartments') {
    return 'kota';
  }

  // Hotel/resort
  if (tags.type === 'hotel' || tags.type === 'hostel' || tags.type === 'resort') {
    return 'hotel';
  }

  // Village/rural
  if (tags.addresstype === 'village' || tags.addresstype === 'hamlet' ||
      tags.type === 'farmland' || tags.type === 'farm') {
    return 'desa';
  }

  // Forest
  if (tags.category === 'natural' && ['wood', 'forest', 'tree'].includes(tags.type)) {
    return 'hutan';
  }

  return 'kota'; // default
}

function heuristicClassify(lat, lon) {
  // Simple heuristic based on lat/lon patterns
  // Near equator + coastal areas → pantai
  const absLat = Math.abs(lat);
  if (absLat < 1 && lon > 100 && lon < 120) return 'pantai'; // Indonesian coastal

  // Default: city/urban context
  return 'kota';
}

export async function classifyLocation(locationId) {
  const location = locationService.findById(locationId);
  if (!location) throw new Error('Location not found');

  let areaType = 'kota';

  try {
    const url = `${OSM_BASE}/reverse?lat=${location.lat}&lon=${location.lon}&format=jsonv2`;
    const response = await fetch(url, {
      headers: {
        'User-Agent': config.nominatimUserAgent,
        'Accept': 'application/json',
      },
    });

    if (response.ok) {
      const data = await response.json();
      areaType = osmToAreaType(data);
    } else {
      areaType = heuristicClassify(location.lat, location.lon);
    }
  } catch {
    areaType = heuristicClassify(location.lat, location.lon);
  }

  locationService.updateAreaType(locationId, areaType);
  return areaType;
}
