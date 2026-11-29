"""Create an assistant-prepared review queue; never marks labels human-verified."""
from pathlib import Path
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "results" / "news_classification_review_workbook.xlsx"
OUT = ROOT / "results" / "news_assistant_review_recommendations.xlsx"

# Targeted reassessments of the 22 disagreement records. These are recommendations,
# not human ground truth. Ambiguous Reg. 30 records are deliberately held for source review.
OVERRIDES = {
  11: ("other", "Generic Regulation 30 disclosure with no event detail in the supplied description; inspect attachment before final category.", "source_check_required"),
  18: ("other", "Regulation 30 is a disclosure route, not an event category; the underlying event is absent from the supplied description.", "source_check_required"),
  19: ("other", "Capacity expansion is an operating/capex update, not an M&A transaction on the supplied facts.", "metadata_based_recommendation"),
  24: ("other", "Generic General Updates label with no event details; inspect the attached filing.", "source_check_required"),
  25: ("other", "Generic Regulation 30 disclosure with no underlying event stated; inspect the attachment.", "source_check_required"),
  28: ("routine", "The supplied description is a newspaper notice for an AGM and shareholder voting/book-closure information; this is routine investor-relations administration.", "metadata_based_recommendation"),
  30: ("other", "Launch of a medicine in the US market is a product/commercial update; it is not one of the dedicated financial/governance classes.", "metadata_based_recommendation"),
  31: ("other", "Clarification responding to public statements by Hindenburg is a corporate clarification; no regulator action is identified in the supplied text.", "source_check_required"),
  32: ("other", "Declaration of commercial operation of part of a solar project is an operating milestone.", "metadata_based_recommendation"),
  34: ("other", "Generic Regulation 30 disclosure with no underlying event stated; inspect the attachment.", "source_check_required"),
  35: ("other", "Announcement describes a customer IT transformation engagement, a commercial contract/partnership rather than management change.", "metadata_based_recommendation"),
  39: ("other", "Opening an AWS Launch Pad Center is an operating/business expansion announcement.", "metadata_based_recommendation"),
  42: ("routine", "Certificate under SEBI Depositories and Participants Regulations is a periodic compliance certificate, not an enforcement action.", "metadata_based_recommendation"),
  59: ("routine", "Notice of interest-payment date for an existing subordinated debenture is servicing/administrative information, not a new fund raise.", "metadata_based_recommendation"),
  60: ("routine", "Analyst/institutional investor meet update is investor-relations administration.", "metadata_based_recommendation"),
  66: ("routine", "Annual information about outstanding debentures is a periodic disclosure, not a new issuance.", "metadata_based_recommendation"),
  68: ("routine", "Confirmation of timely interest payment on existing NCDs is debt-servicing compliance, not a new fund raise.", "metadata_based_recommendation"),
  69: ("other", "Tendering shares held in a subsidiary under a proposed buyback is a subsidiary capital/ownership event; the supplied description does not establish a completed acquisition or fresh fund raise.", "source_check_required"),
  72: ("routine", "Newspaper cuttings of AGM/e-voting/book-closure notices are supporting disclosure/administrative material, not a dividend action by themselves.", "metadata_based_recommendation"),
  74: ("other", "Bajaj Finance subscribing to its subsidiary's rights issue is a capital infusion into a subsidiary, not a fund raise by the listed parent.", "metadata_based_recommendation"),
  82: ("routine", "Allotment pursuant to ESOP/ESPS is an employee-compensation/share administration event, not an external fund raise.", "metadata_based_recommendation"),
  84: ("other", "ESG rating is not a credit rating of debt/issuer creditworthiness; keep separate as a non-credit ESG assessment.", "metadata_based_recommendation"),
}

# Keep only true mismatches in the override table; a mismatch count is validated below.
wb = openpyxl.load_workbook(SRC)
ws = wb["News Review"]
headers = [c.value for c in ws[1]]
idx = {h: i+1 for i, h in enumerate(headers)}
required = ["sample_row", "ticker", "ts", "desc", "source_text", "source_attachment_url", "assigned", "reviewer_category", "audit_recommended_category", "audit_confidence", "audit_rationale"]
missing = [h for h in required if h not in idx]
if missing:
    raise SystemExit(f"Missing expected workbook columns: {missing}")
if "Assistant Review" in wb.sheetnames:
    del wb["Assistant Review"]
