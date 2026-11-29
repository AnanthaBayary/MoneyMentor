"""Build an independent, source-backed review aid for the 105-row NSE news sample.

This does NOT modify reviewer_category/reviewer_note and does NOT mark any row
as human_verified. It joins the sampled rows to the original raw NSE records,
then writes a separate assistant-audit recommendation file for human confirmation.
"""
from __future__ import annotations
import glob, json, os, re
from datetime import datetime
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SAMPLE = os.path.join(ROOT, "results", "news_classification_sample.csv")
RAW = os.path.join(ROOT, "data", "raw", "news")
OUT = os.path.join(ROOT, "results", "news_classification_audit.csv")
SUMMARY = os.path.join(ROOT, "results", "news_classification_audit_summary.json")

# Independent recommendation based on the complete NSE raw description/attachment
# text for each fixed row in the seeded sample. These are suggestions, not labels
# accepted as ground truth. Ambiguous generic filings are marked medium/low.
RECOMMENDATIONS = {
 1:("routine","high","Recognition/industry ranking press release; no financial, governance or legal event."),
 2:("routine","high","Periodic lost/forged/missing share certificate report is administrative."),
 3:("routine","high","Postal-ballot notice is a shareholder-process communication, not a substantive event category here."),
 4:("routine","medium","Board-meeting notice/outcome has no substantive decision in the supplied text."),
 5:("routine","high","Announcement only schedules the quarterly results release."),
 6:("routine","medium","Board-meeting media release; supplied text does not identify a substantive decision."),
 7:("routine","high","Award/recognition press release."),
 8:("routine","high","Industry ranking/recognition press release."),
 9:("routine","medium","Board-meeting notice advertisement; no substantive outcome in supplied text."),
 10:("routine","high","Industry award/recognition announcement."),
 11:("other","low","Regulation 30 reference is generic; the underlying material event is not present in the sampled description."),
 12:("routine","high","Investor/analyst meeting schedule."),
 13:("routine","high","Vendor/industry recognition announcement."),
 14:("mna","medium","Licensing agreement with another pharmaceutical company; strategic commercial agreement."),
 15:("routine","high","Corporate recognition/poll result."),
 16:("fund_raise","high","General Atlantic investment into Jio Platforms is a capital-raising/investment event."),
 17:("other","low","Super Suraksha matter is referenced without enough detail to distinguish litigation, regulatory action or other material issue."),
 18:("other","low","Generic Regulation 30 disclosure with no event detail in the sampled text."),
 19:("other","medium","Capacity expansion is an operational/capacity development, not an M&A event or routine notice."),
 20:("routine","high","Competency/partner recognition announcement."),
 21:("earnings","high","Quarterly operating update."),
 22:("routine","high","Announcement only schedules the quarterly results release."),
 23:("routine","high","Industry analyst recognition/leader announcement."),
 24:("other","low","Generic General Updates label with no underlying event detail; cannot confidently call it routine."),
 25:("other","low","Regulation 30 is a disclosure rule, not an event category; event details are absent from this sampled text."),
 26:("routine","medium","Board-meeting outcome is generic in the sampled text; no substantive decision identified."),
 27:("fund_raise","high","Signing of a EUR 70m credit line is financing/credit funding."),
 28:("routine","high","Notice of annual general meeting is a shareholder-process notice."),
 29:("routine","high","Monthly vehicle wholesale/operating update."),
 30:("other","medium","New product launch is a business/product development, not one of the specific event classes."),
 31:("other","medium","Clarification responding to public allegations; material context but no specific legal/regulatory action stated."),
 32:("other","medium","Declaration of commercial operation date for solar capacity is an operational milestone."),
 33:("earnings","medium","Form 20-F and press release is a financial reporting/annual filing item."),
 34:("other","low","Generic Regulation 30 disclosure; material event details are missing from sampled description."),
 35:("other","medium","Customer IT transformation engagement is a commercial/business update."),
 36:("management","high","Appointment of senior vice president and business head."),
 37:("mna","medium","MOU for a joint steel plant with POSCO is a strategic partnership/project agreement."),
 38:("routine","high","Dematerialised/rematerialised share report is administrative."),
 39:("other","medium","Opening a technology/partner centre is an operational expansion announcement."),
 40:("routine","low","Only 'intimation' is supplied; no substantive event can be identified."),
 41:("routine","high","Lost share certificate intimation is administrative."),
 42:("routine","high","Depository participant certificate/compliance filing is administrative."),
 43:("routine","high","Investor/analyst meeting update."),
 44:("routine","high","Transcript and recording of investor/analyst meeting."),
 45:("routine","high","Newspaper publication copy is administrative disclosure."),
 46:("earnings","high","Recording of presentation on unaudited quarterly financial results."),
 47:("routine","high","Investor/analyst meeting schedule."),
 48:("routine","high","Investor/analyst meeting schedule."),
 49:("routine","high","Postal ballot scrutiniser report and voting results are shareholder-process records."),
 50:("routine","high","Investor/analyst meeting update."),
 51:("routine","high","Loss of share certificates is administrative."),
 52:("routine","high","Investor presentation without a specified material event."),
 53:("routine","high","Link to recording of investor/analyst meeting."),
 54:("routine","high","Participation in investor conference; meeting schedule."),
 55:("regulatory","high","Trading-window closure under SEBI insider-trading regulations."),
 56:("routine","high","Investor presentation at AGM."),
 57:("fund_raise","high","Board meeting date changed for considering a fund-raising proposal."),
 58:("management","high","Re-appointment of an independent non-executive director."),
 59:("routine","high","Interest payment date notice for existing NCDs; debt servicing, not new fundraising."),
 60:("routine","high","Investor/analyst meeting update; not a financing event."),
 61:("earnings","high","Publication of unaudited quarterly/nine-month financial results."),
 62:("earnings","high","Financial results for year ended March 31, 2026."),
 63:("dividend_action","medium","Record date for interim dividend entitlement, phrased 'if any'; confirm dividend declaration separately."),
 64:("management","high","RBI approval for re-appointment of managing director and CEO."),
 65:("management","high","Appointment of joint statutory auditor."),
 66:("routine","medium","Annual information of debentures appears to be a periodic debt-holder disclosure, not a new issue."),
 67:("management","high","Appointment of director/KMP/senior management personnel."),
 68:("routine","high","Confirmation of timely interest payment on existing NCDs; debt servicing."),
 69:("other","medium","Sale/tendering of subsidiary shares under proposed buyback is a capital-structure/divestment action; not clearly issuer fundraising."),
 70:("dividend_action","high","Board-approved final dividend per share and record date."),
 71:("mna","high","NCLT order for a scheme of arrangement."),
 72:("routine","high","Newspaper publication of statutory notice; procedural disclosure."),
 73:("earnings","high","Press release on unaudited financial results."),
 74:("other","medium","Parent's investment in a subsidiary rights issue is a capital allocation/investment, not fundraising by the parent."),
 75:("earnings","high","Investor release concerning quarterly/nine-month financial results."),
 76:("fund_raise","high","Allotment of secured redeemable NCDs through private placement."),
 77:("dividend_action","high","Board declared dividend per equity share."),
 78:("mna","high","Amalgamation/merger announcement."),
 79:("mna","high","Acquisition announcement."),
 80:("earnings","high","Financial results for period ended March 31, 2020."),
 81:("management","high","Change in director."),
 82:("other","medium","ESOP/employee-benefit securities allotment; not a general capital raise."),
 83:("regulatory","high","Order passed by State GST authority."),
 84:("other","high","ESG rating is not a credit rating; retain in other unless taxonomy is expanded."),
 85:("management","high","Change in management."),
 86:("dividend_action","high","Date of payment of interim dividend."),
 87:("management","high","Change in director."),
 88:("litigation","high","Explicit pending litigation/dispute disclosure."),
 89:("mna","high","Incorporation of wholly owned subsidiary is a group-structure event."),
 90:("mna","high","Acquisition of equity shares in another group entity."),
 91:("regulatory","high","Action/order passed disclosure."),
 92:("dividend_action","high","Board recommended final dividend per share."),
 93:("earnings","high","Financial results for period ended March 31, 2020."),
 94:("mna","high","Acquisition/implementation of resolution plan for distressed company."),
 95:("management","high","Resignation of director/KMP/SMP."),
 96:("regulatory","high","Rumour verification filing under Regulation 30(11)."),
 97:("other","medium","Conversion filing; the precise security/conversion context is not in the sampled text."),
 98:("other","medium","Diversification/disinvestment; taxonomy does not have a dedicated divestment class."),
 99:("other","low","Material issue disclosure is generic; underlying issue not available in the sample text."),
 100:("other","high","Order/contract win is a commercial operating event outside the listed event classes."),
 101:("other","high","Large order win is a commercial operating event outside the listed event classes."),
 102:("regulatory","medium","Trading suspension notice for NCDs on redemption; exchange/market action."),
 103:("other","medium","Conversion filing; underlying transaction details are not in the sampled text."),
 104:("fund_raise","high","Qualified institutional placement is a capital-raising event."),
 105:("regulatory","high","Regulation 32 statement of deviation/variation in use of issue proceeds.")
}


