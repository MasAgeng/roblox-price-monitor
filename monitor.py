
import json
import os
import urllib.request
import urllib.error

ITEMS = {
    "14475035016": "Winter Essentials",
    "14847637885": "Spooky Pumpkin Head",
}

STATE_FILE = "state.json"
WEBHOOK = os.environ["DISCORD_WEBHOOK_URL"]


def get_price(asset_id):
    url = (
        f"https://catalog.roblox.com/v1/catalog/items/"
        f"{asset_id}/details?itemType=Asset"
    )
    req = urllib.request.Request(
        url, headers={"User-Agent": "RobloxPriceMonitor/1.0"}
    )
    with urllib.request.urlopen(req, timeout=20) as response:
        data = json.loads(response.read())

    price = data.get("lowestPrice")
    if price is None:
        price = data.get("lowestResalePrice")

    return int(price) if price is not None else None


def send_discord(message):
    body = json.dumps({"content": message}).encode()
    req = urllib.request.Request(
        WEBHOOK,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as response:
        response.read()


try:
    with open(STATE_FILE, "r") as f:
        state = json.load(f)
except FileNotFoundError:
    state = {}

changed = False

for asset_id, name in ITEMS.items():
    try:
        current = get_price(asset_id)
        if current is None:
            print(f"{name}: no reseller price available")
            continue

        previous = state.get(asset_id)

        if previous is None:
            print(f"{name}: initial baseline = {current} Robux")
        elif current < previous:
            message = (
                f"🔔 **NEW LOW LISTING!**\n"
                f"Item: {name}\n"
                f"Previous lowest: {previous:,} Robux\n"
                f"New lowest: **{current:,} Robux**\n"
                f"https://www.roblox.com/catalog/{asset_id}"
            )
            send_discord(message)
            print(message)

        if previous != current:
            state[asset_id] = current
            changed = True

    except Exception as e:
        print(f"Error checking {name}: {e}")
        raise

if changed or not os.path.exists(STATE_FILE):
    with open(STATE_FILE, "w") as f:
        json.dump(state, f, indent=2)
