"""Shared parsing for BIMI and DMARC TXT records."""


def tags(record):
    out = {}
    for part in record.split(";"):
        if "=" in part:
            k, v = part.split("=", 1)
            out[k.strip().lower()] = v.strip()
    return out


def parse_bimi(answers):
    """Return the tags of the first v=BIMI1 record, or None.

    Also sets "_count" to the number of v=BIMI1 records (more than one is an error).
    """
    recs = [a for a in answers if a.strip().lower().replace(" ", "").startswith("v=bimi1")]
    if not recs:
        return None
    t = tags(recs[0])
    t["_count"] = len(recs)
    return t


def parse_dmarc(answers):
    recs = [a for a in answers if a.strip().lower().replace(" ", "").startswith("v=dmarc1")]
    if len(recs) != 1:
        return None if not recs else {"_multiple": True}
    t = tags(recs[0])
    return {k: v.lower() for k, v in t.items()}


def dmarc_enforced_for_bimi(d):
    """A conservative DMARC check for BIMI: p=quarantine or reject, pct=100 (or absent)
    and no sp=none. The pct rule is Google's ("Set up BIMI": pct must be 100); the BIMI
    draft (-15, section 7.1) asks for pct=100 only with p=quarantine. The sp=none rule
    is from the draft."""
    if not d or d.get("_multiple"):
        return False
    if d.get("p") not in ("quarantine", "reject"):
        return False
    if d.get("pct", "100") != "100":
        return False
    if d.get("sp") == "none":
        return False
    return True
