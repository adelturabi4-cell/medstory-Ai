"""Local statistical analysis only. No patient-facing exports or training joins."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

from bs4 import BeautifulSoup
import pandas as pd

from .download_nhanes import ROOT, FILES

COMMENTS = {"LBXSATSI":"LBDSATLC", "LBXSGTSI":"LBDSGTLC", "LBXSTB":"LBDSTBLC",
            "URXUMA":"URDUMALC", "URXUCR":"URDUCRLC",
            **{v:v+"LC" for v in ("SSTNT","SSTNIA","SSTNIS","SSTNIO")}}
DERIVED = {"URDACT","LBDLDL","LBDLDLM","LBDLDLN","LBXSGB","LBXSOSSI"}
CYCLES = {2017:"2017-2018",1999:"1999-2004"}


def codebook(path):
    doc = BeautifulSoup(path.read_bytes(),"html.parser")
    fields = {}
    for h in doc.select("h3[id]"):
        code = h["id"]
        title = h.get_text(" ",strip=True).split(" - ",1)[1]
        unit = re.search(r"\(([^()]*)\)$|,\s*(ng/L)$",title)
        kind = ("participant" if code=="SEQN" else "survey_weight" if code.startswith("WT")
                else "comment" if code.endswith("LC") or code=="SSPRISTP"
                else "derived" if code in DERIVED or code.startswith("LBDLDL")
                else "alternate_unit" if code.startswith(("LBD","URX")) and code.endswith("SI")
                or code in ("URXUMS","URXCRS") else "result")
        if kind in ("result","derived","alternate_unit") and not unit:
            raise ValueError(f"Missing official unit for {code}")
        table = h.find_next("table")
        if table is not None and table.find_previous("h3") != h:
            table = None
        codes = {}
        missing = None
        for tr in table.select("tr") if table else []:
            cells = [c.get_text(" ",strip=True) for c in tr.select("td")]
            if len(cells)<3:
                continue
            key,desc,count = cells[:3]
            if key==".":
                missing = int(count.replace(",",""))
            if key=="." or re.fullmatch(r"-?\d+(?:\.\d+)?",key):
                codes[key] = desc
        fields[code] = dict(title=title,unit=next((g for g in unit.groups() if g),None) if unit else None,
                            kind=kind,comment_variable=COMMENTS.get(code),codes=codes,
                            codebook_missing=missing)
    return fields


def participant_partition(seqn):
    # Stable across panels, independent of row order and survey variables.
    h = hashlib.sha256(f"nhanes-v1:{seqn}".encode()).digest()
    bucket = int.from_bytes(h[:4],"big") % 100
    return "analysis" if bucket<70 else "validation" if bucket<85 else "test"


def run():
    raw = ROOT/"raw"
    out = ROOT/"statistical"
    out.mkdir(exist_ok=True)
    sources = json.loads((ROOT/"sources.json").read_bytes())
    report, fields, participants = {},{},{}
    for name,year in FILES.items():
        for suffix in ("htm","xpt"):
            path = raw/f"{name}.{suffix}"
            if hashlib.sha256(path.read_bytes()).hexdigest()!=sources[path.name]["sha256"]:
                raise ValueError("Source hash mismatch")
        mapping = codebook(raw/f"{name}.htm")
        data = pd.read_sas(raw/f"{name}.xpt",format="xport")
        assert set(mapping)==set(data.columns)
        # pandas may decode an all-zero SAS transport field as a tiny nonzero float.
        # Confirm the actual bytes before correcting any such value.
        payload = (raw/f"{name}.xpt").read_bytes()
        base = payload.index(b"HEADER RECORD*******OBS     HEADER RECORD")+80
        stride = 8*len(data.columns)
        assert 0 <= len(payload)-base-stride*len(data) < 80
        corrections = 0
        for i,code in enumerate(data.columns):
            for row in data.index[(data[code].abs()<1e-70) & (data[code]!=0)]:
                pos = base + row*stride + i*8
                if payload[pos:pos+8] != bytes(8):
                    raise ValueError("Unexpected raw transport value")
                data.at[row,code] = 0.
                corrections += 1
        assert data.SEQN.notna().all() and data.SEQN.is_unique and (data.SEQN%1==0).all()
        data.SEQN = data.SEQN.astype("int64")
        for code,info in mapping.items():
            info["missing"] = int(data[code].isna().sum())
            if info["codebook_missing"] is not None and info["missing"]!=info["codebook_missing"]:
                raise ValueError(f"{name} {code} missing count discrepancy")
            if info["kind"]=="comment":
                info["observed_codes"] = {str(int(k)):int(v) for k,v in data[code].value_counts().items()}
                assert set(info["observed_codes"]) <= set(info["codes"])
        data.insert(0,"partition",data.SEQN.map(participant_partition))
        for seqn,split in zip(data.SEQN,data.partition):
            assert participants.setdefault(int(seqn),(year,split))==(year,split)
        path = out/f"{name}.csv.gz"
        data.to_csv(path,index=False,na_rep=".",compression={"method":"gzip","mtime":0})
        restored = pd.read_csv(path,na_values=["."],float_precision="round_trip")
        pd.testing.assert_frame_equal(data,restored,check_dtype=False,check_exact=True)
        cols = [k for k,v in mapping.items() if v["kind"] in ("result","derived","alternate_unit")]
        report[name] = dict(cycle=CYCLES[year],rows=len(data),variables=len(cols),zero_corrections=corrections,
                            nonmissing_cells=int(data[cols].count().sum()),
                            missing_cells=int(data[cols].isna().sum().sum()),
                            participants_with_results=int(data[cols].notna().any(axis=1).sum()),
                            partitions=data.partition.value_counts().to_dict())
        fields[name] = mapping
        print(name,report[name],flush=True)
    report["unique_participants"] = len(participants)
    report["cycles"] = dict(Counter(CYCLES[y] for y,s in participants.values()))
    report["partitions"] = dict(Counter(s for y,s in participants.values()))
    for fname,obj in [("variables",fields),("validation",report)]:
        (ROOT/f"{fname}.json").write_text(json.dumps(obj,indent=2,ensure_ascii=False),encoding="utf8")
    print(report["unique_participants"],report["cycles"],report["partitions"])


if __name__=="__main__":
    run()
