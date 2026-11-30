const API = '/api/v1';

async function parseJsonResponse(res) {
  const text = await res.text();
  if (!text) return {};
  try {
    return JSON.parse(text);
  } catch {
    const message = text.slice(0, 180) || `HTTP ${res.status}`;
    return { success: false, error: { message } };
  }
}

async function fetchJson(url, options = {}) {
  const res = await fetch(url, options);
  const json = await parseJsonResponse(res);
  if (!res.ok || !json.success) throw new Error(json.error?.message || `HTTP ${res.status}`);
  return json.data;
}

export async function getLocations() {
  return fetchJson(`${API}/locations`);
}

export async function getLocation(id) {
  return fetchJson(`${API}/locations/${id}`);
}

export async function getNdviHistory(id) {
  return fetchJson(`${API}/locations/${id}/ndvi-history`);
}

export async function getRecommendation(id) {
  return fetchJson(`${API}/locations/${id}/recommendation`);
}

export async function getCo2(id) {
  return fetchJson(`${API}/locations/${id}/co2-estimation`);
}

export async function getSummary() {
  return fetchJson(`${API}/dashboard/summary`);
}

export async function getAiStatus() {
  return fetchJson(`${API}/ai/status`);
}

export async function getExternalContext(locationId) {
  return fetchJson(`${API}/external/context?location_id=${encodeURIComponent(locationId)}`);
}

export async function getCompassTarget(lat, lon) {
  return fetchJson(`${API}/compass/target?lat=${lat}&lon=${lon}`);
}

export async function classifyLocation(id) {
  return fetchJson(`${API}/locations/${id}/classify`, { method: 'POST' });
}

export async function overrideAreaType(id, areaType) {
  return fetchJson(`${API}/locations/${id}/area-type`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ area_type: areaType }),
  });
}

export async function invalidateReading(id, reason) {
  return fetchJson(`${API}/readings/${id}/invalid`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ reason }),
  });
}

export async function uploadPhoto(id, file) {
  const form = new FormData();
  form.append('file', file);
  const res = await fetch(`${API}/locations/${id}/photos`, { method: 'POST', body: form });
  const json = await parseJsonResponse(res);
  if (!res.ok || !json.success) throw new Error(json.error?.message || 'Upload failed');
  return json.data;
}

export async function analyzeLlm(payload, onChunk) {
  const res = await fetch(`/ai-api/v1/analyze_llm`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  });
  
  if (!res.body) throw new Error("No readable stream");
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  let fullText = '';
  
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    
    let boundary = buffer.indexOf('\n\n');
    while (boundary !== -1) {
      const message = buffer.slice(0, boundary);
      buffer = buffer.slice(boundary + 2);
      
      if (message.startsWith('data: ')) {
        const dataStr = message.slice(6).trim();
        if (dataStr && dataStr !== '[DONE]') {
          try {
            const parsed = JSON.parse(dataStr);
            if (parsed.content) {
              fullText += parsed.content;
              if (onChunk) onChunk(fullText);
            }
          } catch (e) {
            console.error("SSE parse error", e);
          }
        }
      }
      boundary = buffer.indexOf('\n\n');
    }
  }
  return fullText;
}