def norm_dt(value):
    if not value: return None
    value = str(value).strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%d-%b-%Y %H:%M:%S", "%d-%b-%Y %H:%M", "%d/%m/%Y %H:%M:%S"):
        try:
            return datetime.strptime(value, fmt).strftime("%Y-%m-%d %H:%M:%S")
        except ValueError:
            pass
    try:
        parsed = pd.to_datetime(value, dayfirst=True, errors="coerce")
        return None if pd.isna(parsed) else parsed.strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return None


def load_raw_index():
    index = {}
    for filename in glob.glob(os.path.join(RAW, "*.json")):
        try:
            with open(filename, encoding="utf-8") as f: rows = json.load(f)
        except Exception:
            continue
        if not isinstance(rows, list): continue
        for row in rows:
            symbol = str(row.get("symbol", "")).strip().upper()
            for field in ("an_dt", "exchdisstime", "sort_date"):
                key_dt = norm_dt(row.get(field))
                if symbol and key_dt:
                    index[(symbol, key_dt)] = row
    return index


def main():
    sample = pd.read_csv(SAMPLE).fillna("")
    if len(sample) != 105:
        raise SystemExit(f"Expected 105 sample rows, found {len(sample)}")
    raw_index = load_raw_index()
    out = []
    missing = []
    for i, row in sample.iterrows():
        row_no = i + 1
        rec = raw_index.get((str(row["ticker"]).strip().upper(), str(row["ts"]).strip()))
        if rec is None:
            missing.append(row_no)
            rec = {}
        cat, conf, rationale = RECOMMENDATIONS[row_no]
        result = row.to_dict()
        result.update({
            "sample_row": row_no,
            "source_desc": rec.get("desc", ""),
            "source_text": rec.get("attchmntText", ""),
            "source_attachment_url": rec.get("attchmntFile", ""),
            "source_seq_id": rec.get("seq_id", ""),
            "source_exchange_timestamp": rec.get("an_dt", ""),
            "source_dissemination_timestamp": rec.get("exchdisstime", ""),
            "audit_recommended_category": cat,
            "audit_confidence": conf,
            "audit_rationale": rationale,
            "audit_status": "assistant_reviewed_against_raw_NSE_record",
        })
        out.append(result)
    frame = pd.DataFrame(out)
    frame.to_csv(OUT, index=False)
    counts = frame["audit_recommended_category"].value_counts().to_dict()
    changed = frame[frame["reviewer_category"].astype(str).str.lower() != frame["audit_recommended_category"]]
    summary = {
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "sample_rows": int(len(frame)),
        "raw_nse_records_matched": int(len(frame) - len(missing)),
        "unmatched_rows": missing,
        "recommendation_category_counts": {str(k): int(v) for k, v in counts.items()},
        "rows_where_existing_reviewer_category_differs_from_audit_recommendation": [int(x) for x in changed["sample_row"].tolist()],
        "difference_count": int(len(changed)),
        "human_verified_rows": int((frame.get("reviewer_status", pd.Series(dtype=str)).astype(str).str.lower() == "human_verified").sum()),
        "important_note": "The existing reviewer_category and reviewer_note columns are copied unchanged. audit_recommended_category is an independent assistant recommendation based on raw NSE descriptions/attachment text; it is NOT a human label, gold standard, or valid basis for classification accuracy. Confirm ambiguous rows and mark reviewer_status=human_verified only after a person checks the source attachment."
    }
    with open(SUMMARY, "w", encoding="utf-8") as f: json.dump(summary, f, indent=2)
    print(json.dumps(summary, indent=2))
    if missing: raise SystemExit(2)

if __name__ == "__main__": main()
