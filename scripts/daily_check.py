#!/usr/bin/env python3
"""Daily citation check.

Published automatically: citation counts, and notices of correction or retraction.
Never published automatically: new papers. They wait in data/review_queue.json until
a person approves them, because a new study can change what a page should claim.

A failed lookup keeps the last good data and is reported instead of changing anything.
A reference's record changes only when something about it changed (citations_checked is
the date its count last changed); status.json carries the date of each run, which is the
daily heartbeat that keeps GitHub from pausing the schedule.
If too many lookups fail, the run exits non-zero so nothing is published, and
status.json never dates a reference as checked on a day its lookup failed.
"""
import argparse
import concurrent.futures
import datetime
import hashlib
import json
import os
import re
import sys
import threading
import time
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from resolve_dois import get_json, is_preprint  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
LOOKBACK_DAYS = 7
MAX_PER_QUERY = 20
PAUSE = 0.4  # between PubMed requests, which stay on one thread
# Crossref answers 429 past its rate limits, and it has two for anonymous clients (its
# x-rate-limit-limit header, measured 2026-12-20): 5 requests a second for a record
# (/works/DOI) and 1 a second for a filter query (/works?filter=...). Each kind goes through
# its own limiter, set under the limit so a runner that shares its address has room.
RECORD_RATE = 3.0  # record lookups a second, all threads together (4 still drew a few 429s)
NOTICE_RATE = 0.5  # filter queries a second
# Correction and retraction notices are found with one filter query for a whole batch of
# DOIs (updates:A,updates:B,... is an OR), so about 300 references need 8 queries, not 300.
NOTICE_BATCH = 40
NOTICE_ROWS = 1000  # Crossref's maximum; a batch with more notices than this is split
NOTICE_TRIES = 4  # a failed batch fails every DOI in it, so each batch gets more tries
# Record lookups run in this many threads so that slow replies overlap. The limiter, not
# the thread count, sets the rate: about 300 records take 100 s while Crossref answers
# within 2 s, and 4 minutes at 5 s a reply.
WORKERS = 6
# Fail the run (nothing is published) when more reference lookups fail than either limit.
MAX_FAILED_LOOKUPS = 5
MAX_FAILED_FRACTION = 0.20
# Daily lookups give up quickly, so an outage trips the failure limit, and the run reports
# it, long before the job's timeout (each failing lookup costs at most ~22 s).
DAILY_TRIES = 2
DAILY_TIMEOUT = 10
MAX_ANNOUNCED_TITLES = 5  # titles listed in a notification comment; the rest are counted

# GitHub rejects issue bodies over 65,536 characters. The review issue stays under a
# smaller budget, measured in bytes so it is safe however GitHub counts.
ISSUE_BODY_LIMIT = 65536
ISSUE_BODY_BUDGET = 60000
OVERFLOW_NOTE_BYTES = 200
QUEUE_EXPIRY_DAYS = 90
MAX_SHOWN_ERRORS = 30
MAX_SHOWN_ALERTS = 50
MAX_SHOWN_CHECKS = 50
MAX_SHOWN_PAPERS = 100
MAX_TITLE_CHARS = 300


def load(path, default):
    return json.loads(path.read_text(encoding="utf8")) if path.exists() else default


