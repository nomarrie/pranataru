import urllib.request
import json

payload = {
    "locations": [
        {"id": "loc1", "lat": -8.0, "lon": 115.0}
    ],
    "year": None
}

req = urllib.request.Request(
    "http://127.0.0.1:8000/api/v1/assess-batch",
    data=json.dumps(payload).encode(),
    headers={"Content-Type": "application/json"}
)

try:
    with urllib.request.urlopen(req) as resp:
        print("Success:", resp.read().decode())
except urllib.error.HTTPError as e:
    print("Error:", e.code, e.read().decode())
