import asyncio
import httpx
import json

async def main():
    prompt = "Kamu asisten AI. Analisis data satelit lokasi ini:\n- Polusi NO2 (PM2.5 Proxy): 20.0\n- Suhu LST: 30.0°C\n- NDVI: 0.5\n- Area: kota\n- Prioritas Penghijauan: Sedang\n\nBuat analisis (2 kalimat detail) dan saran_aksi (1 kalimat spesifik).\nKembalikan JSON: {\"reasoning\": \"...\", \"saran_aksi\": \"...\"}"
    
    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(
            "http://127.0.0.1:8080/v1/chat/completions",
            json={
                "model": "Qwen3.5",
                "messages": [
                    {"role": "system", "content": "Kamu membalas JSON pendek."},
                    {"role": "user", "content": prompt}
                ],
                "temperature": 0.4,
                "max_tokens": 150,
                "response_format": {"type": "json_object"}
            }
        )
        print("Status:", resp.status_code)
        print("Raw Body:", repr(resp.text))
        try:
            print("JSON:", resp.json())
        except Exception as e:
            print("JSON Error:", e)

asyncio.run(main())
