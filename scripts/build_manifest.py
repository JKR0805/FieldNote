"""Build CORPUS_MANIFEST.csv and docs/corpus_audit.md from audit evidence plus recorded decisions.

Decisions are human judgements made on text-layer scan evidence (data/audit/audit_raw.jsonl);
they are written down here so they are reviewable and reproducible. Run: python -I.
"""

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TODAY = "2026-12-06"
NOVIS = "Figures were not visually reviewed (text-layer scan only)."

FED = "US federal work, 17 U.S.C. §105 (agency-authored)"
FAA_BASIS = FED + "; third-party image contributors acknowledged in front matter"
DOE_BASIS = (
    "US federal agency publication (DOE). Distribution Statement A is a release marking, not a "
    "copyright statement; contractor authorship is not stated and cannot be excluded"
)
NASA_TECH_BASIS = (
    "US federal agency publication (NASA Technical Handbook, approved for public release); "
    "authorship by contractors not stated; figures may derive from cited literature"
)


def faa(title: str, date: str, ack: str) -> dict[str, str]:
    return {
        "title": title,
        "version_date": date,
        "tier": "B",
        "redistributable": "no",
        "basis": FAA_BASIS,
        "evidence": "Title page names U.S. Department of Transportation, Federal Aviation "
        "Administration, Flight Standards Service as publisher; no copyright notice, "
        "'with permission' or 'courtesy of' marker found by full-text scan.",
        "third_party": f"flagged: {ack}. {NOVIS}",
    }


def doe(title: str, date: str) -> dict[str, str]:
    return {
        "title": title,
        "version_date": date,
        "tier": "B",
        "redistributable": "no",
        "basis": DOE_BASIS,
        "evidence": "Title page (p.1-2): U.S. Department of Energy, 'Distribution Statement A. "
        "Approved for public release'; zero copyright, permission or courtesy markers in a "
        "full-text scan of every page.",
        "third_party": f"none found by text scan. {NOVIS}",
    }


