"""Instagram setup helper (laptop par, ek baar):
python tools/get_instagram_token.py APP_ID APP_SECRET SHORT_LIVED_USER_TOKEN
Graph API Explorer se short token lo; ye long-lived Page token + IG_USER_ID nikal deta hai."""
import sys
import requests

G = "https://graph.facebook.com/v23.0"
app_id, app_secret, short = sys.argv[1:4]
r = requests.get(f"{G}/oauth/access_token", params={
    "grant_type": "fb_exchange_token", "client_id": app_id,
    "client_secret": app_secret, "fb_exchange_token": short}, timeout=30)
r.raise_for_status()
long_user = r.json()["access_token"]
pages = requests.get(f"{G}/me/accounts", timeout=30, params={
    "access_token": long_user, "fields": "id,name,access_token,instagram_business_account"}).json()
for p in pages.get("data", []):
    ig = (p.get("instagram_business_account") or {}).get("id")
    print(f"\nPage: {p['name']}\n  IG_USER_ID      = {ig or '(is page se IG linked nahi)'}"
          f"\n  IG_ACCESS_TOKEN = {p['access_token']}")
if not pages.get("data"):
    print(pages)