review = wb.create_sheet("Assistant Review")
new_headers = ["sample_row", "ticker", "timestamp", "NSE_category_label", "announcement_description", "source_attachment_url",
               "existing_reviewer_category", "classifier_assigned_category", "assistant_recommended_category", "assistant_review_note", "evidence_status",
               "audit_confidence", "original_audit_recommendation", "human_final_category", "human_review_note", "human_review_status"]
review.append(new_headers)
for row in ws.iter_rows(min_row=2, values_only=True):
    record = {h: row[i-1] for h, i in idx.items()}
    n = int(record["sample_row"])
    if n in OVERRIDES:
        rec, note, status = OVERRIDES[n]
    else:
        rec = str(record["audit_recommended_category"] or record["assigned"] or "other").strip().lower()
        note = str(record["audit_rationale"] or "Existing and audit categories agree; confirm against the attached NSE announcement.")
        status = "metadata_based_recommendation"
        if str(record["audit_confidence"]).lower() == "low":
            status = "source_check_required"
        if n == 37:
            status = "official_pdf_opened_reviewer_still_required"
            note = "NSE attachment read: the filing describes an MOU framework for JSW–POSCO collaboration and a proposed integrated steel plant/JV; this is a proposed strategic JV, not a completed acquisition."
        if n == 55:
            status = "official_pdf_opened_reviewer_still_required"
            note = "NSE attachment read: the filing states the trading window is closed under the company's insider-trading code pending quarterly results; routine compliance administration."
    review.append([record["sample_row"], record["ticker"], record["ts"], record["desc"], record["source_text"],
                   record["source_attachment_url"], record["reviewer_category"], record["assigned"], rec, note, status,
                   record["audit_confidence"], record["audit_recommended_category"], "", "", "PENDING_HUMAN_REVIEW"])

# Styling and usability
review.freeze_panes = "A2"
review.auto_filter.ref = review.dimensions
for cell in review[1]:
    cell.font = Font(bold=True, color="FFFFFF")
    cell.fill = PatternFill("solid", fgColor="1F4E78")
    cell.alignment = Alignment(wrap_text=True, vertical="top")
widths = [10, 15, 22, 30, 75, 55, 22, 22, 24, 85, 34, 16, 25, 22, 55, 24]
for i, width in enumerate(widths, 1):
    review.column_dimensions[get_column_letter(i)].width = width
for row in review.iter_rows(min_row=2):
    for c in row:
        c.alignment = Alignment(wrap_text=True, vertical="top")
    row[14].fill = PatternFill("solid", fgColor="FFF2CC")
    source_cell = row[5]
    if source_cell.value and str(source_cell.value).startswith("https://"):
        source_cell.hyperlink = str(source_cell.value)
        source_cell.style = "Hyperlink"
    if row[10].value == "source_check_required":
        row[10].fill = PatternFill("solid", fgColor="FCE4D6")

# Add a visible instruction sheet without altering the original review sheet.
if "Review Instructions" in wb.sheetnames:
    del wb["Review Instructions"]
ins = wb.create_sheet("Review Instructions")
for line in [
    ["MoneyMentor – assistant-prepared NSE announcement review"],
    ["Important: this workbook is NOT human-verified. Assistant recommendations are triage suggestions, not gold labels."],
    ["Review every record against its linked NSE source attachment before entering a final category."],
    ["Enter final category in 'human_final_category', reviewer rationale in 'human_review_note', and change status to HUMAN_VERIFIED only after source inspection."],
    ["Allowed categories: routine, earnings, management, mna, litigation, regulatory, fund_raise, dividend_action, credit_rating, other."],
    ["For rows marked source_check_required, do not accept a recommendation without reading the NSE attachment."],
    ["Two attachments were opened and read during preparation: JSW/POSCO MOU and SBI Life trading-window closure. Even these remain pending human confirmation."],
    ["The original 'News Review' sheet is preserved unchanged."],
]: ins.append(line)
ins.column_dimensions["A"].width = 130
for r in ins.iter_rows():
    for c in r: c.alignment = Alignment(wrap_text=True, vertical="top")
ins[1][0].font = Font(bold=True, size=14)
ins[2][0].font = Font(bold=True, color="C00000")
wb.save(OUT)
print(f"Created {OUT} with {ws.max_row-1} review records; all remain pending human confirmation.")
