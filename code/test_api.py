import os, requests, json

API_KEY = os.environ.get("PROFOUND_API_KEY", "")
BASE = "https://api.tryprofound.com"
CATEGORY_ID = "7943f355-67f3-4792-b172-981db56ef33c"
headers = {"X-API-Key": API_KEY, "Content-Type": "application/json"}

print("调实时 Visibility 报表…")
r = requests.post(f"{BASE}/v1/reports/visibility", headers=headers, json={
    "category_id": CATEGORY_ID,
    "start_date": "2026-05-30",
    "end_date": "2026-06-05",
    "metrics": ["visibility_score", "share_of_voice", "average_position"],
    "group_by": ["asset", "platform"],
})
print("状态码:", r.status_code)
data = r.json()
print(json.dumps(data if isinstance(data, dict) else data[:3], indent=2, ensure_ascii=False))