"""Load the sample sets: one written for this app, and public filings from CUAD (CC BY 4.0).

  python -m clauselight.seed            every set
  python -m clauselight.seed NETGEAR    only sets whose name contains this
"""

import sys
import time
from pathlib import Path

from huggingface_hub import hf_hub_download

from . import db, folders, ingest

CUAD = "CUAD_v1/full_contract_pdf/"
PART2 = CUAD + "Part_II/Commercial Contracts (Part II-A)/"
REAL = [
    ("NETGEAR and Ingram Micro", "A real distributor agreement from 1996 and an amendment that changed its territory.",
     ["NETGEAR,INC_04_21_2003-EX-10.16-DISTRIBUTOR AGREEMENT",
      "NETGEAR,INC_04_21_2003-EX-10.16- AMENDMENT #2 TO THE DISTRIBUTION AGREEMENT"],
     ["Distributor Agreement.pdf", "Amendment 2.pdf"]),
    ("Slinger Bag consulting agreement", "A real 14 page agreement with one consultant. Good for asking questions.",
     ["SLINGERBAGINC_05_27_2020-EX-10.7-CONSULTING AGREEMENT"], ["Consulting Agreement.pdf"]),
]
# Bare file names. The single contracts here are also kept out of the answer test in evals/answers.py.
SAMPLES = [PART2 + "Service/PAXMEDICA,INC_07_02_2020-EX-10.12-Master Service Agreement.PDF",
           PART2 + "Hosting/BANGIINC_05_25_2005-EX-10-Premium Managed Hosting Agreement.PDF",
           PART2 + "Consulting Agreements/SLINGERBAGINC_05_27_2020-EX-10.7-CONSULTING AGREEMENT.PDF"]


def _files() -> dict[str, str]:
    from huggingface_hub import HfApi
    return {Path(f).stem: f for f in HfApi().list_repo_files("theatticusproject/cuad", repo_type="dataset")
            if f.lower().endswith(".pdf")}


def load(name: str, note: str, files: list[tuple[str, bytes]]):
    """Replace one sample set."""
    for old in db.rows("select d.id from documents d join workspaces w on w.id = d.workspace_id where w.is_sample and w.name = %s",
                       name):
        ingest.forget(old["id"])
    db.run("delete from workspaces where is_sample and name = %s", name)
    ws = db.row("insert into workspaces (owner, name, note, is_sample) values ('sample', %s, %s, true) returning id", name, note)["id"]
    for file, data in files:
        ingest.submit(ws, "sample", file, data, sample=True)
    ingest.drain()
    # A running server may have taken some of the jobs, so wait for those too.
    while db.row("select 1 from jobs where workspace_id = %s and status in ('queued', 'working') limit 1", ws):
        ingest.drain()
        time.sleep(1)
    if len(files) < 3:
        # The checklist is made for whole contracts. A folder of short papers has little to fill in.
        for d in db.rows("select * from documents where workspace_id = %s", ws):
            ingest.want_terms(d)
        ingest.drain()
    r = db.row("select analysis, analysis_note, (select count(*) from findings where workspace_id = w.id and verification <> "
               "'rejected') as findings from workspaces w where id = %s", ws)
    print(name, r, flush=True)


def main() -> None:
    db.init()
    from evals.conflict_folders import equipment, lease
    wanted = [(f.name, f.note, [(n, folders.pdf(b, n.rsplit(".", 1)[0])) for n, b in f.files.items()]) for f in (folders.demo(), lease(), equipment())]
    files = _files()
    for name, note, sources, names in REAL:
        wanted.append((name, note, [
            (n, Path(hf_hub_download("theatticusproject/cuad", files[s], repo_type="dataset")).read_bytes())
            for s, n in zip(sources, names)]))
    # Sample sets from earlier versions are removed.
    db.run("delete from workspaces where is_sample and not name = any(%s)", [w[0] for w in wanted])
    for w in wanted:
        if len(sys.argv) < 2 or sys.argv[1].lower() in w[0].lower():
            load(*w)


if __name__ == "__main__":
    main()
