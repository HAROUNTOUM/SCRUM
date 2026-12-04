#!/usr/bin/env python3
"""Reader client: reads card UIDs line by line from stdin and posts them to the server.

Works with a simulated reader (type a UID) or a real USB RFID reader that behaves like a
keyboard (it "types" the UID followed by Enter). Standard library only.

    READER_TOKEN=... python scripts/reader_client.py --url http://127.0.0.1:8000
    echo S0001 | READER_TOKEN=... python scripts/reader_client.py --once

The token comes from the environment (not the command line) so it stays out of shell history.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request

TIMEOUT_SECONDS = 5


def send(url: str, token: str, uid: str) -> tuple[int, dict]:
    request = urllib.request.Request(
        f"{url.rstrip('/')}/api/scan/",
        data=json.dumps({"uid": uid}).encode(),
        headers={"Content-Type": "application/json", "X-Reader-Token": token},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as err:  # 4xx still carries a JSON body with the reason
        try:
            return err.code, json.load(err)
        except ValueError:
            return err.code, {"ok": False, "code": "http_error", "message": str(err)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", default=os.environ.get("READER_URL", "http://127.0.0.1:8000"))
    parser.add_argument("--once", action="store_true", help="Send the first line of stdin and exit.")
    args = parser.parse_args()

    token = os.environ.get("READER_TOKEN", "")
    if not token:
        print("READER_TOKEN is not set (copy it from Données > Lecteurs in the admin).", file=sys.stderr)
        return 2

    exit_code = 0
    for line in sys.stdin:
        uid = line.strip()
        if not uid:
            continue
        try:
            status, body = send(args.url, token, uid)
        except (urllib.error.URLError, OSError) as err:
            print(f"[network] {err}", file=sys.stderr)
            exit_code = 1
        else:
            print(f"{'OK ' if body.get('ok') else 'KO '} [{body.get('code')}] {body.get('message')} (HTTP {status})")
            exit_code = 0 if body.get("ok") else exit_code or 1
        if args.once:
            break
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
