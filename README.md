# bimi-survey

How many of the top 1,000 domains publish BIMI, have a mark certificate, sit at DMARC enforcement, and serve a logo that loads? DNS lookups plus one HEAD request per logo and certificate URL (and one GET retry for URLs that failed).

```bash
pip install -r requirements.txt
curl -o data/tranco-JZYLY-top1000.csv https://tranco-list.eu/download/JZYLY/1000
python3 scripts/1_dns.py data/tranco-JZYLY-top1000.csv data/dns.jsonl
python3 scripts/2_http.py data/dns.jsonl data/http.jsonl
python3 scripts/2b_retry.py data/http.jsonl
python3 scripts/3_summarize.py data/dns.jsonl data/http.jsonl data/summary
```

## Result (2 December 2026)

| Check | All 1,000 domains | 645 domains that send mail |
| - | - | - |
| Publish a DMARC record | 733 | 603 |
| DMARC at `p=quarantine` or `p=reject` | 618 | 502 |
| DMARC that meets the BIMI rules | 577 | 466 |
| Publish a BIMI record at `default._bimi` | 165 | 164 |
| BIMI record with a logo URL | 162 | 161 |
| ...with a certificate URL (`a=`) | 120 | 119 |
| ...self-asserted | 42 | 42 |
| ...declination record | 3 | 3 |
| Logo, certificate and DMARC all pass | 114 | 113 |
| Self-asserted logo and DMARC pass | 34 | 34 |

All counters are in [`data/summary.json`](data/summary.json).

## What each script does

1. `1_dns.py` looks up, for each domain: TXT at `default._bimi.<domain>`, TXT at `_dmarc.<domain>`, the SPF record at the apex, and MX. It uses 1.1.1.1 and 8.8.8.8, 4 workers and at most 8 queries a second in total.
2. `2_http.py` sends a HEAD request to every `l=` (logo) and `a=` (certificate) URL, one request a second. If a server refuses HEAD (405 or 501), it sends one GET and closes it after the headers. It does not download or parse the files.
3. `2b_retry.py` retries every URL that failed in stage 2 with one GET (headers only, 20 second timeout), one request every 2 seconds, because a 403, 406 or timeout on HEAD can be our request being refused rather than a broken file.
4. `3_summarize.py` writes aggregate counts only, to `data/summary.json` and `data/summary.md`.

## Rules the summary uses

- **DMARC at enforcement for BIMI**: `p=quarantine` or `p=reject`, `pct` absent or `100`, and no `sp=none`. These are the conditions in the BIMI draft (draft-brand-indicators-for-message-identification-15, section 7.1) and in Google's "Set up BIMI" page. `t=y` (RFC 9989 test mode) is counted separately because the draft does not mention it.
- **Logo loads**: the `l=` URL is HTTPS and answers 200 with an SVG content type to our request.
- **Certificate URL loads**: the `a=` URL answers 200.
- **Declined**: a record with both `l=` and `a=` empty, which the draft defines as a refusal to take part in BIMI.
- **Sends mail**: the apex SPF record authorises at least one sender (`include:`, `ip4:`, `a`, `mx`, `redirect=` and so on), not only `-all`.

## Limits

- The list is [Tranco](https://tranco-list.eu/) list `JZYLY` (created 2026-12-01, top 1,000 pay-level domains). Many of these domains are CDNs and APIs that never send mail; the "sends mail" column helps with that.
- Only the `default` selector is checked. A brand can publish BIMI under another selector and pick it with a `BIMI-Selector` header.
- A 200 to our request does not prove that a mailbox provider can fetch the file, and a 403 does not prove it cannot.
- The scripts do not tell a VMC from a CMC (that needs the certificate itself) and do not validate the SVG against SVG Tiny PS.
- Only aggregate counts are published. The per-domain output stays local (`data/dns.jsonl` and `data/http.jsonl` are in `.gitignore`); run the scripts to rebuild it.

## License

MIT
