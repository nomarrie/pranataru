import asyncio
import json
import sqlite3
import sys
import os

sys.path.append(os.path.join(os.path.dirname(__file__), 'pranataru-ai'))
# wait, it's easier to just query the running localhost:8000/api/v1/assess

import urllib.request

def generate_updates():
    # fetch locations from backend
    req = urllib.request.Request("http://localhost:3000/api/v1/locations")
    with urllib.request.urlopen(req) as response:
        data = json.loads(response.read().decode())
        
    locations = data.get("data", [])
    
    sql_statements = []
    
    print(f"Assessing {len(locations)} locations...")
    
    for loc in locations:
        loc_id = loc["id"]
        lat = loc["lat"]
        lon = loc["lon"]
        
        url = f"http://localhost:8000/api/v1/assess?lat={lat}&lon={lon}"
        try:
            req = urllib.request.Request(url)
            with urllib.request.urlopen(req) as response:
                res_data = json.loads(response.read().decode())
                if res_data["success"]:
                    score = res_data["data"]["green_priority_score"]
                    status = res_data["data"]["status"]
                    pm25 = res_data["data"]["pm25"]["value"]
                    ndvi = res_data["data"]["ndvi_adjusted"]
                    
                    sql = f"UPDATE scores SET green_priority_score = {score}, status = '{status}', pm25_avg = {pm25}, ndvi_value = {ndvi} WHERE location_id = '{loc_id}';"
                    sql_statements.append(sql)
                    print(f"Success: {loc['kota']} -> {score} ({status})")
                else:
                    print(f"Failed to assess {loc['kota']}")
        except Exception as e:
            print(f"Error on {loc['kota']}: {e}")
            
    with open("pranataru-server/src/database/seeds/003_real_scores.sql", "w") as f:
        f.write("BEGIN TRANSACTION;\n")
        for stmt in sql_statements:
            f.write(stmt + "\n")
        f.write("COMMIT;\n")
        
    print("Saved to 003_real_scores.sql")

if __name__ == "__main__":
    generate_updates()
