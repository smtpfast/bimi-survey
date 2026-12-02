"""Stage 1: DNS lookups for each domain in a Tranco list.

For each domain: TXT at default._bimi.<domain>, TXT at _dmarc.<domain>,
TXT at the apex (for SPF) and MX. Writes one JSON object per line.

Usage: python3 scripts/1_dns.py data/tranco-JZYLY-top1000.csv data/dns.jsonl
"""

import csv
import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import dns.exception
import dns.resolver

RESOLVERS = ["1.1.1.1", "8.8.8.8"]
WORKERS = 4
MAX_QPS = 8  # all workers together

_lock = threading.Lock()
_last = [0.0]


def throttle():
    with _lock:
        wait = _last[0] + 1.0 / MAX_QPS - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.monotonic()


def make_resolver():
    r = dns.resolver.Resolver(configure=False)
    r.nameservers = RESOLVERS
    r.timeout = 4
    r.lifetime = 10
    return r


def query(resolver, name, rtype):
    """Return {"status": ..., "answers": [...]}. Retries once on timeout."""
    for attempt in range(2):
        throttle()
        try:
            ans = resolver.resolve(name, rtype)
            if rtype == "TXT":
                values = [b"".join(r.strings).decode("utf-8", "replace") for r in ans]
            else:
                values = [r.to_text() for r in ans]
            return {"status": "ok", "answers": values}
        except dns.resolver.NXDOMAIN:
            return {"status": "nxdomain", "answers": []}
        except dns.resolver.NoAnswer:
            return {"status": "noanswer", "answers": []}
        except dns.resolver.NoNameservers:
            return {"status": "servfail", "answers": []}
        except dns.exception.Timeout:
            if attempt == 1:
                return {"status": "timeout", "answers": []}
            time.sleep(2)


def survey(row):
    rank, domain = row
    r = make_resolver()
    return {
        "rank": int(rank),
        "domain": domain,
        "bimi": query(r, f"default._bimi.{domain}", "TXT"),
        "dmarc": query(r, f"_dmarc.{domain}", "TXT"),
        "apex_txt": query(r, domain, "TXT"),
        "mx": query(r, domain, "MX"),
        "checked_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


def main(src, dst):
    with open(src, newline="") as f:
        rows = [(r[0], r[1].strip().lower()) for r in csv.reader(f) if len(r) >= 2]
    done = 0
    with open(dst, "w") as out, ThreadPoolExecutor(WORKERS) as pool:
        for result in pool.map(survey, rows):
            # keep only SPF from the apex TXT set; other TXT values are not needed
            result["apex_txt"]["answers"] = [
                a for a in result["apex_txt"]["answers"] if a.lower().startswith("v=spf1")
            ]
            out.write(json.dumps(result) + "\n")
            done += 1
            if done % 100 == 0:
                print(f"{done}/{len(rows)}", flush=True)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
