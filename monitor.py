import json
import os
import time
import urllib.parse
import urllib.request
import urllib.error
from pathlib import Path

WEBHOOK = os.environ["DISCORD_WEBHOOK_URL"]
STATE_FILE = Path("state.json")
LIMIT = 100

ITEMS = {
    "14475035016": "Winter Essentials",
    "14847637885": "Spooky Pumpkin Head",
}


def api_get(url):
    headers = {
        "User-Agent": "RobloxLimitedMonitor/2.0",
        "Accept": "application/json",
    }

    for attempt in range(4):
        request = urllib.request.Request(url, headers=headers)

        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.loads(response.read().decode("utf-8"))

        except urllib.error.HTTPError as error:
            if error.code == 429 or error.code >= 500:
                if attempt < 3:
                    retry_after = error.headers.get("Retry-After")
                    delay = float(retry_after) if retry_after else 5 * (attempt + 1)
                    time.sleep(min(delay, 60))
                    continue

            detail = error.read().decode("utf-8", errors="replace")[:500]
            raise RuntimeError(
                f"Roblox API HTTP {error.code}: {detail}"
            ) from error

        except (urllib.error.URLError, TimeoutError) as error:
            if attempt < 3:
                time.sleep(5 * (attempt + 1))
                continue
            raise RuntimeError(f"Roblox API connection failed: {error}") from error

    raise RuntimeError("Roblox API request failed after retries")


def get_listings(asset_id):
    params = urllib.parse.urlencode({"limit": LIMIT})
    url = (
        f"https://economy.roblox.com/v1/assets/"
        f"{asset_id}/resellers?{params}"
    )

    result = api_get(url)

    if not isinstance(result, dict) or not isinstance(result.get("data"), list):
        raise RuntimeError(
            f"Unexpected Roblox API response for asset {asset_id}"
        )

    listings = {}

    for item in result["data"]:
        listing_id = item.get("userAssetId")
        price = item.get("price")

        if listing_id is None or price is None:
            raise RuntimeError(
                f"Listing data is incomplete for asset {asset_id}"
            )

        seller = item.get("seller") or {}

        listings[str(listing_id)] = {
            "price": int(price),
            "seller_id": seller.get("id"),
            "seller_name": seller.get("name") or "Unknown",
            "serial": item.get("serialNumber"),
        }

    # Urutkan data yang diterima dari harga termurah.
    return dict(
        sorted(
            listings.items(),
            key=lambda entry: (entry[1]["price"], entry[0])
        )
    )


