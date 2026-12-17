
import json
import os
import urllib.request
import urllib.error
from datetime import datetime
from zoneinfo import ZoneInfo

# ==========================================
# KONFIGURASI
# ==========================================

WEBHOOK = os.environ["DISCORD_WEBHOOK_URL"]

ITEMS = {
    "14475035016": "Winter Essentials",
    "14847637885": "Spooky Pumpkin Head",
}

JAKARTA = ZoneInfo("Asia/Jakarta")


# ==========================================
# AMBIL HARGA ROBLOX
# ==========================================

def get_item_price(asset_id):
    url = (
        f"https://catalog.roblox.com/v1/catalog/items/"
        f"{asset_id}/details?itemType=asset"
    )

    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0",
            "Accept": "application/json",
        },
    )

    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            data = json.loads(response.read().decode("utf-8"))

        # Prioritaskan harga resale jika tersedia.
        if data.get("lowestResalePrice") is not None:
            price = data["lowestResalePrice"]
            price_type = "Resale terendah"

        elif data.get("lowestPrice") is not None:
            price = data["lowestPrice"]
            price_type = "Harga terendah"

        elif data.get("price") is not None:
            price = data["price"]
            price_type = "Harga katalog"

        else:
            raise ValueError(
                f"Tidak menemukan informasi harga untuk item {asset_id}"
            )

        return price, price_type

    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        print(f"Roblox API error {error.code}: {detail[:1000]}")
        raise


# ==========================================
# KIRIM LAPORAN KE DISCORD
# ==========================================


def send_discord(message):
    payload = json.dumps({
        "content": message,
        "allowed_mentions": {"parse": []},
    }).encode("utf-8")

    request = urllib.request.Request(
        WEBHOOK,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            print(f"Discord response: HTTP {response.status}")

            if response.status not in (200, 204):
                raise RuntimeError(
                    f"Discord mengembalikan status {response.status}"
                )

            print("Pesan berhasil dikirim ke Discord.")

    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        print(f"Discord HTTP error: {error.code}")
        print(f"Discord response body: {detail[:2000]}")
        raise

    except urllib.error.URLError as error:
        print(f"Discord connection error: {error.reason}")
        raise


# ==========================================
# PROGRAM UTAMA
# ==========================================

def main():
    print("================================")
    print("ROBLOX HOURLY PRICE MONITOR")
    print("================================")

    now = datetime.now(JAKARTA)

    results = []

    for asset_id, item_name in ITEMS.items():
        print(f"\nChecking {item_name} ({asset_id})...")

        price, price_type = get_item_price(asset_id)

        formatted_price = f"{price:,} Robux"

        print(f"{item_name}: {formatted_price}")
        print(f"Jenis harga: {price_type}")

        results.append(
            f"**{item_name}**\n"
            f"Harga: **{formatted_price}**\n"
            f"Sumber harga: {price_type}\n"
            f"<https://www.roblox.com/catalog/{asset_id}>"
        )


    message = (
        "📊 **ROBLOX PRICE REPORT**\n"
        f"🕒 {now.strftime('%d-%m-%Y %H:%M:%S')} WIB\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        + "\n\n".join(results)
        + "\n\n━━━━━━━━━━━━━━━━━━\n"
        "🤖 Automated hourly price monitor"
    )

    print("\nMengirim laporan ke Discord...")

    send_discord(message)

    print("\n================================")
    print("MONITOR SELESAI")
    print("================================")


if __name__ == "__main__":
    main()
