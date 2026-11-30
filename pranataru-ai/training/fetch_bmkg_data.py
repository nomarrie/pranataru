"""
Real Historical Air Quality Data Fetcher

Fetches historical air quality data from Open-Meteo for BMKG stations.
Outputs real PM2.5 historical data for training instead of synthetic data.
"""

import json
import csv
import httpx
from pathlib import Path
from datetime import datetime, timedelta
import asyncio

STATIONS_PATH = Path(__file__).parent.parent / "data" / "bmkg_stations.json"
OUTPUT_PATH = Path(__file__).parent.parent / "data" / "bmkg_pm25_historical.csv"

async def fetch_station_data(client: httpx.AsyncClient, station: dict, start_date: str, end_date: str):
    url = "https://air-quality-api.open-meteo.com/v1/air-quality"
    params = {
        "latitude": station["lat"],
        "longitude": station["lon"],
        "hourly": "pm2_5",
        "start_date": start_date,
        "end_date": end_date,
        "timezone": "auto"
    }
    
    try:
        response = await client.get(url, params=params, timeout=15.0)
        response.raise_for_status()
        data = response.json()
        
        times = data["hourly"]["time"]
        pm25_vals = data["hourly"]["pm2_5"]
        
        # Group by day
        daily_data = {}
        for t, val in zip(times, pm25_vals):
            if val is None:
                continue
            day = t.split("T")[0]
            if day not in daily_data:
                daily_data[day] = []
            daily_data[day].append(val)
            
        rows = []
        for day, vals in daily_data.items():
            if not vals:
                continue
            import numpy as np
            avg_pm25 = np.mean(vals)
            rows.append({
                "tanggal": day,
                "kota": station["kota"],
                "provinsi": station["provinsi"],
                "lat": station["lat"],
                "lon": station["lon"],
                "pm25": round(avg_pm25, 2),
            })
        return rows
    except Exception as e:
        print(f"Error fetching data for {station['kota']}: {e}")
        return []

async def fetch_all_data():
    with open(STATIONS_PATH) as f:
        stations = json.load(f)["stations"]
        
    end_date = datetime.now() - timedelta(days=1)
    start_date = end_date - timedelta(days=30)  # Get last 30 days of real data
    
    start_str = start_date.strftime("%Y-%m-%d")
    end_str = end_date.strftime("%Y-%m-%d")
    
    print(f"Fetching real PM2.5 data for {len(stations)} stations from {start_str} to {end_str}...")
    
    all_rows = []
    async with httpx.AsyncClient() as client:
        for s in stations:
            r = await fetch_station_data(client, s, start_str, end_str)
            if r:
                all_rows.extend(r)
            await asyncio.sleep(1.0)  # Throttle untuk menghindari 429 Too Many Requests
            
    if not all_rows:
        print("Failed to fetch any real data.")
        return
        
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_PATH, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=all_rows[0].keys())
        writer.writeheader()
        writer.writerows(all_rows)
        
    print(f"Saved {len(all_rows)} real data rows to {OUTPUT_PATH}")

if __name__ == "__main__":
    asyncio.run(fetch_all_data())
