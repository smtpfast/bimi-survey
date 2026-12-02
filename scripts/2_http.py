"""Stage 2: HEAD each BIMI logo (l=) and certificate (a=) URL found in stage 1.

One request per second, sequential. Only headers are read; when a server
refuses HEAD (405 or 501), one GET is sent and closed after the headers.

Usage: python3 scripts/2_http.py data/dns.jsonl data/http.jsonl
"""

import json
import sys
import time

import requests

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from bimi import parse_bimi  # noqa: E402

UA = "bimi-survey/1.0 (+https://github.com/smtpfast/bimi-survey)"
DELAY = 1.0


def head(url):
    out = {"url": url}
    try:
        r = requests.head(url, allow_redirects=True, timeout=10, headers={"User-Agent": UA})
        out["method"] = "HEAD"
        if r.status_code in (405, 501):
            r = requests.get(url, allow_redirects=True, timeout=10, stream=True,
                             headers={"User-Agent": UA})
            r.close()
            out["method"] = "GET"
        out.update({
            "status": r.status_code,
            "final_url": r.url,
            "content_type": r.headers.get("Content-Type", ""),
            "content_length": r.headers.get("Content-Length"),
        })
    except requests.RequestException as e:
        out["error"] = type(e).__name__
    return out


def main(src, dst):
    rows = [json.loads(line) for line in open(src)]
    with open(dst, "w") as out:
        for row in rows:
            rec = parse_bimi(row["bimi"]["answers"])
            if not rec:
                continue
            result = {"domain": row["domain"]}
            for key in ("l", "a"):
                url = rec.get(key) or ""
                if url:
                    result[key] = head(url) if url.lower().startswith("https://") else {"url": url, "error": "not_https"}
                    time.sleep(DELAY)
            if len(result) > 1:
                out.write(json.dumps(result) + "\n")
                out.flush()
                print(row["domain"], flush=True)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
