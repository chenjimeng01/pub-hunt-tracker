#!/usr/bin/env python3
"""Build data/history.json: when each listing first appeared, how its price moved,
when it was last opened directly, and when it left the tracker.

Source: every committed version of index.html (git history) plus the working copy.
A listing is identified by its source link; if a card swaps to another link but keeps
its heading and area in the same refresh, it is treated as the same listing.

Idempotent and incremental: results are merged into the existing data/history.json,
so a shallow clone (cloud sessions fetch ~50 commits) never loses older history.
A hand-written "note" on a listing survives re-runs.

    python3 scripts/build_history.py     # run after editing index.html, before committing
"""
import html, json, re, subprocess
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGE = ROOT / "index.html"
OUT = ROOT / "data" / "history.json"

CARD_RE = re.compile(r'<article class="card"([^>]*)>(.*?)</article>', re.S)
# A check made by opening the listing page itself, not by a search-engine sighting.
DIRECT_RE = re.compile(r"^✓ (Listing verified|Re-verified live|Direct )")


def text(fragment):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment))).strip()


def first(pattern, body):
    m = re.search(pattern, body, re.S)
    return m.group(1) if m else ""


def price_value(headline):
    """'£2.475m' -> 2475000, '£84,000' -> 84000, 'POA' -> None."""
    m = re.search(r"£\s*([\d,]+(?:\.\d+)?)\s*(m|k)?\b", headline, re.I)
    if not m:
        return None
    n = float(m.group(1).replace(",", ""))
    n *= {"m": 1_000_000, "k": 1_000}.get((m.group(2) or "").lower(), 1)
    return int(round(n))


def cards(page):
    """{source_url: card} for one version of index.html."""
    out = {}
    for attrs, body in CARD_RE.findall(page):
        url = html.unescape(first(r'class="src-link"[^>]*href="([^"]+)"', body)
                            or first(r'href="([^"]+)"[^>]*class="src-link"', body)).strip()
        if not url:
            continue
        price_html = first(r'<div class="price">(.*?)</div>', body)
        headline = text(price_html.split("<span")[0])
        out[url] = {
            "title": text(first(r"<h3>(.*?)</h3>", body)),
            "area": first(r'data-area="([^"]*)"', attrs),
            "status": first(r'data-status="([^"]*)"', attrs),
            "price": headline,
            "value": price_value(headline),
            "direct": bool(DIRECT_RE.match(text(first(r'<span class="v-ok">(.*?)</span>', body)))),
        }
    return out


def git(*args):
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True, check=True).stdout


def snapshots():
    """[(iso_date, cards)] oldest first: each commit of index.html, then the working copy."""
    snaps = []
    for line in git("log", "--reverse", "--format=%H %ad", "--date=short", "--", "index.html").splitlines():
        sha, day = line.split()
        snaps.append((day, cards(git("show", f"{sha}:index.html"))))
    current = cards(PAGE.read_text(encoding="utf-8"))
    if not snaps or set(current) != set(snaps[-1][1]) or any(
            current[u]["price"] != snaps[-1][1][u]["price"] for u in current):
        snaps.append((max(date.today().isoformat(), snaps[-1][0] if snaps else ""), current))
    return snaps


def same_place(a, b):
    key = lambda c: (re.sub(r"[^a-z0-9]", "", c["title"].lower()), c["area"])
    return key(a) == key(b)


def replay(snaps):
    """Walk the snapshots and build one record per listing."""
    recs, prev = {}, {}
    for day, now in snaps:
        gone = [u for u in prev if u not in now]
        for url, card in now.items():
            rec = recs.get(url)
            if rec is None:
                # Same heading + area re-appearing under a new link = the same listing.
                old = next((u for u in gone if same_place(prev[u], card)), None)
                if old:
                    gone.remove(old)
                    rec = recs.pop(old)
                    rec["aliases"] = sorted(set(rec["aliases"] + [old]))
                else:
                    rec = {"first_seen": day, "prices": [], "aliases": [], "last_direct": None}
                recs[url] = rec
            rec.update(title=card["title"], area=card["area"], status=card["status"],
                       last_seen=day, removed=None)
            if card["direct"]:
                rec["last_direct"] = day
            if not rec["prices"] or rec["prices"][-1]["price"] != card["price"]:
                rec["prices"].append({"date": day, "price": card["price"], "value": card["value"]})
        for url in gone:
            if recs[url]["removed"] is None:
                recs[url]["removed"] = day
        prev = now
    return recs


def merge(old, new, since):
    """Fold freshly replayed records into the stored ones (older history wins on dates)."""
    alias = {a: u for u, r in new.items() for a in r["aliases"]}
    out = dict(new)
    for url, o in old.items():
        target = url if url in out else alias.get(url)
        if target is None:
            out[url] = o          # left the tracker before the commits we can see
            continue
        n = out[target]
        n["first_seen"] = min(n["first_seen"], o["first_seen"])
        n["last_direct"] = max(filter(None, [n["last_direct"], o.get("last_direct")]), default=None)
        n["aliases"] = sorted(set(n["aliases"]) | set(o.get("aliases", [])) | ({url} - {target}))
        # Stored points only for the period before the commits we can see; the replay covers the rest.
        points = [p for p in o.get("prices", []) if p["date"] < since] + n["prices"]
        n["prices"] = [p for i, p in enumerate(points) if i == 0 or p["price"] != points[i - 1]["price"]]
        if o.get("note"):
            n["note"] = o["note"]
    return out


def main():
    snaps = snapshots()
    stored = json.loads(OUT.read_text(encoding="utf-8"))["listings"] if OUT.exists() else {}
    listings = merge(stored, replay(snaps), snaps[0][0])
    doc = {
        "schema": 1,
        "generated": max(date.today().isoformat(), snaps[-1][0]),   # a refresh that changed nothing is still today's refresh
        "note": "Built by scripts/build_history.py from the git history of index.html. "
                "Dates are when the tracker first/last showed a listing, not when the agent listed it.",
        "listings": dict(sorted(listings.items(), key=lambda kv: (kv[1]["first_seen"], kv[0]))),
    }
    OUT.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    live = sum(1 for r in listings.values() if not r["removed"])
    print(f"history: {len(snaps)} versions read, {live} live listings, "
          f"{len(listings) - live} that have left -> {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
