"""Stage 3: turn the stage 1 and 2 output into aggregate counts.

Writes only aggregates (no per-domain rows): data/summary.json and data/summary.md.

Usage: python3 scripts/3_summarize.py data/dns.jsonl data/http.jsonl data/summary
"""

import json
import re
import sys
from collections import Counter

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from bimi import dmarc_enforced_for_bimi, parse_bimi, parse_dmarc  # noqa: E402

POSITIVE = re.compile(r"^\+?(include:|ip4:|ip6:|a$|a:|a/|mx$|mx:|mx/|exists:|ptr|all$)", re.I)


def sends_mail(row):
    """Heuristic: an apex SPF record with at least one passing mechanism or a redirect.

    This is not proof that the domain sends mail, and it misses domains that send
    only from subdomains or rely on DKIM alone.
    """
    for record in row["apex_txt"]["answers"]:
        for term in record.split()[1:]:
            if term.lower().startswith("redirect=") or POSITIVE.match(term):
                return True
    return False


def ok_url(h, kind):
    if not h or h.get("error") or h.get("status") != 200:
        return False
    ct = h.get("content_type", "").lower()
    if kind == "l":
        return "svg" in ct
    return True


def summarize(rows, http, subset_name):
    c = Counter()
    c["domains"] = len(rows)
    for row in rows:
        if row["bimi"]["status"] in ("timeout", "servfail"):
            c["bimi_lookup_failed"] += 1
        d = parse_dmarc(row["dmarc"]["answers"])
        if d:
            c["dmarc_record"] += 1
            if d.get("_multiple"):
                c["dmarc_multiple_records"] += 1
            else:
                c[f"dmarc_p_{d.get('p', 'missing')}"] += 1
        enforced = dmarc_enforced_for_bimi(d)
        if enforced:
            c["dmarc_enforced_for_bimi"] += 1
            if d.get("t") == "y":
                c["dmarc_enforced_but_t_y"] += 1  # RFC 9989 test mode; the BIMI draft is silent
        elif d and d.get("p") in ("quarantine", "reject"):
            c["dmarc_enforcing_but_not_for_bimi"] += 1  # pct<100 or sp=none

        b = parse_bimi(row["bimi"]["answers"])
        if not b:
            continue
        c["bimi_record"] += 1
        l, a = b.get("l", ""), b.get("a", "")
        if b["_count"] > 1:
            # the draft (section 7.2) stops BIMI processing when more than one record remains
            c["bimi_multiple_records"] += 1
        if not l and not a:
            c["bimi_declined"] += 1
            if "lps" in b:  # local-part selectors can still point some senders at other records
                c["bimi_declined_with_lps"] += 1
            continue
        if l:
            c["bimi_with_logo"] += 1
        h = dict(http.get(row["domain"], {}))
        for kind in ("l", "a"):  # a URL that loaded on the stage 2b retry counts as loading
            retry = h.get(kind + "_retry")
            if retry and ok_url(retry, kind):
                h[kind] = retry
                c[f"{kind}_ok_only_on_retry"] += 1
        logo_ok = ok_url(h.get("l"), "l")
        if not l:
            c["bimi_cert_without_logo"] += 1
        elif not l.lower().startswith("https://"):
            c["logo_not_https"] += 1
        else:
            lh = h.get("l", {})
            if lh.get("error"):
                c["logo_fetch_error"] += 1
            elif lh.get("status") != 200:
                c["logo_non_200"] += 1
            elif not logo_ok:
                c["logo_200_wrong_type"] += 1
            else:
                c["logo_ok"] += 1
        if a:
            c["bimi_with_cert"] += 1
            if ok_url(h.get("a"), "a"):
                c["cert_url_ok"] += 1
        else:
            c["bimi_self_asserted"] += 1
        if not enforced:
            c["bimi_logo_but_dmarc_not_enforced"] += 1
        if enforced and logo_ok and b["_count"] == 1:
            if a and ok_url(h.get("a"), "a"):
                c["ready_with_cert"] += 1
            elif not a:
                c["ready_self_asserted"] += 1
    return {"subset": subset_name, **dict(sorted(c.items()))}


def main(dns_path, http_path, out_prefix):
    rows = [json.loads(line) for line in open(dns_path)]
    http = {}
    for line in open(http_path):
        r = json.loads(line)
        http[r["domain"]] = r
    senders = [r for r in rows if sends_mail(r)]
    result = {
        "list": "Tranco JZYLY (2026-12-01), top 1,000",
        "checked_between": [min(r["checked_at"] for r in rows), max(r["checked_at"] for r in rows)],
        "all": summarize(rows, http, "all"),
        "senders": summarize(senders, http, "SPF authorises a sender"),
    }
    with open(out_prefix + ".json", "w") as f:
        json.dump(result, f, indent=2)
    keys = sorted(set(result["all"]) | set(result["senders"]) - {"subset"})
    lines = [f"# BIMI survey: {result['list']}", "",
             f"Checked {result['checked_between'][0]} to {result['checked_between'][1]}.", "",
             "| Metric | All domains | Domains whose SPF authorises a sender |", "| - | - | - |"]
    for k in keys:
        if k == "subset":
            continue
        lines.append(f"| {k} | {result['all'].get(k, 0)} | {result['senders'].get(k, 0)} |")
    with open(out_prefix + ".md", "w") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3])
