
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

    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            print(f"Discord response: HTTP {response.status}")
            print("Pesan berhasil dikirim ke Discord.")

    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")

        print(f"Discord HTTP error: {error.code}")
        print(f"Discord response body: {detail[:2000]}")

        raise

    except urllib.error.URLError as error:
        print(f"Discord connection error: {error.reason}")
        raise