DECISIONS: dict[str, dict[str, str]] = {
    "faa-amt-powerplant": faa(
        "Aviation Maintenance Technician Handbook - Powerplant (FAA-H-8083-32B)",
        "2023",
        "p.4 thanks named individuals and companies (e.g. Pratt & Whitney, Lycoming, DeltaHawk) "
        "for images used in chapters 1-11",
    ),
    "faa-weight-balance": faa(
        "Aircraft Weight and Balance Handbook (FAA-H-8083-1B)",
        "2016",
        "p.9 acknowledges contributors of images (e.g. an E6B flight computer image, ch.10)",
    ),
    "faa-instrument-flying": faa(
        "Instrument Flying Handbook (FAA-H-8083-15B)",
        "2012",
        "p.8 acknowledges imagery from the Purves laboratory / Seckel illusions (ch.3), "
        "Sikorsky and Robinson (ch.2) and Garmin",
    ),
    "faa-h-8083-5": faa(
        "Weight-Shift Control Aircraft Flying Handbook (FAA-H-8083-5)",
        "2008",
        "p.7 acknowledges contributors of images (e.g. Wills Wing, Inc.)",
    ),
    "faa-powered-parachute": faa(
        "Powered Parachute Flying Handbook", "2007", "p.5 acknowledges contributors of photography"
    ),
    "faa-h-8083-21": faa(
        "Rotorcraft Flying Handbook (FAA-H-8083-21)",
        "2000",
        "no image-contributor acknowledgement found in pp.1-15; later pages not individually read",
    ),
    "nist-hb105-2": {
        "title": "NIST Handbook 105-2: Specifications and Tolerances for Reference Standard and "
        "Field Standard Weights and Measures",
        "version_date": "2021",
        "tier": "A",
        "redistributable": "unknown",
        "basis": FED,
        "evidence": "Title page names NIST (U.S. Department of Commerce); 'available free of "
        "charge' DOI 10.6028/NIST.HB.105-2e2021; no copyright markers by full-text scan.",
        "third_party": f"none found by text scan. {NOVIS}",
    },
    "nasa-se-handbook": {
        "title": "NASA Systems Engineering Handbook (NASA/SP-2016-6105 Rev2)",
        "version_date": "2016",
        "tier": "A",
        "redistributable": "unknown",
        "basis": FED,
        "evidence": "Cover: National Aeronautics and Space Administration, NASA SP-2016-6105 "
        "Rev2; acknowledgments (p.9) list NASA centres' staff.",
        "third_party": "none in content. '(c) 2009 MIT' appears only inside a reference citation "
        f"(p.282). {NOVIS}",
    },
    "nasa-msfc-hdbk-3697": {
        "title": "MSFC-HDBK-3697 Electrical Bonding Design Guide Handbook",
        "version_date": "2014-03-24",
        "tier": "A",
        "redistributable": "unknown",
        "basis": FED,
        "evidence": "Cover: NASA George C. Marshall Space Flight Center, MSFC Technical Standard, "
        "'Approved for Public Release'; no copyright markers by full-text scan.",
        "third_party": f"none found by text scan. {NOVIS}",
    },
    "nasa-hdbk-4002b": {
        "title": "NASA-HDBK-4002B Mitigating In-Space Charging Effects - A Guideline",
        "version_date": "2022-06-07",
        "tier": "B",
        "redistributable": "no",
        "basis": NASA_TECH_BASIS,
        "evidence": "Cover: NASA Technical Handbook, Office of the NASA Chief Engineer, 'Approved "
        "for public release - distribution is unlimited'; no copyright markers by scan.",
        "third_party": f"none found by text scan; trade names noted for identification only. {NOVIS}",
    },
    "nasa-hdbk-4007": {
        "title": "NASA-HDBK-4007 Spacecraft High-Voltage Paschen and Corona Design Handbook "
        "(with Change 3)",
        "version_date": "2020-12-29",
        "tier": "B",
        "redistributable": "no",
        "basis": NASA_TECH_BASIS,
        "evidence": "Cover: NASA Technical Handbook, approved for public release; no copyright "
        "markers by full-text scan.",
        "third_party": f"none found by text scan. {NOVIS}",
    },
    "usgs-tm3-b10": {
        "title": "USGS Groundwater Toolbox User Guide (Techniques and Methods 3-B10)",
        "version_date": "2015",
        "tier": "A",
        "redistributable": "unknown",
        "basis": FED,
        "evidence": "Title page: U.S. Department of the Interior, U.S. Geological Survey. p.4 "
        "boilerplate: product 'for the most part, is in the public domain' but may contain "
        "copyrighted materials 'as noted in the text'.",
        "third_party": f"none noted in text by scan (boilerplate only). {NOVIS}",
    },
    "usgs-tm4-d3": {
        "title": "USGS Hydrologic Toolbox (Techniques and Methods 4-D3)",
        "version_date": "unspecified",
        "tier": "A",
        "redistributable": "unknown",
        "basis": FED,
        "evidence": "Title page: U.S. Department of the Interior, U.S. Geological Survey. p.4 "
        "public-domain boilerplate with 'as noted in the text' exception.",
        "third_party": f"none noted in text by scan (boilerplate only). {NOVIS}",
    },
    "usgs-twri3-a13": {
        "title": "Computation of Continuous Records of Streamflow (TWRI 3-A13)",
        "version_date": "1983 (2nd printing 1989)",
        "tier": "A",
        "redistributable": "unknown",
        "basis": FED,
        "evidence": "Title page: U.S. Geological Survey, by E. J. Kennedy; U.S. Government "
        "Printing Office.",
        "third_party": f"none found by text scan. {NOVIS}",
    },
    "usgs-ofr00-213": {
        "title": "Interagency Field Manual for the Collection of Water-Quality Data (OFR 00-213)",
        "version_date": "2000",
        "tier": "A",
        "redistributable": "unknown",
        "basis": FED,
        "evidence": "Title page: U.S. Geological Survey Open-File Report, in cooperation with the "
        "U.S. EPA; no copyright markers by scan (trademark symbols are product names).",
        "third_party": f"none found by text scan. {NOVIS}",
    },
}

REJECTED: dict[str, str] = {
    "faa-amt-handbook": "Third-party content: 'Copyright 1997 TM Technologies' figure (p.294) and "
    "'Courtesy of AT&T Archives' figure (p.605). Also 1,052 pages.",
    "faa-amt-general": "Third-party images named in acknowledgments (Victor Aviation, ch.10; "
    "Snap-on Incorporated, ch.11; p.4) plus many brand-name trademarks.",
    "faa-h-8083-19a": "Cover and chapter photos 'courtesy of' Cessna, Cirrus Design and Eclipse "
    "Aviation (p.7).",
    "nist-hb44-2026": "p.346 states NIST is 'seeking written permission' from NEMA to reprint "
    "material, i.e. third-party content; also 592 pages.",
    "nist-sp811-2008": "URL returned an HTML page, not a PDF; not re-sourced in this pass.",
    "doe-sourcebook-compressed-air": "Figures marked 'Copyright 2003 by Compressed Air Challenge'.",
    "doe-sourcebook-motors": "Figures 'Courtesy of' Leeson Electric and Gates Rubber Company.",
    "doe-sourcebook-process-heating": "Photos 'courtesy of' Lindberg/SPX, Foster Wheeler, "
    "Surface Combustion, E3M.",
    "doe-sourcebook-steam": "'Excerpted with permission from ASME' (pp.31-32).",
    "doe-sourcebook-fans": "'Copyright CML Northern Blower Inc., 1989. All rights reserved' (p.2) "
    "and New York Blower Company text 'used with permission' (p.79).",
    "usgs-tm1-a1": "'Photographs used with permission of vendors' (p.42).",
}

