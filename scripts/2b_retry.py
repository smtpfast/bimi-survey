"""Stage 2b: retry every logo or certificate URL that failed in stage 2.

A 403, 406 or timeout on HEAD can be our request being refused, not a broken
file. This sends one GET (headers only, closed after the headers) with an
Accept header a mail client would send, a 20 second timeout, one request
every 2 seconds. The result goes into "l_retry" / "a_retry".

Usage: python3 scripts/2b_retry.py data/http.jsonl
"""

import json
import sys
import time

import requests

UA = "bimi-survey/1.0 (+https://github.com/smtpfast/bimi-survey)"
ACCEPT = {"l": "image/svg+xml,*/*;q=0.8", "a": "application/x-pem-file,application/pem-certificate-chain,*/*;q=0.8"}


def ok(h, kind):
    if not h or h.get("error") or h.get("status") != 200:
        return False
    return kind == "a" or "svg" in h.get("content_type", "").lower()


def get(url, kind):
    out = {"url": url, "method": "GET"}
    try:
        r = requests.get(url, allow_redirects=True, timeout=20, stream=True,
                         headers={"User-Agent": UA, "Accept": ACCEPT[kind]})
        r.close()
        out.update({"status": r.status_code, "final_url": r.url,
                    "content_type": r.headers.get("Content-Type", "")})
    except requests.RequestException as e:
        out["error"] = type(e).__name__
    return out


def main(path):
    rows = [json.loads(line) for line in open(path)]
    for row in rows:
        for kind in ("l", "a"):
            h = row.get(kind)
            if h and not ok(h, kind) and h.get("error") != "not_https":
                row[kind + "_retry"] = get(h["url"], kind)
                print(row["domain"], kind, h.get("status") or h.get("error"), "->",
                      row[kind + "_retry"].get("status") or row[kind + "_retry"].get("error"), flush=True)
                time.sleep(2)
    with open(path, "w") as f:
        for row in rows:
            f.write(json.dumps(row) + "\n")


if __name__ == "__main__":
    main(sys.argv[1])
