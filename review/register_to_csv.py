#!/usr/bin/env python3
"""Convert review/claims-register.md into a machine-readable table, review/claims-register.csv.

One row per register entry (an ID such as A1, Z19b or R1A5 at the start of a line, with its indented
continuation lines). Columns: key, id, section, status, text, superseded_note. A few IDs recur in different sections of the
Markdown (for example M1-M4); key = section letter + "/" + id, with "#2" added to the
second occurrence, is unique.
  status          the label after the trailing run of dots on the entry (SOLID, PRESS, INFER, OPEN,
                  RETRACTED, ...); empty where the entry carries none
  superseded_note any bracketed [SUPERSEDED ...] / [REVISED ...] remark attached to the entry
Section headings and the free-text bullet notes between entries are not claims and are not exported;
the Markdown file remains the authoritative version.
Usage: python3 review/register_to_csv.py"""
import csv, re
from pathlib import Path

HERE = Path(__file__).resolve().parent
src = (HERE / "claims-register.md").read_text(encoding="utf-8").splitlines()
ID = re.compile(r"^([A-Z]{1,3}\d*[A-Z]?\d*[a-z]?|R1[A-Z]\d*|R1X)\s{1,}(\S.*)$")
rows, cur, section = [], None, ""


def close():
    if cur is None:
        return
    text = " ".join(cur["lines"])
    text = re.sub(r"\s+", " ", text).strip()
    note = " ".join(re.findall(r"\[[^\]]*(?:SUPERSEDED|REVISED|CORRECTED)[^\]]*\]", text))
    m = None
    for m in re.finditer(r"\.{2,}\s*([A-Z][A-Za-z0-9 /(),\-+]*?)\s*(?=$|\[|\s{2})", text):
        pass
    if m is None:   # a few entries end "... . SOLID" or "... SOLID" without a dot run
        m = re.search(r"(?:\s\.)?\s+((?:SOLID|PRESS|INFER|OPEN|RETRACTED|FIXED)[A-Za-z0-9 /(),\-+]*?)\s*(?=$|\[)", text[-80:])
        if m:
            off = len(text) - len(text[-80:])
            status, body = m.group(1).strip(), text[:off + m.start()].strip()
        else:
            status, body = "", text
    else:
        status, body = m.group(1).strip(), text[:m.start()].strip()
    rows.append({"key": section.split(".")[0] + "/" + cur["id"], "id": cur["id"], "section": section, "status": status, "text": body, "superseded_note": note})


for line in src:
    if line.startswith("## "):
        close(); cur = None
        section = line[3:].strip()
        continue
    m = ID.match(line)
    if m and re.search(r"\d|X$", m.group(1)) and not line.startswith(("- ", "* ")):
        close()
        cur = {"id": m.group(1), "lines": [m.group(2)]}
    elif cur is not None and (line.startswith(" ") or line.startswith("\t")) and line.strip():
        cur["lines"].append(line.strip())
    elif cur is not None and not line.strip():
        close(); cur = None
    elif cur is not None:
        close(); cur = None
close()

seen = {}
for r in rows:                      # the Markdown has two "M." sections; number a repeated key
    seen[r["key"]] = seen.get(r["key"], 0) + 1
    if seen[r["key"]] > 1:
        r["key"] += f"#{seen[r['key']]}"

with open(HERE / "claims-register.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=["key", "id", "section", "status", "text", "superseded_note"])
    w.writeheader(); w.writerows(rows)
print(f"{len(rows)} entries -> claims-register.csv")
