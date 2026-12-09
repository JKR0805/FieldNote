# Corpus audit (2026-12-06)

**Scope of this audit.** I assessed rights from each PDF's *text layer* (front matter, a full-text scan for copyright / permission / courtesy markers) and the publisher named on the title page, with an AI assistant (Claude) doing the scanning and first-pass judgements. I did **not** view the figures. On 2026-12-09 I added the publisher's own reuse-policy statement to `rights_evidence` for DOE, NASA and NIST (see "Publisher policy pages" below). These are evidence-based judgements, not legal advice; I would confirm them before any redistribution. I commit no PDFs: documents are referenced by URL and SHA-256.

Reproduce: `scripts/audit_candidates.py` (download + scan) then `scripts/build_manifest.py` (decisions).

**Result:** 32 accepted documents, 4739 pages; 11 rejected (of 43 candidates). Tier A = federal agency authorship stated and no third-party indicators found. Tier B = federal publisher, but third-party image contributors are acknowledged, or contractor authorship cannot be excluded.

## Accepted

| doc_id | pages | pub | tier-relevant note |
|---|---|---|---|
| doe-hdbk-1011-v1 | 166 | DOE | contractor authorship unstated |
| doe-hdbk-1011-v2 | 118 | DOE | contractor authorship unstated |
| doe-hdbk-1011-v3 | 126 | DOE | contractor authorship unstated |
| doe-hdbk-1011-v4 | 142 | DOE | contractor authorship unstated |
| doe-hdbk-1012-v1 | 138 | DOE | contractor authorship unstated |
| doe-hdbk-1012-v2 | 80 | DOE | contractor authorship unstated |
| doe-hdbk-1012-v3 | 82 | DOE | contractor authorship unstated |
| doe-hdbk-1013-v1 | 132 | DOE | contractor authorship unstated |
| doe-hdbk-1013-v2 | 168 | DOE | contractor authorship unstated |
| doe-hdbk-1014-v1 | 206 | DOE | contractor authorship unstated |
| doe-hdbk-1014-v2 | 112 | DOE | contractor authorship unstated |
| doe-hdbk-1016-v1 | 120 | DOE | contractor authorship unstated |
| doe-hdbk-1016-v2 | 96 | DOE | contractor authorship unstated |
| doe-hdbk-1017-v1 | 102 | DOE | contractor authorship unstated |
| doe-hdbk-1017-v2 | 112 | DOE | contractor authorship unstated |
| doe-hdbk-1018-v1 | 122 | DOE | contractor authorship unstated |
| doe-hdbk-1018-v2 | 130 | DOE | contractor authorship unstated |
| faa-amt-powerplant | 500 | FAA | flagged |
| faa-h-8083-21 | 207 | FAA | flagged |
| faa-h-8083-5 | 280 | FAA | flagged |
| faa-instrument-flying | 371 | FAA | flagged |
| faa-powered-parachute | 161 | FAA | flagged |
| faa-weight-balance | 114 | FAA | flagged |
| nasa-hdbk-4002b | 209 | NASA | contractor authorship unstated |
| nasa-hdbk-4007 | 147 | NASA | contractor authorship unstated |
| nasa-msfc-hdbk-3697 | 64 | NASA | clean by text scan |
| nasa-se-handbook | 297 | NASA | clean by text scan |
| nist-hb105-2 | 19 | NIST | clean by text scan |
| usgs-ofr00-213 | 85 | USGS | clean by text scan |
| usgs-tm3-b10 | 40 | USGS | clean by text scan |
| usgs-tm4-d3 | 34 | USGS | clean by text scan |
| usgs-twri3-a13 | 59 | USGS | clean by text scan |

## Rejected