DOE_TITLES = {
    "1011": ("Electrical Science", 4, "1992-06"),
    "1012": ("Thermodynamics, Heat Transfer, and Fluid Flow", 3, "1992-06"),
    "1013": ("Instrumentation and Control", 2, "1992-06"),
    "1014": ("Mathematics", 2, "1992-06"),
    "1016": ("Engineering Symbology, Prints, and Drawings", 2, "1993-01"),
    "1017": ("Material Science", 2, "1993-01"),
    "1018": ("Mechanical Science", 2, "1993-01"),
}
for num, (name, nvol, date) in DOE_TITLES.items():
    for v in range(1, nvol + 1):
        DECISIONS[f"doe-hdbk-{num}-v{v}"] = doe(
            f"DOE-HDBK-{num}/{v}: DOE Fundamentals Handbook, {name}, Volume {v} of {nvol}", date
        )

# Publisher reuse-policy statements, quoted from the agency pages (fetched 2026-12-09 by an
# automated fetch; wording to be checked against the live page before any redistribution).
# FAA (faa.gov/web_policies answered 403) and USGS (usgs.gov copyrights-and-credits returned an
# empty 202) could not be fetched, so they have no entry yet.
POLICY_FETCHED = "2026-12-09"
PUBLISHER_POLICY = {
    "DOE": (
        "https://www.energy.gov/about-us/web-policies (last updated 2018-01-26)",
        (
            "'Government information at DOE websites is in the public domain.' 'Public domain "
            "information may be freely distributed and copied' (acknowledgement of DOE requested). "
            "Caveat: material contributed or licensed by others 'may be protected by U.S. and "
            "foreign copyright laws'; 'Please note that some images on our site may have been "
            "obtained from other organizations.'"
        ),
    ),
    "NASA": (
        (
            "https://www.nasa.gov/nasa-brand-center/images-and-media/ (last updated 2026-10-27); "
            "standards.nasa.gov states no reuse terms, only 'Public Users may access NASA and Center "
            "Technical Standards authorized for public release'"
        ),
        (
            "NASA content 'generally are not subject to copyright in the United States'; 'NASA should "
            "be acknowledged as the source of the material'; caveat: 'NASA occasionally uses "
            "copyright-protected material of third parties with permission on its website.' The page "
            "covers images "
            "and media, not technical documents by name."
        ),
    ),
    "NIST": (
        (
            "https://www.nist.gov/open/copyright-fair-use-and-licensing-statements-srd-data-software-"
            "and-technical-series-publications (updated 2026-11-05)"
        ),
        (
            "'Works authored by NIST employees are not subject to Copyright protection within the "
            "United States; foreign rights are reserved.' Caveat: 'Some works published by NIST may "
            "have been written by third parties and may be subject to copyright protection.'"
        ),
    ),
}


def evidence_with_policy(evidence: str, publisher: str) -> str:
    if publisher not in PUBLISHER_POLICY:
        return evidence
    url, quote = PUBLISHER_POLICY[publisher]
    return f"{evidence} Publisher policy ({url}; fetched {POLICY_FETCHED}): {quote}"


FIELDS = [
    "doc_id",
    "title",
    "publisher",
    "version_date",
    "url",
    "retrieved_on",
    "sha256",
    "pages",
    "rights_basis",
    "rights_evidence",
    "third_party_content",
    "redistributable",
]


def main() -> int:
    audit = {}
    for ln in (ROOT / "data" / "audit" / "audit_raw.jsonl").read_text("utf-8").splitlines():
        r = json.loads(ln)
        audit[r["doc_id"]] = r
    rows = []
    for did, d in sorted(DECISIONS.items()):
        a = audit.get(did)
        if not a or a.get("status") != "ok":
            print(f"missing audit evidence for {did}", file=sys.stderr)
            return 1
        rows.append(
            {
                "doc_id": did,
                "title": d["title"],
                "publisher": a["publisher"],
                "version_date": d["version_date"],
                "url": a["url"],
                "retrieved_on": TODAY,
                "sha256": a["sha256"],
                "pages": a["pages"],
                "rights_basis": d["basis"],
                "rights_evidence": evidence_with_policy(d["evidence"], a["publisher"]),
                "third_party_content": d["third_party"],
                "redistributable": d["redistributable"],
            }
        )
    with open(ROOT / "CORPUS_MANIFEST.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    total = sum(r["pages"] for r in rows)
    tiers = {t: sum(1 for d in DECISIONS.values() if d["tier"] == t) for t in "AB"}
    print(
        f"manifest: {len(rows)} documents, {total} pages, tiers {tiers}, rejected {len(REJECTED)}"
    )
    unreviewed = sorted(set(audit) - set(DECISIONS) - set(REJECTED))
    if unreviewed:
        print("audited but undecided:", unreviewed, file=sys.stderr)
        return 1
    (ROOT / "data" / "audit" / "rejected.json").write_text(
        json.dumps(REJECTED, indent=2), encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
