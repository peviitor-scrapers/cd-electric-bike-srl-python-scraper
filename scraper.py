#!/usr/bin/env python3
"""Scraper pentru CD ELECTRIC BIKE S.R.L. (CIF 52031000) - peviitor.ro.

Sursa: REST API public al 9to5.ro. Căutăm anunțurile firmei prin
``/wp-json/wp/v2/job-listings?search=CD%20ELECTRIC%20BIKE`` (endpointul
``?company=`` ignoră filtrul, deci nu e folosit), apoi extragem JSON-LD
``JobPosting`` de pe fiecare pagină (datePosted / validThrough /
hiringOrganization / jobLocation).

La 29.11.2026 firma are un singur anunț live: „Însotitor Grup Turistic” în
Novaci, publicat 07.11.2026, valid până la 07.12.2026. Anunțul **nu era în
peviitor**: ``/v1/scraper/jobs/?cif=52031000`` -> 404 și
``/v1/search/?company=CD%20ELECTRIC%20BIKE%20S.R.L.`` -> 404. Deși
``_job_source`` e „ANOFM” (id 3332724), ANOFM-ul original a fost șters
(``vw_public_job_posting?id=3332724`` -> 0), deci nici runnerul ANOFM nu îl
acoperă. Code search în peviitor-ro / peviitor-scrapers după CIF / firmă /
9to5.ro -> 0 rezultate: niciun runner general nu preia sursa.

Reguli respectate:
  - numai GET public, fără autentificare;
  - GDPR: nu citim câmpurile de contact (nici ``_application`` ``jobs@9to5.ro``);
  - doar anunțuri ``publish``, ale firmei, proaspete (<= 180 zile) și neexpirate;
  - anti-dublare: verificăm URL-urile deja prezente pe CIF în peviitor;
  - ``python scraper.py`` = dry run; ``python scraper.py --upload`` = upload.
"""

import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone

CIF = "52031000"
COMPANY = "CD ELECTRIC BIKE S.R.L."
SEARCH_TERM = "CD ELECTRIC BIKE"
API_LIST = ("https://www.9to5.ro/wp-json/wp/v2/job-listings?search="
            + urllib.parse.quote(SEARCH_TERM) + "&per_page=100")
PEVIITOR_JOBS_URL = "https://api.peviitor.ro/v1/scraper/jobs/?cif=" + CIF
UPLOAD_URL = "https://api.peviitor.ro/v1/scraper/jobs/upload/"
USER_AGENT = "cd-electric-bike-srl-python-scraper"
FRESH_DAYS = 180

CITY_FIXES = {
    "NOVACI": "Novaci",
    "BUCURESTI": "București",
    "IASI": "Iași",
    "CRAIOVA": "Craiova",
    "TIMISOARA": "Timișoara",
    "CONSTANTA": "Constanța",
    "BRASOV": "Brașov",
    "GALATI": "Galați",
}


def fetch(url):
    """GET public cu User-Agent explicit."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read().decode("utf-8", "replace")


def listing_urls():
    """URL-urile anunțurilor publicate, din REST API-ul 9to5.ro."""
    data = json.loads(fetch(API_LIST))
    if not isinstance(data, list):
        return []
    return [row["link"] for row in data
            if row.get("status") == "publish" and row.get("link")]


def parse_job_posting(html):
    """Extrage JSON-LD JobPosting (primul obiect de tip JobPosting)."""
    for match in re.finditer(
            r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>',
            html, re.I | re.S):
        try:
            data = json.loads(match.group(1))
        except ValueError:
            continue
        candidates = data if isinstance(data, list) else [data]
        for obj in candidates:
            if isinstance(obj, dict) and obj.get("@type") == "JobPosting":
                return obj
    return None


def clean_city(location):
    """'Novaci' -> 'Novaci' (localitatea din JSON-LD, fără regiune)."""
    if isinstance(location, dict):
        raw = location.get("address", {})
        city = raw.get("addressLocality", "") if isinstance(raw, dict) else ""
    else:
        city = str(location or "")
    city = str(city).strip()
    if not city:
        return None
    key = city.upper()
    if key.startswith("BUCURESTI"):
        return "București"
    return CITY_FIXES.get(key, city)


def parse_date(value):
    """'2026-11-07T21:44:21+02:00' -> date(2026, 11, 7)."""
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def is_valid(posting, today=None):
    """Doar anunțurile firmei, proaspete și neexpirate."""
    today = today or date.today()
    hiring = posting.get("hiringOrganization") or {}
    if isinstance(hiring, dict) and hiring.get("name") != COMPANY:
        return False
    posted = parse_date(posting.get("datePosted"))
    if posted is None or not (timedelta(days=0) <= today - posted <= timedelta(days=FRESH_DAYS)):
        return False
    valid_through = parse_date(posting.get("validThrough"))
    if valid_through is not None and valid_through < today:
        return False
    return True


def build_job(url, posting):
    """Convertește JobPosting în formatul peviitor (fără date personale)."""
    job = {
        "url": url,
        "title": posting.get("title"),
        "company": COMPANY,
        "cif": CIF,
        "date": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "status": "scraped",
    }
    city = clean_city(posting.get("jobLocation"))
    if city:
        job["location"] = [city]
    return job


def existing_urls():
    """URL-uri deja încărcate pe acest CIF (anti-dublare)."""
    try:
        raw = fetch(PEVIITOR_JOBS_URL)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return set()
        raise
    start = min([i for i in (raw.find("["), raw.find("{")) if i >= 0], default=-1)
    if start < 0:
        return set()
    try:
        parsed = json.loads(raw[start:])
    except ValueError:
        return set()
    docs = (parsed if isinstance(parsed, list)
            else (parsed.get("response") or {}).get("docs") or parsed.get("data") or [])
    return {str(doc.get("url")) for doc in docs
            if isinstance(doc, dict) and doc.get("url")}


def upload(jobs):
    """Trimite joburile către peviitor și întoarce răspunsul API-ului."""
    body = json.dumps(jobs, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        UPLOAD_URL, data=body, method="POST",
        headers={"Content-Type": "application/json", "User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read().decode("utf-8")


def main():
    urls = listing_urls()
    today = date.today()
    peviitor_jobs = []
    skipped = 0
    for url in urls:
        posting = parse_job_posting(fetch(url))
        if posting and is_valid(posting, today):
            peviitor_jobs.append(build_job(url, posting))
        else:
            skipped += 1

    existing = existing_urls() if "--upload" in sys.argv else set()
    to_send = [job for job in peviitor_jobs if job["url"] not in existing]

    print(f"Sursa: {API_LIST}")
    print(f"Anunțe publicate pe 9to5.ro: {len(urls)}")
    print(f"Valide (<= {FRESH_DAYS} zile, neexpirate): {len(peviitor_jobs)} | Ignorate: {skipped}")
    if "--upload" in sys.argv:
        print(f"Deja în peviitor (nu se reîncarcă): {len(peviitor_jobs) - len(to_send)}")
    print("\nJSON pentru peviitor:")
    print(json.dumps(to_send, indent=2, ensure_ascii=False))

    if "--upload" in sys.argv:
        if to_send:
            print("Uploading...")
            print(upload(to_send))
        else:
            print("No valid jobs - nothing to upload.")
    else:
        print("DRY RUN - nothing was sent. Run with --upload to send the jobs.")


if __name__ == "__main__":
    main()
