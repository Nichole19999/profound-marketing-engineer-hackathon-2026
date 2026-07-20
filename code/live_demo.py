"""
Demo script: live pull from Profound API.
Run this during the demo to show the system connects to real-time data.
"""
import os, requests, json, datetime

API_KEY = os.environ.get("PROFOUND_API_KEY", "")
BASE    = "https://api.tryprofound.com"
CAT_ID  = "7943f355-67f3-4792-b172-981db56ef33c"
headers = {"X-API-Key": API_KEY, "Content-Type": "application/json"}

end   = datetime.date.today().isoformat()
start = (datetime.date.today() - datetime.timedelta(days=7)).isoformat()

print(f"\n◆ Pulling live data from Profound API ({start} → {end})…\n")

# 1. Confirm org + category
cats = requests.get(f"{BASE}/v1/org/categories", headers=headers).json()
print(f"  Organization : {cats[0]['organization']['name']}")
print(f"  Category     : {cats[0]['name']} ({CAT_ID[:8]}…)")

# 2. Pull visibility
r = requests.post(f"{BASE}/v1/reports/visibility", headers=headers, json={
    "category_id": CAT_ID,
    "start_date": start, "end_date": end,
}).json()

rows = r if isinstance(r, list) else r.get("data", [r])
print(f"\n  Live visibility data — {len(rows)} row(s) returned")
for row in rows[:4]:
    asset = row.get("asset") or row.get("name","")
    plat  = row.get("platform","")
    score = row.get("visibility_score") or row.get("score","")
    if asset or plat:
        print(f"    {str(asset):20s} {str(plat):28s} score={score}")

print(f"\n◆ Live pull complete. Now see the full cross-engine split analysis →\n")