def save(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf8")


def fetch(url):
    return get_json(url, tries=DAILY_TRIES, timeout=DAILY_TIMEOUT)


class RateLimiter:
    """Lets calls through at most `rate` a second, counted across every thread.

    Each acquire() takes the next free slot and sleeps until it comes, so a burst from
    several threads is spread out evenly rather than refused."""

    def __init__(self, rate):
        self.interval = 1.0 / rate
        self.lock = threading.Lock()
        self.next_slot = 0.0

    def acquire(self):
        with self.lock:
            slot = max(time.monotonic(), self.next_slot)
            self.next_slot = slot + self.interval
        wait = slot - time.monotonic()
        if wait > 0:
            time.sleep(wait)


record_limiter = RateLimiter(RECORD_RATE)
notice_limiter = RateLimiter(NOTICE_RATE)


def crossref_record(doi):
    record_limiter.acquire()
    quoted = urllib.parse.quote(doi, safe="")
    return (fetch(f"https://api.crossref.org/works/{quoted}") or {}).get("message")


def notice_batch(dois):
    """Notices for one batch of DOIs, as {doi (lower case): [notice, ...]}, every DOI
    present. Raises when Crossref gives no usable reply. A batch with more notices than
    one page holds is split in two, so none is ever silently cut off."""
    notice_limiter.acquire()
    q = urllib.parse.urlencode({"filter": ",".join(f"updates:{d}" for d in dois),
                                "select": "DOI,update-to", "rows": NOTICE_ROWS})
    reply = get_json(f"https://api.crossref.org/works?{q}", tries=NOTICE_TRIES, timeout=3 * DAILY_TIMEOUT)
    message = reply.get("message") if isinstance(reply, dict) else None
    if not isinstance(message, dict) or not isinstance(message.get("items"), list):
        raise RuntimeError(f"Crossref gave no result for a batch of {len(dois)} DOIs")
    if message.get("total-results", 0) > len(message["items"]):
        if len(dois) == 1:
            raise RuntimeError(f"{dois[0]} has more than {NOTICE_ROWS} notices")
        half = len(dois) // 2
        return {**notice_batch(dois[:half]), **notice_batch(dois[half:])}
    found = {d.lower(): [] for d in dois}
    for item in message["items"]:
        for update in item.get("update-to", []):
            target = (update.get("DOI") or "").lower()
            if target in found:
                found[target].append({"type": update.get("type") or "update", "notice_doi": item.get("DOI")})
    return found


def notices_for(dois):
    """Notices for every DOI, a batch at a time. Returns ({doi: [notice, ...]}, errors,
    failed): a DOI whose batch failed is in `failed` and absent from the dict, so no
    reference is ever recorded as checked for notices when it was not."""
    found, errors, failed = {}, [], set()
    dois = [d for d in dois if d]
    for start in range(0, len(dois), NOTICE_BATCH):
        batch = dois[start:start + NOTICE_BATCH]
        try:
            found.update(notice_batch(batch))
        except Exception as err:
            errors.append(f"Notice check failed for {len(batch)} references "
                          f"({batch[0]} to {batch[-1]}): {err}")
            failed.update(batch)
    return found, errors, failed


def pubmed_summaries(pmids):
    """PubMed summaries by PMID. Raises when PubMed gives no usable reply (404, or no
    "result"), so an outage is never mistaken for "no retraction". A PMID PubMed skips or
    returns with an error is left out; callers treat it as not checked."""
    if not pmids:
        return {}
    q = urllib.parse.urlencode({"db": "pubmed", "retmode": "json", "id": ",".join(pmids)})
    reply = fetch(f"{EUTILS}/esummary.fcgi?{q}")
    result = reply.get("result") if isinstance(reply, dict) else None
    if not isinstance(result, dict) or not isinstance(result.get("uids"), list):
        raise RuntimeError(f"PubMed esummary gave no result for {len(pmids)} PMIDs")
    return {uid: result[uid] for uid in result["uids"]
            if isinstance(result.get(uid), dict) and "error" not in result[uid]}


def check_references(refs, today, workers=None):
    """Update refs in place. Returns (alerts, errors, failed), failed being the DOIs
    whose check did not complete (Crossref, or PubMed's retraction check).

    Three passes: PubMed's retraction flags in one request, Crossref notices in batches,
    then each reference's Crossref record from `workers` threads (default WORKERS). Record
    results are applied in reference order on this thread, so alerts, errors and the data
    written are the same whatever order the replies arrive in."""
    alerts, errors, failed = [], [], set()
    pmids = [r["pmid"] for r in refs if r.get("pmid")]
    try:
        summaries = pubmed_summaries(pmids)
    except Exception as err:  # keep checking Crossref if PubMed is down
        summaries = None
        errors.append(f"PubMed retraction check failed: {err}")
    for ref in refs:
        if summaries is None and ref.get("pmid"):
            failed.add(ref.get("doi"))
        elif ref.get("pmid") and ref["pmid"] not in summaries:
            errors.append(f"PubMed gave no record for PMID {ref['pmid']} ({ref.get('doi')}); "
                          "retraction check incomplete")
            failed.add(ref.get("doi"))
    if too_many_failures(failed, len(refs)):
        rest = {r.get("doi") for r in refs} - failed
        failed |= rest
        errors.append(f"Stopped after {len(failed) - len(rest)} failed lookups; "
                      f"{len(rest)} references not checked")
        return alerts, errors, failed
    notices, notice_errors, notice_failed = notices_for([r.get("doi") for r in refs])
    errors += notice_errors
    failed |= notice_failed
    workers = workers or WORKERS
    pool = concurrent.futures.ThreadPoolExecutor(max_workers=workers)
    try:
        apply_records(refs, pool, 2 * workers, summaries, notices, today, alerts, errors, failed)
    finally:
        # After a full pass every future is done. After an early stop, lookups still queued
        # are dropped and the ones running finish on their own and are ignored.
        pool.shutdown(wait=False, cancel_futures=True)
    return alerts, errors, failed


def apply_records(refs, pool, window, summaries, notices, today, alerts, errors, failed):
    """Look every reference's record up and apply each result in reference order.

    Only `window` lookups are queued ahead of the one being applied (two per thread keeps
    every thread busy), so when the run fails during an outage it wastes at most a window
    of extra lookups, instead of racing through the whole list."""
    futures = []
    for i, ref in enumerate(refs):
        if too_many_failures(failed, len(refs)):
            # The run fails anyway; stop now so it says why instead of hitting the job timeout.
            rest = {r.get("doi") for r in refs[i:]} - failed
            failed |= rest
            errors.append(f"Stopped after {len(failed) - len(rest)} failed lookups; "
                          f"{len(rest)} references not checked")
            break
        while len(futures) < len(refs) and len(futures) < i + window:
            futures.append(pool.submit(crossref_record, refs[len(futures)].get("doi")))
        doi = ref.get("doi")
        if doi in failed:  # its notice batch failed; the record alone would not be a check
            continue
        try:
            record = futures[i].result()
            if not record:
                errors.append(f"No Crossref record for {doi}")
                failed.add(doi)
                continue
        except Exception as err:
            errors.append(f"Lookup failed for {doi}: {err}")
            failed.add(doi)
            continue
        found = list(notices.get((doi or "").lower(), []))
        count = record.get("is-referenced-by-count")
        # Only real changes are written; the day's check date lives in status.json.
        if isinstance(count, int) and count != ref.get("citations"):
            ref["citations"] = count
            ref["citations_checked"] = today

        summary = (summaries or {}).get(ref.get("pmid"), {})
        if any("retracted publication" in str(p).lower() for p in summary.get("pubtype", [])):
            found.append({"type": "retraction", "pmid": ref["pmid"]})

        existing = ref.setdefault("updates", [])
        known = {(u.get("type", "").lower(), u.get("notice_doi")) for u in existing}
        retraction_known = any(re.search("retract|withdraw", u.get("type", ""), re.I) for u in existing)
        for notice in found:
            is_retraction = bool(re.search("retract|withdraw", notice["type"], re.I))
            if is_retraction and "notice_doi" not in notice and retraction_known:
                continue
            if (notice["type"].lower(), notice.get("notice_doi")) in known:
                continue
            existing.append(notice)
            known.add((notice["type"].lower(), notice.get("notice_doi")))
            retraction_known = retraction_known or is_retraction
            alerts.append({"type": notice["type"], "doi": doi, "title": ref["title"],
                           "notice_doi": notice.get("notice_doi"), "pmid": notice.get("pmid")})


def checked_status(refs, failed, previous, today):
    """Return (checked, lookup_failed) for status.json.

    lookup_failed maps each DOI whose check failed today to the last date it is known
    to have been checked; checked is the date by which every reference had been checked
    (today only when none failed). Neither ever claims a check that did not happen.

    Only a run that passed is committed, so in a status.json of this format (it has
    "checked") a DOI missing from lookup_failed was checked on that run's last_run.
    verification.checked is the date the reference was confirmed; it is no longer
    updated daily, so it only counts when it is later (a reference added since then).
    An older status.json's last_run proves nothing, so then only verification.checked counts."""
    prior = previous.get("lookup_failed", {})
    last_good = previous.get("last_run") if "checked" in previous else None
    lookup_failed = {}
    for ref in refs:
        doi = ref.get("doi")
        if doi not in failed:
            continue
        known = [d for d in (last_good, ref.get("verification", {}).get("checked")) if d]
        lookup_failed[doi] = prior.get(doi) if doi in prior else (max(known) if known else None)
    dates = list(lookup_failed.values())
    checked = today if not dates else (None if None in dates else min(dates))
    return checked, lookup_failed


def too_many_failures(failed, total):
    return len(failed) > MAX_FAILED_LOOKUPS or len(failed) > MAX_FAILED_FRACTION * max(total, 1)


def report_failure(message):
    print(f"::error::{message}", file=sys.stderr)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf8") as f:
            f.write(f"## Citation check failed\n\n{message}\n")


def alert_id(alert):
    key = "|".join(str(alert.get(k) or "") for k in ("doi", "type", "notice_doi", "pmid")).lower()
    return hashlib.sha1(key.encode("utf8")).hexdigest()[:10]


def record_alerts(state, alerts, today):
    """Keep each notice open in the issue until someone ticks Dismiss."""
    open_ids = {a["id"] for a in state["open"]}
    for alert in alerts:
        entry = dict(alert, id=alert_id(alert), found=today)
        if entry["id"] not in open_ids:
            state["open"].append(entry)
            open_ids.add(entry["id"])


def announcement(queue, alert_state):
    """(comment text, ids) for anything not announced before; ("", ids) if nothing is new.

    Marks nothing: the workflow records the ids with mark_announced only after the comment
    is posted, so a failed step announces again next run rather than never."""
    papers = [i for i in queue["pending"] if not i.get("announced")]
    notices = [a for a in alert_state["open"] if not a.get("announced")]
    ids = {"papers": [i["pmid"] for i in papers], "notices": [a["id"] for a in notices]}
    if not papers and not notices:
        return "", ids
    counts = []
    if notices:
        counts.append(f"{len(notices)} correction or retraction notice{'s' * (len(notices) != 1)}")
    if papers:
        counts.append(f"{len(papers)} paper{'s' * (len(papers) != 1)} to review")
    lines = [f"New since the last check: {' and '.join(counts)}. Details and checkboxes are in the issue body."]
    titles = [f"- **{safe_md(a['type'])}**: {safe_md(a['title'])}" for a in notices]
    titles += [f"- {safe_md(i['title'])}" for i in papers]
    lines += [""] + titles[:MAX_ANNOUNCED_TITLES]
    if len(titles) > MAX_ANNOUNCED_TITLES:
        lines.append(f"- and {len(titles) - MAX_ANNOUNCED_TITLES} more")
    return "\n".join(lines) + "\n", ids


def mark_announced(queue, alert_state, ids, today):
    """Record that these papers and notices were announced, so each triggers one comment.
    Returns how many were marked."""
    papers, notices = set(ids.get("papers", [])), set(ids.get("notices", []))
    marked = 0
    for entry in [i for i in queue["pending"] if i["pmid"] in papers] + \
            [a for a in alert_state["open"] if a["id"] in notices]:
        if not entry.get("announced"):
            entry["announced"] = today
            marked += 1
    return marked


def short_authors(summary):
    names = [a.get("name", "") for a in summary.get("authors", []) if a.get("name")]
    if not names:
        return "Unknown"
    parts = names[0].split()
    surname = " ".join(parts[:-1]) if len(parts) > 1 else parts[0]
    return f"{surname} et al." if len(names) > 1 else surname


def discover(refs, queue, queries):
    """Add new PubMed papers to the queue. Returns (new_items, errors)."""
    cited_dois = {(r.get("doi") or "").lower() for r in refs}
    cited_pmids = {r.get("pmid") for r in refs}
    seen = set(queue["seen"])
    new_items, errors = [], []
    for group, term in queries.items():
        q = urllib.parse.urlencode({"db": "pubmed", "retmode": "json", "datetype": "edat",
                                    "reldate": LOOKBACK_DAYS, "retmax": MAX_PER_QUERY, "term": term})
        try:
            ids = (fetch(f"{EUTILS}/esearch.fcgi?{q}") or {}).get("esearchresult", {}).get("idlist", [])
            time.sleep(PAUSE)
            fresh = [i for i in ids if i not in seen and i not in cited_pmids]
            summaries = pubmed_summaries(fresh)
        except Exception as err:
            errors.append(f"Search failed for group {group}: {err}")
            continue
        for pmid, summary in summaries.items():
            doi = next((a["value"].lower() for a in summary.get("articleids", [])
                        if a.get("idtype") == "doi"), "")
            # Without a DOI the paper can't be monitored; a later run retries once PubMed has one.
            if not doi or doi in cited_dois:
                continue
            year = re.match(r"\d{4}", summary.get("pubdate", "") or "")
            item = {"pmid": pmid, "doi": doi, "group": group, "title": summary.get("title", "").strip(),
                    "authors": short_authors(summary), "journal": summary.get("fulljournalname", ""),
                    "year": int(year.group()) if year else None, "queued": time.strftime("%Y-%m-%d")}
            queue["pending"].append(item)
            queue["seen"].append(pmid)
            seen.add(pmid)
            new_items.append(item)
        time.sleep(PAUSE)
    return new_items, errors


def safe_md(text):
    """Stop paper titles from pinging GitHub users or breaking the checklist."""
    return re.sub(r"\s+", " ", str(text)).replace("@", "@​").replace("<", "&lt;").replace("[", "\\[").replace("]", "\\]")


def size(text):
    return len(text.encode("utf8"))


def clip(text, limit=MAX_TITLE_CHARS):
    text = re.sub(r"\s+", " ", str(text)).strip()
    return text if len(text) <= limit else text[:limit - 1] + "…"


def section(title, intro, blocks, cap, what):
    return {"head": f"## {title}\n{intro}\n\n" if intro else f"## {title}\n\n",
            "blocks": blocks, "cap": cap, "what": what}


def render_issue(queue, alerts, errors, today, reading_list=(), expired=0):
    """Markdown for the review issue, always within ISSUE_BODY_BUDGET bytes.

    Sections are written in order of urgency. Each shows at most its cap, and stops early
    when the budget runs out; the rest are counted, not dropped from the data."""
    sections = []
    if errors:
        sections.append(section(f"Lookup problems ({len(errors)})", "The last good data stayed in place.",
                                [f"- {safe_md(clip(e))}\n" for e in errors], MAX_SHOWN_ERRORS, "problems"))
    if alerts:
        blocks = []
        for a in alerts:
            link = f" · [notice](https://doi.org/{a['notice_doi']})" if a.get("notice_doi") else ""
            blocks.append(f"**{safe_md(a['type'])}**: {safe_md(clip(a['title']))}  \n"
                          f"found {a.get('found', '?')} · https://doi.org/{a['doi']}{link}\n"
                          f"- [ ] Dismiss <!-- alert:{a['id']}:dismiss -->\n\n")
        sections.append(section(f"Correction and retraction notices ({len(alerts)})",
                                "Review any claims that rely on these papers. "
                                "Each notice stays here until you tick Dismiss.", blocks, MAX_SHOWN_ALERTS, "notices"))
    checks = [e for e in reading_list if e.get("page_check") == "open"]
    if checks:
        blocks = []
        for entry in checks:
            label = " · **preprint, not peer reviewed**" if entry.get("preprint") else ""
            blocks.append(f"**{safe_md(clip(entry['title']))}**  \n"
                          f"approved {entry['approved']} · check {', '.join(entry['pages'])} · "
                          f"https://doi.org/{entry['doi']}{label}\n"
                          f"- [ ] Page checked <!-- check:{entry['pmid']}:done -->\n\n")
        sections.append(section(f"Approved papers: pages to check ({len(checks)})",
                                "Approved papers go on the reading list (data/reading_list.json), not the Sources "
                                "page. Check whether the page should change, then tick the box. A paper becomes a "
                                "source only when a page claim cites it.", blocks, MAX_SHOWN_CHECKS, "page checks"))
    blocks = []
    for item in queue["pending"]:
        pid = item["pmid"]
        label = " · **preprint, not peer reviewed**" if is_preprint(item.get("doi"), item.get("journal")) else ""
        blocks.append(f"**{safe_md(clip(item['title']))}**  \n"
                      f"{safe_md(clip(item['authors'], 100))}, {safe_md(clip(item['journal'], 150))}, {item['year']} · "
                      f"group `{safe_md(item['group'])}` · https://doi.org/{item['doi']}{label}\n"
                      f"- [ ] Approve <!-- review:{pid}:approve -->\n"
                      f"- [ ] Dismiss <!-- review:{pid}:dismiss -->\n\n")
    intro = ("Tick one box per paper. The next daily run applies it. Approving puts a paper on the reading "
             "list and asks for a page check; it does not add it to Sources. "
             f"Papers not reviewed within {QUEUE_EXPIRY_DAYS} days expire.")
    if expired:
        intro += f" {expired} expired on this run."
    sections.append(section(f"New papers to review ({len(queue['pending'])})", intro, blocks,
                            MAX_SHOWN_PAPERS, "papers"))

    out = f"Last run: {today}\n\n"
    reserve = OVERFLOW_NOTE_BYTES * len(sections)  # room for every section's "N more" line
    for sec in sections:
        reserve -= OVERFLOW_NOTE_BYTES
        if size(out + sec["head"]) + reserve > ISSUE_BODY_BUDGET:
            out += f"_{len(sec['blocks'])} {sec['what']} not shown: the issue is at its size limit._\n\n"
            continue
        out += sec["head"]
        shown = 0
        for block in sec["blocks"][:sec["cap"]]:
            if size(out + block) + reserve + OVERFLOW_NOTE_BYTES > ISSUE_BODY_BUDGET:
                break
            out += block
            shown += 1
        if shown < len(sec["blocks"]):
            out += (f"_{len(sec['blocks']) - shown} more {sec['what']} not shown here. "
                    "They appear as the ones above are cleared._\n\n")
    if size(out) > ISSUE_BODY_BUDGET:  # cannot happen with the reserve above; never exceed the limit
        out = out.encode("utf8")[:ISSUE_BODY_BUDGET - 100].decode("utf8", "ignore") + "\n\n_Truncated._\n"
    return out


def expire_queue(queue, today):
    """Drop papers waiting longer than QUEUE_EXPIRY_DAYS. They stay in "seen", so they
    are never queued again. Returns how many expired."""
    now = datetime.date.fromisoformat(today)
    kept = []
    for item in queue["pending"]:
        queued = item.setdefault("queued", today)
        if (now - datetime.date.fromisoformat(queued)).days <= QUEUE_EXPIRY_DAYS:
            kept.append(item)
    expired = len(queue["pending"]) - len(kept)
    queue["pending"] = kept
    return expired


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--announce", type=Path,
                        help="write a notification comment here when there are new papers or notices, "
                             "and the ids it covers next to it (.json), for --mark-announced")
    parser.add_argument("--mark-announced", type=Path, metavar="IDS_JSON",
                        help="after the comment is posted: record its ids as announced, and do nothing else")
    args = parser.parse_args(argv)
    today = time.strftime("%Y-%m-%d")
    if args.mark_announced:
        ids = json.loads(args.mark_announced.read_text(encoding="utf8"))
        queue = load(DATA_DIR / "review_queue.json", {"pending": [], "seen": []})
        alert_state = load(DATA_DIR / "alerts.json", {"open": []})
        marked = mark_announced(queue, alert_state, ids, today)
        save(DATA_DIR / "review_queue.json", queue)
        save(DATA_DIR / "alerts.json", alert_state)
        print(f"Recorded {marked} announced papers and notices")
        return 0
    refs = load(DATA_DIR / "references.json", [])
    queue = load(DATA_DIR / "review_queue.json", {"pending": [], "seen": []})
    queries = load(DATA_DIR / "watch_queries.json", {})
    reading_list = load(DATA_DIR / "reading_list.json", [])
    alert_state = load(DATA_DIR / "alerts.json", {"open": []})

    previous = load(DATA_DIR / "status.json", {})
    alerts, errors, failed = check_references(refs, today)
    new_items, search_errors = discover(refs, queue, queries)
    expired = expire_queue(queue, today)
    errors += search_errors
    record_alerts(alert_state, alerts, today)
    if args.announce:
        text, ids = announcement(queue, alert_state)
        args.announce.write_text(text, encoding="utf8")
        args.announce.with_suffix(".json").write_text(json.dumps(ids) + "\n", encoding="utf8")

    save(DATA_DIR / "references.json", refs)
    save(DATA_DIR / "review_queue.json", queue)
    save(DATA_DIR / "alerts.json", alert_state)
    # The one record that changes every day: a dated commit keeps GitHub from pausing the schedule.
    checked, lookup_failed = checked_status(refs, failed, previous, today)
    save(DATA_DIR / "status.json", {"last_run": today, "checked": checked, "lookup_failed": lookup_failed,
                                    "references": len(refs), "alerts": len(alerts),
                                    "open_alerts": len(alert_state["open"]),
                                    "new_papers": len(new_items), "pending_review": len(queue["pending"]),
                                    "expired": expired,
                                    "errors": len(errors)})
    (DATA_DIR / "review_issue.md").write_text(render_issue(queue, alert_state["open"], errors, today, reading_list, expired), encoding="utf8")
    print(f"{len(refs) - len(failed)} of {len(refs)} references checked; {len(alerts)} new notices; {len(new_items)} new papers; "
          f"{len(queue['pending'])} pending; {len(errors)} errors")
    for err in errors:
        print("  !", err)
    if too_many_failures(failed, len(refs)):
        report_failure(f"{len(failed)} of {len(refs)} reference lookups failed (limit: more than "
                       f"{MAX_FAILED_LOOKUPS}, or more than {MAX_FAILED_FRACTION:.0%}). Citation counts and "
                       f"correction checks are incomplete, so this run publishes nothing. "
                       f"Sources stay dated {checked or 'unchecked'}.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
