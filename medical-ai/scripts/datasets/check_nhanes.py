"""Aggregate statistical checks against the report engine. No participant report generation."""
from pathlib import Path
import json
import pandas as pd
from medstory.labs import LAB_FIELDS, analyze_report
from .download_nhanes import ROOT


def main():
    metadata = json.loads((ROOT/"variables.json").read_bytes())
    counts = {}
    for panel,fields in LAB_FIELDS.items():
        data = pd.read_csv(ROOT/"statistical"/f"{panel}.csv.gz",na_values=["."],float_precision="round_trip")
        counts[panel] = {}
        for col,(kind,alias) in fields.items():
            info = metadata[panel][col]
            unit = info["unit"]
            values = data[col].dropna()
            # Check parser fidelity on distinct numeric values without constructing linked reports.
            matches = 0
            for value in values.unique():
                text = f"{alias} {value} {unit}"
                observations = analyze_report(text)
                if len(observations)==1 and observations[0]["kind"]==kind and observations[0]["text"]==text:
                    matches+=1
            if matches != values.nunique():
                raise ValueError(f"Parser coverage mismatch: {panel} {col}")
            counts[panel][col] = dict(kind=kind,unit=unit,distinct_values=matches,
                                       nonmissing=len(values),missing=int(data[col].isna().sum()))
    (ROOT/"parser_statistics.json").write_text(json.dumps(counts,indent=2),encoding="utf8")
    print("Mapped fields",sum(len(x) for x in counts.values()),"distinct checks",
          sum(i["distinct_values"] for x in counts.values() for i in x.values()))


if __name__=="__main__":
    main()
