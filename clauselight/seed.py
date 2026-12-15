"""Load the three sample contracts (public filings, from CUAD, CC BY 4.0).

  python -m clauselight.seed
"""

from pathlib import Path

from huggingface_hub import hf_hub_download

from . import db, ingest, terms

ROOT = "CUAD_v1/full_contract_pdf/Part_II/Commercial Contracts (Part II-A)/"
SAMPLES = [
    "Service/PAXMEDICA,INC_07_02_2020-EX-10.12-Master Service Agreement.PDF",
    "Hosting/BANGIINC_05_25_2005-EX-10-Premium Managed Hosting Agreement.PDF",
    "Consulting Agreements/SLINGERBAGINC_05_27_2020-EX-10.7-CONSULTING AGREEMENT.PDF",
]


def main() -> None:
    db.init()
    for old in db.rows("delete from documents where is_sample returning id"):
        ingest.file_of(old["id"]).unlink(missing_ok=True)
    for name in SAMPLES:
        path = hf_hub_download("theatticusproject/cuad", ROOT + name, repo_type="dataset")
        doc_id = ingest.submit("sample", Path(name).name, Path(path).read_bytes(), sample=True)
        db.run("update documents set status = 'working' where id = %s", doc_id)
        ingest.process({"id": doc_id, "filename": Path(name).name})
        terms.extract(db.row("select id, title, text from documents where id = %s", doc_id))
        d = db.row("select title, kind, overview, page_count, chunk_count, timings from documents "
                   "where id = %s", doc_id)
        print(d)
        for t in db.rows("select body from terms where document_id = %s order by position", doc_id):
            b = t["body"]
            c = b.get("compare") or {}
            print("  ", b["name"], "|", b.get("summary") or
                  ("UNVERIFIED" if b.get("unverified") else "not found"),
                  "| p", [q["page"] for q in b.get("quotes", [])], "|", c.get("percentile"),
                  "unusual" if c.get("unusual") else "", "one-sided" if b.get("one_sided") else "")


if __name__ == "__main__":
    main()
