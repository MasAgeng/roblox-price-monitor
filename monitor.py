
import json
import os
import urllib.request
import urllib.error
from datetime import datetime
from zoneinfo import ZoneInfo
from urllib.parse import urlencode

WEBHOOK = os.environ["DISCORD_WEBHOOK_URL"]

ITEMS = {
    "14475035016": "Winter Essentials",
    "14847637885": "Spooky Pumpkin Head",
}


def get_item_details(asset_id):
    params = urlencode({"itemType": "asset"})
    url = (
        f"https://catalog.roblox.com/v1/catalog/items/"
        f"{asset_id}/details?{params}"
    )

    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "RobloxHourlyPriceReport/1.0",
            "Accept": "application/json",
        },
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        data = json.loads(response.read().decode("utf-8"))

    return data


def get_price(data):
    # Harga resale terendah, jika tersedia.
    resale_price = data.get("lowestResalePrice")
    if resale_price is not None:
        return int(resale_price), "Harga resale terendah"

    lowest_price = data.get("lowestPrice")
    if lowest_price is not None:
        return int(lowest_price), "Harga terendah"

    # Fallback jika item tidak memiliki data reseller.
    regular_price = data.get("price")
    if regular_price is not None:
        return int(regular_price), "Harga katalog"

    return None, "Harga tidak tersedia"


def format_price(price):
    if price is None:
        return "Tidak tersedia"
    return f"{price:,} Robux"


def send_discord(message):
    payload = json.dumps({
        "content": message,
        "allowed_mentions": {"parse": []},
    }).encode("utf-8")

    request = urllib.request.Request(
        WEBHOOK,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        response.read()


def main():
    now = datetime.now(ZoneInfo("Asia/Jakarta"))
    lines = [
        "📊 **LAPORAN HARGA ROBLOX**",
        f"🕒 Pemeriksaan: {now.strftime('%d-%m-%Y %H:%M:%S')} WIB",
        "",
    ]

    for asset_id, name in ITEMS.items():
        print(f"Checking {name} ({asset_id})...")

        try:
            data = get_item_details(asset_id)
            price, label = get_price(data)

            lines.extend([
                f"**{name}**",
                f"• {label}: **{format_price(price)}**",
                f"• Link: https://www.roblox.com/catalog/{asset_id}",
                "",
            ])

            print(f"{name}: {format_price(price)}")

        except urllib.error.HTTPError as error:
            lines.extend([
                f"**{name}**",
                f"• Gagal mengambil harga (HTTP {error.code})",
                f"• Link: https://www.roblox.com/catalog/{asset_id}",
                "",
            ])
            print(f"{name}: HTTP {error.code}")

        except Exception as error:
            lines.extend([
                f"**{name}**",
                "• Gagal mengambil data harga.",
                "",
            ])
            print(f"{name}: {error}")

    lines.append("_Laporan otomatis setiap 1 jam._")

    send_discord("\n".join(lines))
    print("Discord report sent successfully.")


if __name__ == "__main__":
    main()