| doc_id | reason |
|---|---|
| faa-amt-handbook | Third-party content: 'Copyright 1997 TM Technologies' figure (p.294) and 'Courtesy of AT&T Archives' figure (p.605). Also 1,052 pages. |
| faa-amt-general | Third-party images named in acknowledgments (Victor Aviation, ch.10; Snap-on Incorporated, ch.11; p.4) plus many brand-name trademarks. |
| faa-h-8083-19a | Cover and chapter photos 'courtesy of' Cessna, Cirrus Design and Eclipse Aviation (p.7). |
| nist-hb44-2026 | p.346 states NIST is 'seeking written permission' from NEMA to reprint material, i.e. third-party content; also 592 pages. |
| nist-sp811-2008 | URL returned an HTML page, not a PDF; not re-sourced in this pass. |
| doe-sourcebook-compressed-air | Figures marked 'Copyright 2003 by Compressed Air Challenge'. |
| doe-sourcebook-motors | Figures 'Courtesy of' Leeson Electric and Gates Rubber Company. |
| doe-sourcebook-process-heating | Photos 'courtesy of' Lindberg/SPX, Foster Wheeler, Surface Combustion, E3M. |
| doe-sourcebook-steam | 'Excerpted with permission from ASME' (pp.31-32). |
| doe-sourcebook-fans | 'Copyright CML Northern Blower Inc., 1989. All rights reserved' (p.2) and New York Blower Company text 'used with permission' (p.79). |
| usgs-tm1-a1 | 'Photographs used with permission of vendors' (p.42). |

## Gaps against the plan

- **Page budget:** 4,739 pages exceeds my plan's 2,000-4,000 estimate (visual index ~1.9 GB at 0.39 MB/page). Trim at indexing time (e.g. drop the DOE volumes with the lowest figure/table density) if GPU time is tight.
- **Scanned documents:** my plan asks for at least five scanned documents. None of the accepted PDFs is image-only; the highest scanned-page counts are 8-14 pages per document (figure pages with no text layer). Scanned-document coverage is **not met**. On 2026-12-09 I decided to record this as a deviation from the plan instead of sourcing more documents (`docs/report.md` section 8).
- **Table/schematic mix:** not yet measured; the Phase 2 proof of concept samples hard pages from these documents.
- **Free-tier generation:** Tier B documents contain acknowledged third-party images. Do not send their page images to a free-tier API that trains on inputs; use a paid/no-training provider or a local VLM for them.
- **Publisher policy pages** (fetched 2026-12-09 with an automated fetch, which the AI assistant ran; quotes are in `rights_evidence` and in `scripts/build_manifest.py`, and I would check the wording against the live pages before any redistribution):
  - **DOE** ([web policies](https://www.energy.gov/about-us/web-policies), last updated 2018-01-26): "Government information at DOE websites is in the public domain." "Public domain information may be freely distributed and copied", with acknowledgement of DOE requested. It warns that material contributed or licensed by private individuals, companies or organizations "may be protected by U.S. and foreign copyright laws", and: "Please note that some images on our site may have been obtained from other organizations."
  - **NASA** ([images and media guidelines](https://www.nasa.gov/nasa-brand-center/images-and-media/), last updated 2026-10-27): NASA content "generally are not subject to copyright in the United States", with the caveat that "NASA occasionally uses copyright-protected material of third parties with permission on its website." The page is about images and media and does not name technical documents. standards.nasa.gov, where three of the four NASA handbooks come from, gives no reuse terms, only that public users "may access NASA and Center Technical Standards authorized for public release".
  - **NIST** ([technical series statement](https://www.nist.gov/open/copyright-fair-use-and-licensing-statements-srd-data-software-and-technical-series-publications), updated 2026-11-05): "Works authored by NIST employees are not subject to Copyright protection within the United States; foreign rights are reserved." Caveat: "Some works published by NIST may have been written by third parties and may be subject to copyright protection."
  - **FAA and USGS: not quoted yet.** faa.gov/web_policies answered 403 and the USGS copyrights-and-credits page returned an empty response to the automated fetch. Their 10 documents keep text-scan evidence only. Copying the two policy sections from a browser would close this.
  - None of the three quotes changes a decision: each confirms the §105 basis for agency-authored work and carries the same third-party caveat my tiers already account for.
