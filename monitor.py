
import json
import os
import time
import urllib.request
import urllib.error
from pathlib import Path

WEBHOOK = os.environ["DISCORD_WEBHOOK_URL"]
STATE_FILE = Path("state.json")

ITEMS = {
    "14475035016": "Winter Essentials",
    "14847637885": "Spooky Pumpkin Head",
}

LIMIT = 100


def api_get(url):
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "RobloxLimitedMonitor/1.0"}
    )

    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < 2:
                time.sleep(5 * (attempt + 1))
                continue
            raise

    raise RuntimeError("Roblox API request failed")


def get_listings(asset_id):
    url = (
        f"https://economy.roblox.com/v1/assets/"
        f"{asset_id}/resellers?limit={LIMIT}"
    )

    data = api_get(url)
    listings = {}

    for item in data.get("data", []):
        listing_id = item.get("userAssetId")
        price = item.get("price")

        if listing_id is None or price is None:
            continue

        seller = item.get("seller") or {}

        listings[str(listing_id)] = {
            "price": int(price),
            "seller_id": seller.get("id"),
            "seller_name": seller.get("name", "Unknown"),
            "serial": item.get("serialNumber"),
        }

    return listings


def send_discord(message):
    payload = json.dumps({
        "content": message,
        "allowed_mentions": {"parse": []}
    }).encode("utf-8")

    req = urllib.request.Request(
        WEBHOOK,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    with urllib.request.urlopen(req, timeout=30) as response:
        response.read()


def fmt_listing(listing):
    seller = listing.get("seller_name") or "Unknown"
    price = listing["price"]
    serial = listing.get("serial")

    result = f"{price:,} Robux | Seller: {seller}"

    if serial is not None:
        result += f" | Serial: #{serial}"

    return result


def chunks(lines, max_chars=1700):
    result = []
    current = ""

    for line in lines:
        candidate = current + "\n" + line if current else line

        if len(candidate) > max_chars and current:
            result.append(current)
            current = line
        else:
            current = candidate

    if current:
        result.append(current)

    return result


# Load saved state
try:
    state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
except (FileNotFoundError, json.JSONDecodeError):
    state = {}

if not isinstance(state, dict) or not isinstance(state.get("items"), dict):
    state = {"items": {}}

new_state = {"items": {}}
all_messages = []
initialized = []

for asset_id, name in ITEMS.items():
    print(f"Checking {name} ({asset_id})")

    # If this fails, stop the run and do not overwrite saved state.
    current = get_listings(asset_id)

    previous = state["items"].get(asset_id)
    link = f"https://www.roblox.com/catalog/{asset_id}"

    # First run: save baseline, don't report old listings as new.
    if not isinstance(previous, dict) or not isinstance(previous.get("listings"), dict):
        new_state["items"][asset_id] = {
            "listings": current
        }
        initialized.append(f"{name}: {len(current)} listings recorded")
        print(f"Baseline created: {len(current)} listings")
        continue

    old = previous["listings"]

    added = set(current) - set(old)
    removed = set(old) - set(current)
    changed = [
        listing_id for listing_id in set(current) & set(old)
        if current[listing_id]["price"] != old[listing_id]["price"]
    ]

    events = []

    for listing_id in added:
        listing = current[listing_id]
        events.append(
            f"🆕 NEW LISTING\n"
            f"{fmt_listing(listing)}\n"
            f"Listing ID: {listing_id}"
        )

    for listing_id in removed:
        listing = old[listing_id]
        events.append(
            f"⚠️ LISTING NO LONGER IN TOP {LIMIT}\n"
            f"Last seen: {fmt_listing(listing)}\n"
            f"Listing ID: {listing_id}\n"
            f"May have sold, been withdrawn, or moved outside the monitored results."
        )

    for listing_id in changed:
        before = old[listing_id]
        after = current[listing_id]

        if after["price"] < before["price"]:
            label = "💰 PRICE DROP"
        else:
            label = "📈 PRICE INCREASE"

        events.append(
            f"{label}\n"
            f"Old: {fmt_listing(before)}\n"
            f"New: {fmt_listing(after)}\n"
            f"Listing ID: {listing_id}"
        )

    old_low = min(
        (x["price"] for x in old.values()),
        default=None
    )
    new_low = min(
        (x["price"] for x in current.values()),
        default=None
    )

    if new_low is not None and old_low is not None and new_low < old_low:
        events.insert(
            0,
            f"🔥 NEW LOWEST PRICE: {new_low:,} Robux "
            f"(previous {old_low:,} Robux)"
        )

    if events:
        all_messages.append(
            f"**{name}**\n{link}\n\n" + "\n\n".join(events)
        )

    new_state["items"][asset_id] = {
        "listings": current
    }

    print(
        f"{name}: {len(current)} listings; "
        f"{len(added)} new; {len(removed)} no longer visible; "
        f"{len(changed)} price changes"
    )

    time.sleep(2)

# Send alerts before saving state.
# If Discord fails, the workflow fails and the old state is retained.
for message in all_messages:
    for part in chunks(message):
        send_discord(part)

# Save the state only after all API checks and notifications succeed.
STATE_FILE.write_text(
    json.dumps(new_state, indent=2),
    encoding="utf-8"
)

if initialized:
    send_discord(
        "✅ **Roblox Price Monitor initialized**\n"
        + "\n".join(initialized)
        + "\nNew listing and price alerts will start on the next check."
    )

print("Monitoring completed successfully.")