def send_discord(message):
    body = json.dumps({"content": message}).encode("utf-8")

    request = urllib.request.Request(
        WEBHOOK,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        response.read()


def load_state():
    if not STATE_FILE.exists():
        return {"version": 1, "assets": {}}, True

    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {"version": 1, "assets": {}}, True

    if data.get("version") != 1 or not isinstance(data.get("assets"), dict):
        # Format lama: buat baseline baru, bukan membandingkan data yang salah.
        return {"version": 1, "assets": {}}, True

    return data, False


def seller_text(listing):
    name = listing.get("seller_name") or "Unknown"
    seller_id = listing.get("seller_id")

    if seller_id:
        return f"{name} (ID: {seller_id})"

    return name


def split_messages(lines, max_length=1800):
    messages = []
    current = ""

    for line in lines:
        if len(current) + len(line) + 1 > max_length:
            if current:
                messages.append(current)
            current = line
        else:
            current = f"{current}\n{line}" if current else line

    if current:
        messages.append(current)

    return messages


def main():
    state, is_first_run = load_state()
    old_assets = state["assets"]

    new_assets = {}
    notifications = []
    baseline_lines = []

    # Ambil data kedua item dahulu. Jika salah satu gagal,
    # jangan kirim notifikasi dan jangan simpan state setengah jadi.
    for asset_id, name in ITEMS.items():
        print(f"Checking {name} ({asset_id})...")

        listings = get_listings(asset_id)
        new_assets[asset_id] = listings

        prices = [item["price"] for item in listings.values()]
        lowest = min(prices) if prices else None

        previous = old_assets.get(asset_id)

        if is_first_run or not isinstance(previous, dict):
            baseline_lines.append(
                f"• **{name}:** {len(listings)} listing terpantau; "
                f"harga terendah: "
                f"{f'{lowest:,} Robux' if lowest is not None else 'tidak tersedia'}"
            )
            print(f"Baseline: {len(listings)} listings, lowest={lowest}")
            continue

        old_listings = previous.get("listings", {})
        old_lowest = previous.get("lowest")

        current_ids = set(listings)
        previous_ids = set(old_listings)

        # Listing baru yang masuk dalam 100 data yang dipantau.
        for listing_id in sorted(current_ids - previous_ids):
            listing = listings[listing_id]
            notifications.append(
                f"🆕 **LISTING BARU — {name}**\n"
                f"Harga: **{listing['price']:,} Robux**\n"
                f"Penjual: {seller_text(listing)}\n"
                f"ID listing: `{listing_id}`\n"
                f"https://www.roblox.com/catalog/{asset_id}"
            )

        # Listing yang sama, tetapi harganya berubah.
        for listing_id in sorted(current_ids & previous_ids):
            current = listings[listing_id]
            old = old_listings[listing_id]

            old_price = int(old["price"])
            new_price = current["price"]

            if old_price != new_price:
                if new_price < old_price:
                    label = "📉 HARGA TURUN"
                else:
                    label = "📈 HARGA NAIK"

                notifications.append(
                    f"{label} — **{name}**\n"
                    f"{old_price:,} → **{new_price:,} Robux**\n"
                    f"Penjual: {seller_text(current)}\n"
                    f"ID listing: `{listing_id}`\n"
                    f"https://www.roblox.com/catalog/{asset_id}"
                )

        # Listing yang tidak lagi muncul dalam data 100 terpantau.
        for listing_id in sorted(previous_ids - current_ids):
            old = old_listings[listing_id]
            notifications.append(
                f"⚠️ **LISTING KELUAR DARI 100 TERPANTAU — {name}**\n"
                f"Harga terakhir: {int(old['price']):,} Robux\n"
                f"Penjual: {seller_text(old)}\n"
                f"ID listing: `{listing_id}`\n"
                f"Catatan: ini bukan bukti listing terjual; "
                f"listing bisa dihapus atau turun dari 100 teratas.\n"
                f"https://www.roblox.com/catalog/{asset_id}"
            )

        # Harga terendah baru.
        if lowest is not None and old_lowest is not None:
            old_lowest = int(old_lowest)

            if lowest < old_lowest:
                notifications.append(
                    f"🏆 **HARGA TERENDAH BARU — {name}**\n"
                    f"Sebelumnya: {old_lowest:,} Robux\n"
                    f"Sekarang: **{lowest:,} Robux**\n"
                    f"https://www.roblox.com/catalog/{asset_id}"
                )

        print(
            f"{name}: {len(listings)} listings, "
            f"lowest={lowest}, "
            f"new={len(current_ids - previous_ids)}, "
            f"removed={len(previous_ids - current_ids)}"
        )

    # Kirim notifikasi setelah data kedua item berhasil diambil.
    if is_first_run:
        send_discord(
            "✅ **Roblox Price Monitor aktif!**\n"
            "Baseline awal berhasil dibuat.\n"
            + "\n".join(baseline_lines)
            + "\nPemeriksaan berikutnya berjalan setiap 5 menit."
        )
    elif notifications:
        for message in split_messages(notifications):
            send_discord(message)

    # Simpan state setelah pengiriman Discord berhasil.
    saved_assets = {}

    for asset_id, listings in new_assets.items():
        prices = [item["price"] for item in listings.values()]

        saved_assets[asset_id] = {
            "lowest": min(prices) if prices else None,
            "listings": listings,
        }

    new_state = {
        "version": 1,
        "assets": saved_assets,
    }

    temporary_file = STATE_FILE.with_suffix(".tmp")
    temporary_file.write_text(
        json.dumps(new_state, indent=2),
        encoding="utf-8",
    )
    temporary_file.replace(STATE_FILE)

    print("Monitoring completed successfully.")


if __name__ == "__main__":
    main()