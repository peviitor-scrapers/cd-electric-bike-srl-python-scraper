# CD ELECTRIC BIKE S.R.L. — scraper peviitor.ro

Sursă: REST API public al 9to5.ro. Căutăm anunțurile firmei prin
`/wp-json/wp/v2/job-listings?search=CD%20ELECTRIC%20BIKE&per_page=100`
(endpointul `?company=` ignoră filtrul, deci nu e folosit), apoi extragem
JSON-LD `JobPosting` de pe fiecare pagină.

## De ce există

- ANAF: `52031000` — CD ELECTRIC BIKE S.R.L., J2025045504001, Novaci, Gorj.
- La 29.11.2026: un anunț live pe 9to5.ro — „Însotitor Grup Turistic”, publicat
  07.11.2026, valid până la 07.12.2026, `status-publish`, firmă confirmată în
  JSON-LD. Adorio și Google preiau același anunț.
- **Nu era în peviitor**: `/v1/scraper/jobs/?cif=52031000` -> 404 și
  `/v1/search/?company=CD%20ELECTRIC%20BIKE%20S.R.L.` -> 404.
- Deși `_job_source` e „ANOFM” (id 3332724), anunțul ANOFM original e șters
  (`vw_public_job_posting?id=3332724` -> 0), deci runnerul ANOFM nu îl acoperă.
- Code search în `peviitor-ro` / `peviitor-scrapers` după CIF / firmă / 9to5.ro
  -> 0 rezultate: niciun runner general nu preia sursa.

## Reguli

- numai GET public, fără autentificare;
- GDPR: nu citim câmpurile de contact (nici `_application` `jobs@9to5.ro`);
- doar anunțuri `publish`, ale firmei, cu `datePosted` în ultimele 180 de zile
  și neexpirate (`validThrough`);
- anti-dublare: URL-urile deja prezente pe CIF nu se reîncarcă;
- `python scraper.py` = dry run; `python scraper.py --upload` = upload;
- teste offline: `python -m unittest discover -s tests -v`.

## Workflow

`.github/workflows/scrape.yml` rulează zilnic la 06:55 UTC și la `workflow_dispatch`.
