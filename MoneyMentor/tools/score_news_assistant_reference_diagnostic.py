"""Provisional assistant-reference agreement diagnostic; not final human validation."""
from pathlib import Path
import json
import pandas as pd
from sklearn.metrics import accuracy_score, precision_recall_fscore_support
ROOT=Path(__file__).resolve().parents[1]
d=pd.read_csv(ROOT/"results/news_assistant_adjudication_105_FINAL_REVIEW_2026-11-05.csv").fillna("")
d=d[~d.sample_row.astype(int).isin({11,17,18,34})]
labels=["routine","earnings","management","mna","regulatory","fund_raise","dividend_action","credit_rating","litigation","other"]
y=d.assistant_adjudicated_category.astype(str).str.lower()
p=d.classifier_assigned_category.astype(str).str.lower()
pr,rc,f1,s=precision_recall_fscore_support(y,p,labels=labels,zero_division=0)
out={"status":"PROVISIONAL_ASSISTANT_REFERENCE_DIAGNOSTIC_NOT_FINAL_VALIDATION","rows":int(len(d)),"human_verified_rows":0,"agreement":float(accuracy_score(y,p)),"macro_precision":float(pr.mean()),"macro_recall":float(rc.mean()),"macro_f1":float(f1.mean()),"note":"Assistant labels are not independent ground truth. Do not report these as final classifier performance."}
(ROOT/"results/news_assistant_reference_diagnostic_metrics_2026-11-05.json").write_text(json.dumps(out,indent=2),encoding="utf-8")
print(json.dumps(out,indent=2))
