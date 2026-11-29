"""Build editable dissertation and presentation drafts from the project evidence.

Requires optional submission packages: python-docx and python-pptx.
Run: python tools/build_submission_documents.py
"""
from __future__ import annotations
import os
from pathlib import Path
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from pptx import Presentation
from pptx.util import Inches as PInches, Pt as PPt
from pptx.dml.color import RGBColor as PRGB
from pptx.enum.text import PP_ALIGN
from pptx.enum.shapes import MSO_SHAPE
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "submission"
OUT.mkdir(exist_ok=True)

# ---------- DOCX helpers ----------
def shade(cell, fill):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement('w:shd'); shd.set(qn('w:fill'), fill); tcPr.append(shd)

def set_cell_text(cell, text, bold=False, color=None, size=9):
    cell.text = ""
    p = cell.paragraphs[0]
    r = p.add_run(str(text)); r.bold = bold; r.font.size = Pt(size)
    if color: r.font.color.rgb = RGBColor(*color)
    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER

def add_table(doc, headers, rows, widths=None):
    t = doc.add_table(rows=1, cols=len(headers)); t.alignment = WD_TABLE_ALIGNMENT.CENTER; t.style = 'Table Grid'
    for i,h in enumerate(headers):
        set_cell_text(t.rows[0].cells[i], h, True, (255,255,255), 9); shade(t.rows[0].cells[i], '17365D')
    for row in rows:
        cells=t.add_row().cells
        for i,v in enumerate(row): set_cell_text(cells[i], v, False, None, 8.5)
    if widths:
        for row in t.rows:
            for i,w in enumerate(widths): row.cells[i].width=Inches(w)
    doc.add_paragraph()
    return t

def add_bullets(doc, items):
    for item in items:
        p=doc.add_paragraph(style='List Bullet'); p.add_run(item)

def add_numbered(doc, items):
    for item in items:
        p=doc.add_paragraph(style='List Number'); p.add_run(item)

def add_code(doc, text):
    p=doc.add_paragraph(); p.paragraph_format.left_indent=Inches(.25)
    r=p.add_run(text); r.font.name='Consolas'; r.font.size=Pt(9); r.font.color.rgb=RGBColor(40,60,80)

def add_field(paragraph, instruction):
    run = paragraph.add_run()
    fldChar1 = OxmlElement('w:fldChar'); fldChar1.set(qn('w:fldCharType'), 'begin')
    instrText = OxmlElement('w:instrText'); instrText.set(qn('xml:space'), 'preserve'); instrText.text = instruction
    fldChar2 = OxmlElement('w:fldChar'); fldChar2.set(qn('w:fldCharType'), 'end')
    run._r.append(fldChar1); run._r.append(instrText); run._r.append(fldChar2)

def build_docx():
    d=Document()
    sec=d.sections[0]; sec.top_margin=Inches(.75); sec.bottom_margin=Inches(.75); sec.left_margin=Inches(1); sec.right_margin=Inches(.8)
    styles=d.styles
    styles['Normal'].font.name='Times New Roman'; styles['Normal'].font.size=Pt(11)
    styles['Normal'].paragraph_format.space_after=Pt(6)
    for nm,size,color in [('Title',22,(23,54,93)),('Heading 1',16,(23,54,93)),('Heading 2',13,(31,78,121)),('Heading 3',11,(31,78,121))]:
        st=styles[nm]; st.font.name='Times New Roman'; st.font.size=Pt(size); st.font.bold=True; st.font.color.rgb=RGBColor(*color)
    # header/footer
    header=sec.header.paragraphs[0]; header.text='MONEYMENTOR | MCA MAJOR PROJECT'; header.alignment=WD_ALIGN_PARAGRAPH.RIGHT
    for r in header.runs: r.font.size=Pt(8); r.font.color.rgb=RGBColor(100,100,100)
    footer=sec.footer.paragraphs[0]; footer.alignment=WD_ALIGN_PARAGRAPH.CENTER; footer.add_run('MoneyMentor — Draft for academic review | Page '); add_field(footer,'PAGE')

    p=d.add_paragraph(); p.alignment=WD_ALIGN_PARAGRAPH.CENTER; p.paragraph_format.space_before=Pt(70)
    r=p.add_run('MONEYMENTOR'); r.bold=True; r.font.size=Pt(28); r.font.color.rgb=RGBColor(23,54,93)
    p=d.add_paragraph(); p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    r=p.add_run('MULTI-HORIZON STOCK RISK PREDICTION AND VOLATILITY SHOCK TRANSMISSION ANALYSIS FOR INDIAN LISTED COMPANIES'); r.bold=True; r.font.size=Pt(17)
    p=d.add_paragraph(); p.alignment=WD_ALIGN_PARAGRAPH.CENTER; p.paragraph_format.space_before=Pt(25)
    p.add_run('A project report submitted in partial fulfilment of the requirements for the degree of\nMASTER OF COMPUTER APPLICATIONS').bold=True
    p=d.add_paragraph(); p.alignment=WD_ALIGN_PARAGRAPH.CENTER; p.paragraph_format.space_before=Pt(25)
    p.add_run('Submitted by\n[STUDENT NAME]\n[USN / REGISTER NUMBER]\n\nUnder the guidance of\n[GUIDE NAME]\n[DESIGNATION]').bold=True
    p=d.add_paragraph(); p.alignment=WD_ALIGN_PARAGRAPH.CENTER; p.paragraph_format.space_before=Pt(35)
    p.add_run('PES UNIVERSITY\n[DEPARTMENT / SCHOOL]\nBENGALURU\n2026–2027').bold=True
    d.add_page_break()

    d.add_heading('DECLARATION',1)
    d.add_paragraph('I hereby declare that the project report entitled “MoneyMentor: Multi-Horizon Stock Risk Prediction and Volatility Shock Transmission Analysis for Indian Listed Companies” is a record of work carried out by me under the guidance of [GUIDE NAME]. The work has been prepared for academic evaluation and has not been submitted elsewhere for an award of a degree, diploma or certificate. All external sources and prior research used in this report are acknowledged in the references.')
    d.add_paragraph('\nPlace: Bengaluru\nDate: [DATE]\n\nSignature of Student: ____________________')
    d.add_heading('CERTIFICATE',1)
    d.add_paragraph('This is to certify that the project report entitled “MoneyMentor: Multi-Horizon Stock Risk Prediction and Volatility Shock Transmission Analysis for Indian Listed Companies” is a bonafide work carried out by [STUDENT NAME], [USN], in partial fulfilment of the requirements for the award of the Master of Computer Applications degree at PES University, under my supervision.')
    d.add_paragraph('\nGuide Signature: ____________________     Head of Department: ____________________')
    d.add_heading('ACKNOWLEDGEMENT',1)
    d.add_paragraph('[Write a genuine acknowledgement thanking your project guide, department, university, family and any data or infrastructure providers. Personalize this section before submission.]')
    d.add_heading('ABSTRACT',1)
    d.add_paragraph('MoneyMentor is a research-oriented financial risk analysis system designed for a fixed universe of the 50 Nifty 50 constituents used at the time of the study. The system combines multi-horizon realized-volatility forecasting, extreme-event probability estimation, company-level descriptive risk indicators, NSE corporate-announcement features, and rolling stock- and sector-level volatility connectedness. It provides a Streamlit dashboard with forecasts, uncertainty intervals, explanatory drivers, connectedness visualizations and rule-based early-warning flags.')
    d.add_paragraph('Daily OHLCV observations are processed to construct 20-, 63- and 126-trading-day realized-volatility targets. Expanding-window walk-forward evaluation with purged training windows is used to reduce temporal leakage. Model A uses market-level and historical volatility features; Model B adds company-level price and volume features; Model C adds NSE announcement-derived features. The experiments show that the log-HAR Model A improves QLIKE relative to persistence at the 20- and 63-day horizons in the pooled main evaluation, while the 126-day confidence interval includes zero. Company-level features provide a statistically supported AUC gain for the 20-day extreme-event task only. News features did not demonstrate predictive improvement over Model B and are therefore gated off in live forecasts.')
    d.add_paragraph('Rolling generalized forecast-error variance decompositions are used to estimate volatility connectedness. Connectedness is higher in stressed market-volatility regimes than in calm regimes at both sector and stock levels. The composite vulnerability score is retained as a descriptive indicator only because the original circuit-frequency source and complete pledge provenance are not available and future-outcome validation has not yet elapsed. The system is intended for academic risk monitoring and is not an investment recommendation or trading system.')
    d.add_paragraph('Keywords: financial risk, realized volatility, HAR, logistic regression, extreme events, NSE announcements, Diebold–Yilmaz connectedness, Nifty 50, early warning.')
    d.add_heading('TABLE OF CONTENTS',1)
    d.add_paragraph('Update the Table of Contents in Microsoft Word: References → Table of Contents → Automatic Table. The headings below use Word heading styles.')
    d.add_page_break()

    d.add_heading('CHAPTER 1 — INTRODUCTION',1)
    d.add_heading('1.1 Background',2)
    d.add_paragraph('Equity markets are exposed to changing levels of uncertainty. Volatility can rise during macroeconomic shocks, company announcements, changes in liquidity and market-wide stress. A risk-monitoring system should therefore do more than report a recent price movement: it should estimate future volatility over multiple horizons, estimate the likelihood of unusually large movements, and examine whether volatility shocks are statistically connected across companies and sectors.')
    d.add_paragraph('Indian listed companies operate within a market structure that includes exchange disclosures, derivatives-market restrictions, promoter share pledging and corporate actions. These sources can provide context for company risk, but they have different coverage and time-series properties. For example, a single promoter-pledge snapshot cannot be used as a historical predictor without introducing look-ahead bias. Similarly, a sparse ban-list history must not be interpreted as complete absence of exposure outside its covered dates.')
    d.add_heading('1.2 Problem statement',2)
    d.add_paragraph('Many stock dashboards display price charts and individual indicators but do not integrate multi-horizon volatility forecasts, extreme-event probabilities and network-based volatility connectedness in a single research workflow. A further challenge is ensuring that the reported model performance is based on time-ordered evaluation rather than random splits that can leak future information. The project addresses this problem by implementing a leakage-aware research pipeline and a dashboard that presents forecasts and shock-connectedness indicators with explicit limitations.')
    d.add_heading('1.3 Objectives',2)
    add_numbered(d,[
        'Construct a repeatable data pipeline for daily market prices and selected NSE corporate information for the study universe.',
        'Forecast future realized volatility at 20-, 63- and 126-trading-day horizons.',
        'Estimate the probability of at least one extreme daily return within each forecast horizon.',
        'Compare market-only, company-risk and news-augmented feature sets using time-ordered evaluation.',
        'Measure rolling volatility connectedness at stock and sector levels using generalized forecast-error variance decompositions.',
        'Provide interpretable screening indicators and visualizations through a Streamlit dashboard.',
        'Document data limitations and avoid predictive claims unsupported by the available evidence.'
    ])
    d.add_heading('1.4 Scope',2)
    d.add_paragraph('The study uses a fixed universe of the 50 current Nifty 50 constituents at the time of the study and analyses their available historical observations retrospectively. Historical index membership is not reconstructed. This creates survivorship bias; results describe the current-constituent universe and not the exact historical Nifty 50 composition. The system does not forecast price direction, issue buy/sell signals, execute trades or provide personalized investment advice.')
    d.add_heading('1.5 Contributions',2)
    add_bullets(d,['A multi-horizon risk workflow combining realized-volatility forecasts and extreme-event probabilities.','A comparison of market-only, company-feature and news-augmented models under expanding walk-forward evaluation.','Rolling stock-level and sector-level volatility connectedness analysis.','A dashboard that distinguishes forecasts, descriptive indicators and screening warnings.','Explicit data-quality, freshness, provenance and research-readiness checks.'])

    d.add_heading('CHAPTER 2 — LITERATURE REVIEW',1)
    d.add_heading('2.1 Conditional volatility models',2)
    d.add_paragraph('Engle introduced autoregressive conditional heteroskedasticity (ARCH) to model time-varying conditional variance [1]. Bollerslev generalized this framework through GARCH, allowing lagged conditional variances to enter the variance equation [2]. These models established volatility clustering as an important feature of financial time series. The present project uses historical realized-volatility features and a HAR-style regression rather than fitting a GARCH model in its final forecasting pipeline.')
    d.add_heading('2.2 Heterogeneous autoregressive realized volatility',2)
    d.add_paragraph('Corsi proposed the HAR-RV model, which combines realized-volatility components over different horizons to approximate long-memory behaviour with a parsimonious linear structure [3]. The MoneyMentor market-only Model A follows this multi-scale intuition by using realized volatility over 5, 21, 63, 126 and 252 sessions, along with market and return features, in a log-linear regression. The implementation also compares a random-forest regressor and simple persistence, expanding-mean and EWMA baselines.')
    d.add_heading('2.3 Volatility spillovers and connectedness',2)
    d.add_paragraph('Diebold and Yilmaz developed measures of return and volatility spillovers using forecast-error variance decompositions and applied them to global equity markets [4]. Their later work formalized total and directional spillovers and the relationship between variance decompositions and directed weighted networks [5,7]. Pesaran and Shin introduced generalized impulse-response analysis that is invariant to variable ordering and can be used to construct generalized variance decompositions [6]. MoneyMentor uses generalized FEVD to calculate total, directional and net connectedness over rolling windows. These measures indicate statistical connectedness and should not be interpreted as proof of structural causality.')
    d.add_heading('2.4 Machine learning and probabilistic evaluation',2)
    d.add_paragraph('Random forests provide a flexible ensemble of decision trees and can capture nonlinear feature interactions [8]. Logistic regression provides a transparent probabilistic classifier. Because event forecasts are probabilities, evaluation should consider both ranking and calibration. Proper scoring rules provide principled measures of probabilistic forecast quality; Brier score is one such score for binary events [9]. The project therefore reports ROC-AUC, PR-AUC, Brier score and expected calibration error for event predictions, alongside QLIKE, MAE and RMSE for volatility forecasts.')
    d.add_heading('2.5 Research gap and project position',2)
    d.add_paragraph('The project focuses on integrating several complementary views of risk in an Indian listed-company setting: multi-horizon volatility, extreme-event probability, announcement-derived features and rolling stock/sector connectedness. The contribution is primarily an applied system and evaluation workflow, not a claim that a new statistical estimator has been invented. News features are retained as an experimental comparison; the available results do not support their use in the live forecasting models.')

    d.add_heading('CHAPTER 3 — SYSTEM ANALYSIS AND REQUIREMENTS',1)
    d.add_heading('3.1 Functional requirements',2)
    add_bullets(d,['Load and update daily OHLCV observations for the fixed 50-stock universe.','Generate aligned price, return, volatility and company-feature datasets.','Train and evaluate 20-, 63- and 126-session volatility and extreme-event models.','Compute rolling sector and stock connectedness outputs.','Load current forecasts, explanations, warning flags and data-quality status into the dashboard.','Display source limitations and freshness warnings.'])
    d.add_heading('3.2 Non-functional requirements',2)
    add_bullets(d,['Reproducibility through fixed random seeds and saved intermediate outputs.','Temporal integrity: feature values must be available at the forecast origin; training targets must be purged before each test period.','Resilience: failed downloads must not overwrite valid existing files.','Transparency: the dashboard must distinguish descriptive indicators from validated forecasts.','Maintainability: pipeline, models, dashboard and tools are separated into modules.'])
    d.add_heading('3.3 Development environment',2)
    d.add_paragraph('The application is implemented in Python. The project uses pandas and NumPy for data processing, scikit-learn for regression and classification models, Matplotlib/NetworkX for analysis visualizations, and Streamlit for the dashboard. Exact package versions are listed in requirements.txt. The application is designed to run on Windows using the supplied launcher and scripts.')

    d.add_heading('CHAPTER 4 — SYSTEM ARCHITECTURE AND DESIGN',1)
    d.add_paragraph('The system is organized into five layers: data ingestion, preprocessing and feature engineering, predictive modelling, connectedness and risk analytics, and dashboard/automation. Raw price and announcement files are retained separately from processed datasets. Forecast and analysis outputs are written to results/ as CSV or JSON artifacts. The dashboard reads these artifacts and reports data freshness and consistency.')
    add_table(d,['Layer','Main components','Output'],[
        ('Data ingestion','Yahoo Finance OHLCV updater; NSE announcement fetcher; F&O ban-list updater; CF-SAST pledge snapshot','Raw dated source files'),
        ('Preprocessing','Trading calendar alignment; log returns; missing-session handling; event-day masks; news timing','prices_wide.csv; news_daily_features.csv'),
        ('Prediction','HAR/Random Forest volatility; Logistic Regression/Random Forest event models','Walk-forward predictions and current forecasts'),
        ('Risk analytics','Vulnerability score artifact; rolling generalized FEVD; early-warning rules','Connectedness tables, risk indicators, flags'),
        ('Presentation/operations','Streamlit dashboard; daily job; scheduler; validation tools','Interactive risk dashboard and logs')])
    d.add_heading('4.1 Data flow',2)
    add_numbered(d,['Download and retain source files.','Validate raw files and update the processed price panel.','Compute return series and time-safe features.','Build forecast panels and fit models using expanding-window training.','Compute rolling connectedness from range-based volatility series.','Generate as-of forecasts, intervals, explanatory contributions and warning flags.','Run consistency and data-quality checks before exposing outputs in the dashboard.'])
    d.add_heading('4.2 Dashboard modules',2)
    add_bullets(d,['Overview: early-warning screen and stock-level risk summary.','Stock detail: realized volatility, forecast horizons, event probabilities and model drivers.','Shock transmission: total connectedness, net transmitters/receivers and network views.','News: NSE announcement counts, categories and novelty; no sentiment is implemented.','Data and methods: model selection, freshness, consistency and limitation notes.'])

    d.add_heading('CHAPTER 5 — METHODOLOGY',1)
    d.add_heading('5.1 Research universe and data',2)
    d.add_paragraph('The universe contains 50 current Nifty 50 constituents. Daily OHLCV data are collected from Yahoo Finance through the project updater. The sector mapping is stored in data/reference/nifty50_constituents.csv. The analysis uses data through 04-Nov-2026 in the packaged run. NSE corporate announcements are stored as raw JSON and transformed into daily announcement features. The supplied F&O ban-list history covers 01-Jan-2019 to 04-Nov-2026 but is sparse. The promoter-pledge file is a single CF-SAST snapshot dated 19-Sep-2026.')
    d.add_heading('5.2 Returns and volatility target',2)
    d.add_paragraph('For stock i on trading session t, the continuously compounded return is:')
    add_code(d,'r(i,t) = ln(P(i,t) / P(i,t-1))')
    d.add_paragraph('For horizon h ∈ {20, 63, 126}, future annualized realized volatility is defined as:')
    add_code(d,'RV_fut(i,t,h) = 100 × sqrt(252 × (1/h) × Σ[j=1..h] r(i,t+j)^2)')
    d.add_paragraph('The target uses future observations only as the dependent variable. Predictors are computed using information available through t. Weekend observations are excluded. Returns across isolated missing observations use the last observed close subject to the configured gap limit. Suspect corporate-action/vendor discontinuity returns are masked from ordinary return-based targets and connectedness.')
    d.add_heading('5.3 Extreme-event target',2)
    d.add_paragraph('An extreme event is recorded when at least one absolute daily return during the next h sessions exceeds three times the stock-specific trailing 252-session return standard deviation known at t:')
    add_code(d,'Y_event(i,t,h) = 1{ max[j=1..h] |r(i,t+j)| > 3 × σ(i,t,252) }')
    d.add_paragraph('The target event rate increases with the horizon (approximately 0.211, 0.485 and 0.702 for 20, 63 and 126 sessions in the refreshed main evaluation). The high 126-session event rate means calibration and threshold interpretation require caution.')
    d.add_heading('5.4 Feature sets and models',2)
    add_table(d,['Model','Features','Estimators'],[
        ('Persistence / historical mean / EWMA','Trailing volatility baselines','No learned estimator'),
        ('Model A — market-only','Log realized volatility at 5/21/63/126/252 sessions; market 21-session volatility; count of >5% moves over 63 sessions; 21-session return','Log-HAR OLS with Duan smearing; Random Forest regressor'),
        ('Model B — market + company risk','Model A plus drawdown from 252-session high, volume surge, 21-session intraday range, 126-session beta and idiosyncratic variance share','Log-HAR OLS; Random Forest regressor; Logistic Regression; Random Forest classifier'),
        ('Model C — plus news','Model B plus announcement-category counts, intensity and novelty features','Evaluated experimentally; live gate remains closed')])
    d.add_paragraph('Promoter pledge and F&O ban-list values are not used as historical predictors because pledge is a single snapshot and F&O coverage is sparse. The descriptive vulnerability score is not an input to the forecasting models.')
    d.add_heading('5.5 Walk-forward validation and leakage control',2)
    d.add_paragraph('Forecast observations are sampled every five trading sessions. Models are refitted once per calendar year using an expanding training window. For each test year, training observations are retained only if their entire h-session target window ends before the first test observation. This purging prevents overlap between training labels and the test period. Standardization for logistic regression is fitted on training data only. The main evaluation begins in 2020; the news-augmented evaluation begins in 2022 because news features require sufficient history.')
    d.add_heading('5.6 Evaluation metrics',2)
    add_bullets(d,['Volatility: MAE, RMSE and QLIKE (lower is better).','Extreme events: ROC-AUC and PR-AUC (higher is better), Brier score and ECE (lower is better).','Uncertainty: circular block bootstrap confidence intervals over test dates for paired model-loss differences. A performance improvement is considered supported only when the 95% interval excludes zero.'])
    d.add_heading('5.7 Shock transmission methodology',2)
    d.add_paragraph('Daily Parkinson range-based log volatility is calculated from high and low prices. A rolling window of 250 sessions is used. Sector-level analysis aggregates stock volatility by sector and estimates an OLS VAR(2). Stock-level analysis estimates a regularized ridge VAR(1), which is treated as exploratory because the number of series is large relative to the rolling sample size. Generalized FEVD is computed over a 10-session forecast horizon using the Pesaran–Shin ordering-invariant approach. Total, directional TO/FROM and net connectedness measures are derived from the normalized variance decomposition.')
    add_code(d,'Total connectedness = 100 × (sum of off-diagonal normalized FEVD shares) / N')
    add_code(d,'Net transmission_i = TO_i − FROM_i')
    d.add_paragraph('The resulting network is a statistical representation of forecast-error variance shares. It does not establish causal transmission or structural contagion.')
    d.add_heading('5.8 Early-warning rules and explainability',2)
    d.add_paragraph('Five simple flags are used: rising volatility, unusual extreme-move activity, elevated event probability, deep drawdown and high transmission exposure. Low risk corresponds to zero or one flag, Elevated to two flags, and High to three or more flags. These are screening rules and are not calibrated probabilities of loss. Linear-model explanations are based on coefficient multiplied by standardized feature value for the leading drivers.')

    d.add_heading('CHAPTER 6 — IMPLEMENTATION',1)
    d.add_paragraph('The project is modular. Data updaters are located in src/data_pipeline and src/news. Predictive models are in src/prediction. Rolling connectedness and the descriptive vulnerability score are in src/analysis. The as-of pipeline writes current forecasts and metadata. The dashboard is implemented in app/dashboard.py and obtains data through src/dashboard/data_access.py. Automation scripts in src/automation run scheduled updates and write logs/status files.')
    d.add_heading('6.1 Reproducibility and verification',2)
    d.add_paragraph('The package includes a plain-Python automated test suite. The final consolidated package test run passed 35 tests with zero failures. Dashboard display checks passed 57 of 57 assertions for three representative stocks. The headless dashboard smoke check passed against a Streamlit stand-in; it is not a real browser test. The pipeline checker reported zero issues and the data-quality checker reported 50 stocks, no stale series and no detected price/volume anomalies in the supplied data through 04-Nov-2026.')
    d.add_heading('6.2 Research data controls',2)
    d.add_paragraph('The project preserves raw OHLCV files and masks suspect returns rather than fabricating adjusted prices. The pledge audit distinguishes source rows with valid promoter-share ratios, rows with an undefined denominator and companies absent from the supplied pledged-data export. Missing values are not to be interpreted as zero. A reusable vulnerability-score function now preserves missing component values as missing by default. The precomputed historical vulnerability score is not rebuilt because the original circuit-frequency source is absent.')

    d.add_heading('CHAPTER 7 — RESULTS AND DISCUSSION',1)
    d.add_heading('7.1 Volatility forecasting',2)
    add_table(d,['Model','20 sessions QLIKE','63 sessions QLIKE','126 sessions QLIKE'],[
        ('Persistence','0.412','0.344','0.197'),('Model A — HAR OLS','0.287','0.235','0.160'),('Model A — Random Forest','0.306','0.248','0.171'),('Model B — HAR OLS','0.304','0.260','0.175'),('Model B — Random Forest','0.307','0.251','0.170')])
    d.add_paragraph('Model A HAR OLS improves on persistence at the 20- and 63-session horizons in the pooled evaluation. The paired QLIKE differences are −0.125 (95% CI −0.159 to −0.095) at 20 sessions and −0.111 (−0.249 to −0.017) at 63 sessions. At 126 sessions the difference is −0.036 (−0.072 to +0.001), whose interval includes zero. The 63-session gain is sensitive to the 2020 market regime. Model B does not improve QLIKE over Model A at any horizon, and the random forest does not outperform the linear model in this experiment.')
    d.add_heading('7.2 Extreme-event prediction',2)
    add_table(d,['Model','20 sessions AUC','63 sessions AUC','126 sessions AUC'],[
        ('Base rate','0.474','0.433','0.375'),('Model A — Logistic Regression','0.624','0.647','0.681'),('Model A — Random Forest','0.586','0.589','0.616'),('Model B — Logistic Regression','0.650','0.651','0.685'),('Model B — Random Forest','0.591','0.579','0.598')])
    d.add_paragraph('Model A logistic regression ranks extreme events better than the base-rate benchmark at all three horizons. Adding company-risk features in Model B produces a statistically supported AUC improvement at 20 sessions only: +0.026 (95% CI +0.009 to +0.040). The 63- and 126-session AUC differences are not supported by their confidence intervals. Brier score does not improve significantly at any horizon. The high 126-session event rate of approximately 70.2% requires caution when interpreting probability calibration.')
    d.add_heading('7.3 News-augmented model',2)
    d.add_paragraph('The announcement dataset contains 61,677 deduplicated timestamped NSE corporate announcements for the 50-stock universe over 2019–2026. The tested features represent announcement counts, NSE categories, intensity and novelty; sentiment is not implemented. In the 2022–2026 matched-sample comparison, Model C did not demonstrate predictive improvement over Model B. It was statistically worse on five of six tasks and indistinguishable on one. The live model-selection gate is closed for all six tasks, so live forecasts use Model A or Model B. This is a valid negative experimental finding; it does not prove that all possible news representations are unhelpful.')
    d.add_paragraph('A 105-record sample has been matched to source announcement records and an independent assistant audit has been prepared. Twenty-two recommendations differ from the retained reviewer categories. However, no row is yet marked human_verified, so no manual classification accuracy, precision, recall or F1 is reported. These metrics must be added only after a person checks the original announcement sources.')
    d.add_heading('7.4 Shock transmission',2)
    add_table(d,['Level','Calm connectedness','Middle','Stressed connectedness'],[
        ('Sector','62.9%','64.3%','71.3%'),('Stock','64.2%','67.4%','75.1%')])
    d.add_paragraph('At the latest window ending 04-Nov-2026, the leading sector net transmitters are Oil Gas & Consumable Fuels (+58.7), Financial Services (+48.8), Healthcare (+19.6), Metals & Mining (+18.3), and Automobile and Auto Components (+14.0) percentage points. Leading stock transmitters are JIOFIN (+44.6), HDFCBANK (+32.8), ADANIPORTS (+26.9), NTPC (+23.1) and MARUTI (+19.7). These are window-specific statistical estimates, not stable investment rankings.')
    d.add_paragraph('The average cross-sectional Spearman correlation between predicted 20-session volatility and prior net transmission is 0.090 over 329 weekly dates (95% block-bootstrap interval 0.051 to 0.129). The association is positive on 75% of dates but small in magnitude. It should not be interpreted as causal evidence.')
    d.add_heading('7.5 Vulnerability score',2)
    d.add_paragraph('The dashboard retains a formula-based composite vulnerability score as a descriptive indicator. Its components are promoter-pledge percentage, F&O ban-list frequency and circuit-type move frequency. The score uses whole-sample normalization and has not been validated against future outcomes. Its original circuit-frequency source is absent. The September 2026 pledged-data export has 44 constituent rows: 43 saved promoter-share pledge values match the source percentage, one ICICIBANK promoter-share denominator is undefined because promoter holding is zero, and six constituents have no row in the export. These six are not treated as verified zero-pledge observations. The score is not used as a historical predictor.')
    d.add_heading('7.6 Price-data anomalies',2)
    d.add_paragraph('TMPV (14-Oct-2025) and ADANIENT (03-Jun-2015) have documented corporate-action price-basis changes. TRENT had a mixed vendor adjustment basis across 31-Dec-2025 / 01-Jan-2026. The project normalizes all pre-01-Jan-2026 TRENT OHLC prices by 1/1.5 and volume by 1.5, using the official 1:2 bonus adjustment factor and an independent adjusted-history cross-check. The original vendor file is backed up and the TRENT event-day return is no longer masked. The daily NSE bhavcopy was not downloaded in this build, so the correction is not claimed as a daily-file primary-source match.')

    d.add_heading('CHAPTER 8 — CONCLUSION AND FUTURE SCOPE',1)
    d.add_heading('8.1 Conclusion',2)
    d.add_paragraph('MoneyMentor integrates multi-horizon volatility forecasting, extreme-event probability estimation, rolling volatility connectedness and an interactive dashboard for a fixed universe of current Nifty 50 constituents. The main experiments support the use of a log-HAR market-only model for 20-session volatility and provide evidence of useful event ranking, with a modest company-feature gain at the 20-session event horizon. News-derived features did not improve the tested models and are therefore not used in live forecasts. Connectedness rises in stressed volatility regimes at both sector and stock levels. The composite vulnerability score remains descriptive because its source provenance and prospective predictive validation are incomplete.')
    d.add_heading('8.2 Limitations',2)
    add_bullets(d,['Fixed-universe retrospective design creates survivorship bias because historical Nifty 50 membership is not reconstructed.','The promoter pledge input is a single snapshot; the F&O ban history is sparse; the original circuit-frequency source is not present.','The 105-record news sample still requires human confirmation; no manual classification metrics are claimed.','Prospective vulnerability outcomes require future price observations after 04-Nov-2026; the supplied package contains no completed future windows.','TRENT mixed-basis correction is applied and backed up; daily NSE bhavcopy was not downloaded in this build.','Real browser testing, live downloads and unattended Windows scheduling require execution on the target Windows machine.','Connectedness estimates describe statistical forecast-error variance shares and do not establish causal transmission.'])
    d.add_heading('8.3 Future scope',2)
    add_bullets(d,['Create a point-in-time constituent universe if a future study requires historical index-representative inference.','Collect a reproducible historical circuit-filter/price-band dataset and a time series of pledge disclosures.','Complete the human-reviewed news sample and evaluate richer, pre-specified text features in a separate holdout design.','Conduct multi-date prospective vulnerability validation after future windows have elapsed.','Validate all suspect historical price observations against official exchange bhavcopies and corporate-action files.','Evaluate additional calibration and decision-utility methods, while preserving strict temporal validation.'])
    d.add_heading('REFERENCES',1)
    refs=[
        '[1] R. F. Engle, “Autoregressive Conditional Heteroscedasticity with Estimates of the Variance of United Kingdom Inflation,” Econometrica, vol. 50, no. 4, pp. 987–1007, 1982, doi: 10.2307/1912773.',
        '[2] T. Bollerslev, “Generalized autoregressive conditional heteroskedasticity,” Journal of Econometrics, vol. 31, no. 3, pp. 307–327, 1986, doi: 10.1016/0304-4076(86)90063-1.',
        '[3] F. Corsi, “A Simple Approximate Long-Memory Model of Realized Volatility,” Journal of Financial Econometrics, vol. 7, no. 2, pp. 174–196, 2009, doi: 10.1093/jjfinec/nbp001.',
        '[4] F. X. Diebold and K. Yilmaz, “Measuring Financial Asset Return and Volatility Spillovers, with Application to Global Equity Markets,” The Economic Journal, vol. 119, no. 534, pp. 158–171, 2009, doi: 10.1111/j.1468-0297.2008.02208.x.',
        '[5] F. X. Diebold and K. Yilmaz, “Better to Give than to Receive: Predictive Directional Measurement of Volatility Spillovers,” International Journal of Forecasting, vol. 28, no. 1, pp. 57–66, 2012, doi: 10.1016/j.ijforecast.2011.02.006.',
        '[6] M. H. Pesaran and Y. Shin, “Generalized impulse response analysis in linear multivariate models,” Economics Letters, vol. 58, no. 1, pp. 17–29, 1998, doi: 10.1016/S0165-1765(97)00214-0.',
        '[7] F. X. Diebold and K. Yilmaz, “On the Network Topology of Variance Decompositions: Measuring the Connectedness of Financial Firms,” Journal of Econometrics, vol. 182, no. 1, pp. 119–134, 2014, doi: 10.1016/j.jeconom.2014.04.012.',
        '[8] L. Breiman, “Random Forests,” Machine Learning, vol. 45, pp. 5–32, 2001, doi: 10.1023/A:1010933404324.',
        '[9] T. Gneiting and A. E. Raftery, “Strictly Proper Scoring Rules, Prediction, and Estimation,” Journal of the American Statistical Association, vol. 102, no. 477, pp. 359–378, 2007, doi: 10.1198/016214506000001437.',
        '[10] National Stock Exchange of India, “Corporate Filings — Pledged Data,” https://www.nseindia.com/companies-listing/corporate-filings-pledged-data (accessed 05-Nov-2026).',
        '[11] EquityPandit, “Trent Historical Data,” https://www.equitypandit.com/historical-data/trent (accessed 05-Nov-2026). Independent adjusted-series cross-check for the TRENT price-basis normalization.'
    ]
    for ref in refs: d.add_paragraph(ref)
    d.add_heading('APPENDIX A — REPRODUCIBILITY COMMANDS',1)
    add_code(d,'python -m pip install -r requirements.txt\npython tests/run_tests.py\npython tests/dashboard_display_check.py\npython tools/check_pipeline.py\npython tools/data_quality_check.py\npython tools/audit_vulnerability_inputs.py\npython start.py --no-scheduler')
    d.add_heading('APPENDIX B — ITEMS TO COMPLETE BEFORE SUBMISSION',1)
    add_bullets(d,['Replace all bracketed student/guide/department placeholders.','Apply the current PES University dissertation template, page numbering, certificate and declaration format.','Insert real dashboard screenshots captured from a Windows browser session.','Complete human review of the 105 announcement sample before reporting classification metrics.','Do not report predictive validity for the vulnerability score until sourced future outcomes are available.','If required by the supervisor, append official NSE CM-UDiFF bhavcopy for TRENT 31-Dec-2025 and 01-Jan-2026; the implemented correction is documented and the source backup is retained.','Check every citation and verify indexing requirements through the university library/Scopus access.','Proofread, run similarity checking according to university rules, and obtain guide approval.'])
    d.add_paragraph('\nDRAFT STATUS: This document is an editable, evidence-based first draft generated from the supplied project package. It is not a signed university certificate or a submission-ready final report until the candidate completes the items above.')
    out=OUT/'MoneyMentor_Dissertation_Draft.docx'; d.save(out); return out

# ---------- PPT helpers ----------
NAVY=PRGB(23,54,93); BLUE=PRGB(31,78,121); TEAL=PRGB(0,128,128); LIGHT=PRGB(238,243,248); DARK=PRGB(35,45,55); GREY=PRGB(100,110,120)

def add_text(slide, x,y,w,h, text, size=18, color=DARK, bold=False, align=None):
    box=slide.shapes.add_textbox(PInches(x),PInches(y),PInches(w),PInches(h)); tf=box.text_frame; tf.word_wrap=True
    tf.margin_left=PInches(.06); tf.margin_right=PInches(.06); tf.margin_top=PInches(.04); tf.margin_bottom=PInches(.02)
    p=tf.paragraphs[0]; p.text=text; p.font.size=PPt(size); p.font.bold=bold; p.font.color.rgb=color
    if align is not None: p.alignment=align
    return box

def add_bullet_box(slide, items, x=.8,y=1.45,w=11.6,h=5.3, size=21):
    box=slide.shapes.add_textbox(PInches(x),PInches(y),PInches(w),PInches(h)); tf=box.text_frame; tf.word_wrap=True
    tf.margin_left=PInches(.1); tf.margin_right=PInches(.1)
    for i,item in enumerate(items):
        p=tf.paragraphs[0] if i==0 else tf.add_paragraph(); p.text=item; p.level=0; p.font.size=PPt(size); p.font.color.rgb=DARK; p.space_after=PPt(12)
        p.text='•  '+item
    return box

def add_slide(prs, title, subtitle=None):
    slide=prs.slides.add_slide(prs.slide_layouts[6])
    bg=slide.background.fill; bg.solid(); bg.fore_color.rgb=PRGB(255,255,255)
    band=slide.shapes.add_shape(MSO_SHAPE.RECTANGLE,0,0,prs.slide_width,PInches(.78)); band.fill.solid(); band.fill.fore_color.rgb=NAVY; band.line.fill.background()
    add_text(slide,.55,.12,12.2,.5,title,25,PRGB(255,255,255),True)
    if subtitle: add_text(slide,.75,.92,11.8,.38,subtitle,12,GREY,False)
    add_text(slide,.5,7.12,12.2,.2,'MoneyMentor | MCA Major Project | Draft for review',9,GREY,False,PP_ALIGN.CENTER)
    return slide

def build_pptx():
    prs=Presentation(); prs.slide_width=PInches(13.333); prs.slide_height=PInches(7.5)
    # cover
    s=prs.slides.add_slide(prs.slide_layouts[6]); s.background.fill.solid(); s.background.fill.fore_color.rgb=NAVY
    add_text(s,.9,1.3,11.5,1.2,'MONEYMENTOR',34,PRGB(255,255,255),True,PP_ALIGN.CENTER)
    add_text(s,1.0,2.55,11.3,1.45,'Multi-Horizon Stock Risk Prediction and\nVolatility Shock Transmission Analysis',25,PRGB(255,255,255),True,PP_ALIGN.CENTER)
    add_text(s,2.0,4.55,9.3,1.0,'Nifty 50 | 20-, 63- and 126-session risk horizons\n[Student Name] · [USN] · [Guide Name] · PES University',16,PRGB(220,230,240),False,PP_ALIGN.CENTER)
    add_text(s,.5,7.12,12.2,.2,'MCA Major Project | 2026–2027 | Draft',9,PRGB(210,220,230),False,PP_ALIGN.CENTER)
    s=add_slide(prs,'1. Problem Context','Why an integrated risk-monitoring system is useful')
    add_bullet_box(s,['Market risk changes across short, medium and long horizons.','A large daily movement is not the only concern; volatility can cluster and co-move across stocks and sectors.','Many dashboards show indicators separately; MoneyMentor combines forecasts, event probabilities and connectedness.','The system is designed for research and risk monitoring—not buy/sell advice.'])
    s=add_slide(prs,'2. Problem Statement and Objectives')
    add_bullet_box(s,['Forecast realized volatility over 20, 63 and 126 trading sessions.','Estimate probability of at least one future extreme daily return.','Compare market-only, company-feature and news-augmented models.','Measure stock-level and sector-level volatility connectedness.','Present results, explanations and early-warning flags in a Streamlit dashboard.'])
    s=add_slide(prs,'3. Research Universe and Data','Fixed-universe retrospective analysis')
    add_bullet_box(s,['50 current Nifty 50 constituents; historical membership is not reconstructed.','Daily OHLCV data through 04-Nov-2026 in the packaged run.','61,677 deduplicated NSE corporate announcements (2019–2026).','F&O ban-list history through 04-Nov-2026; sparse coverage.','Promoter pledge: one CF-SAST snapshot dated 19-Sep-2026.'],size=19)
    s=add_slide(prs,'4. System Architecture')
    boxes=[('Data ingestion','Prices · NSE announcements · F&O · pledge snapshot'),('Preprocessing','Returns · features · time alignment · anomaly masks'),('Prediction','HAR volatility · logistic event probability · RF baselines'),('Risk analytics','Rolling generalized FEVD · vulnerability indicator · warning rules'),('Dashboard','Forecasts · transmitters/receivers · explanations · status')]
    y=1.35
    for title,desc in boxes:
        sh=s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE,PInches(1.15),PInches(y),PInches(11.0),PInches(.82)); sh.fill.solid(); sh.fill.fore_color.rgb=LIGHT; sh.line.color.rgb=BLUE
        add_text(s,1.35,y+.08,2.2,.35,title,17,NAVY,True); add_text(s,3.55,y+.08,8.2,.45,desc,16,DARK,False)
        y+=1.03
    s=add_slide(prs,'5. Forecast Targets','Three forecast horizons')
    add_bullet_box(s,['20 sessions: approximately one trading month.','63 sessions: approximately one quarter.','126 sessions: approximately half a trading year.','Volatility target: annualized square root of average future squared daily log returns.','Extreme event: at least one future |daily return| exceeds 3× the stock’s trailing 252-session standard deviation.'])
    s=add_slide(prs,'6. Predictive Models','Model A, Model B and Model C')
    add_table_shape=s.shapes.add_table(4,3,PInches(.7),PInches(1.5),PInches(12),PInches(4.7)); t=add_table_shape.table
    data=[['Model','Feature scope','Estimator'],['A — Market-only','Historical volatility, market volatility, returns, >5% moves','Log-HAR OLS; Random Forest'],['B — Company risk','A + drawdown, volume surge, intraday range, beta, idiosyncratic share','HAR / RF; Logistic Regression / RF classifier'],['C — News','B + announcement counts, categories, intensity, novelty','Experimental comparison; live gate closed']]
    for r,row in enumerate(data):
        for c,val in enumerate(row):
            cell=t.cell(r,c); cell.text=val; cell.fill.solid(); cell.fill.fore_color.rgb=NAVY if r==0 else (LIGHT if r%2 else PRGB(255,255,255))
            for p in cell.text_frame.paragraphs:
                p.font.size=PPt(15 if r==0 else 13); p.font.bold=(r==0); p.font.color.rgb=PRGB(255,255,255) if r==0 else DARK
    s=add_slide(prs,'7. Validation Design','Expanding walk-forward with purged training windows')
    add_bullet_box(s,['Weekly sampling: one observation every five trading sessions per stock.','Refit once per calendar year using an expanding training window.','Purge training rows whose future target window overlaps the test period.','Fit standardization on training data only.','Use block-bootstrap confidence intervals for paired model comparisons.','Volatility metrics: MAE, RMSE, QLIKE. Event metrics: ROC-AUC, PR-AUC, Brier, ECE.'],size=18)
    s=add_slide(prs,'8. Volatility Forecasting Results','QLIKE — lower is better')
    chart_data=CategoryChartData(); chart_data.categories=['20 sessions','63 sessions','126 sessions']; chart_data.add_series('Persistence',[.412,.344,.197]); chart_data.add_series('Model A HAR OLS',[.287,.235,.160]); chart_data.add_series('Model B HAR OLS',[.304,.260,.175])
    chart=s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED,PInches(.7),PInches(1.4),PInches(7.3),PInches(4.9),chart_data).chart; chart.has_legend=True; chart.legend.position=XL_LEGEND_POSITION.BOTTOM
    chart.value_axis.has_title=True; chart.value_axis.axis_title.text_frame.text='QLIKE'; chart.category_axis.tick_labels.font.size=PPt(12)
    add_text(s,8.3,1.75,4.3,3.9,'Key finding\n\nModel A beats persistence at 20 and 63 sessions in the pooled evaluation.\n\nThe 126-session confidence interval includes zero.\n\nModel B does not improve volatility accuracy over Model A.',17,DARK,False)
    s=add_slide(prs,'9. Extreme-Event Results','ROC-AUC — higher is better')
    chart_data=CategoryChartData(); chart_data.categories=['20 sessions','63 sessions','126 sessions']; chart_data.add_series('Model A Logistic',[.624,.647,.681]); chart_data.add_series('Model B Logistic',[.650,.651,.685]); chart_data.add_series('Base rate',[.474,.433,.375])
    chart=s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED,PInches(.7),PInches(1.4),PInches(7.3),PInches(4.9),chart_data).chart; chart.has_legend=True; chart.legend.position=XL_LEGEND_POSITION.BOTTOM
    chart.value_axis.minimum_scale=0; chart.value_axis.maximum_scale=1; chart.value_axis.has_title=True; chart.value_axis.axis_title.text_frame.text='ROC-AUC'
    add_text(s,8.3,1.75,4.3,3.9,'Key finding\n\nModel A logistic regression ranks events better than the base rate at all horizons.\n\nModel B adds a supported AUC gain only at 20 sessions.\n\nBrier score does not improve significantly.',17,DARK,False)
    s=add_slide(prs,'10. News Model Evaluation','Model C = Model B + NSE announcement features')
    add_bullet_box(s,['61,677 deduplicated NSE announcements were transformed into daily event-count/category/novelty features.','News features did not demonstrate predictive improvement over Model B.','Model C was statistically worse on five of six tasks and indistinguishable on one.','The live news-model gate is closed for all six tasks.','No sentiment feature was implemented or evaluated.'])
    s=add_slide(prs,'11. Shock Transmission Method')
    add_bullet_box(s,['Parkinson range-based log volatility.','250-session rolling windows.','Sector: OLS VAR(2); stock: ridge VAR(1), exploratory.','Generalized FEVD with 10-session forecast horizon.','Total, directional TO/FROM and net connectedness.','Connectedness is statistical association—not proof of causality.'])
    s=add_slide(prs,'12. Shock Transmission Results','Total connectedness in calm / middle / stressed regimes')
    add_table_shape=s.shapes.add_table(3,4,PInches(.8),PInches(1.6),PInches(11.7),PInches(2.2)); t=add_table_shape.table
    for r,row in enumerate([['Level','Calm','Middle','Stressed'],['Sector','62.9%','64.3%','71.3%'],['Stock','64.2%','67.4%','75.1%']]):
        for c,val in enumerate(row):
            cell=t.cell(r,c); cell.text=val; cell.fill.solid(); cell.fill.fore_color.rgb=NAVY if r==0 else LIGHT
            for p in cell.text_frame.paragraphs: p.font.size=PPt(16); p.font.bold=(r==0); p.font.color.rgb=PRGB(255,255,255) if r==0 else DARK
    add_text(s,1.0,4.25,11.2,1.5,'Latest stock net transmitters: JIOFIN, HDFCBANK, ADANIPORTS, NTPC and MARUTI.\nLatest sector net transmitters include Oil Gas & Consumable Fuels and Financial Services.\nThese rankings refer to the latest rolling window ending 04-Nov-2026.',16,DARK)
    s=add_slide(prs,'13. Dashboard and Early Warnings')
    add_bullet_box(s,['Overview screen with High / Elevated / Low warning levels.','Stock detail with three horizons, intervals and model explanations.','Stock and sector connectedness charts and network views.','News announcement view; no sentiment.','Data-quality and consistency status.','Five simple screening flags; warnings are not confirmed event predictions.'])
    s=add_slide(prs,'14. Limitations and Research Integrity')
    add_bullet_box(s,['Fixed current-constituent universe creates survivorship bias; historical membership is not reconstructed.','Vulnerability score is descriptive; circuit-frequency source is absent and future outcomes have not elapsed.','105 news labels await human confirmation; no manual accuracy metrics are claimed.','TRENT mixed-basis adjustment is normalized using the 1.5 bonus factor and independent adjusted history; daily bhavcopy was not downloaded.','Real browser, live download and Windows scheduler tests remain to be performed on the target machine.'])
    s=add_slide(prs,'15. Conclusion and Future Scope')
    add_bullet_box(s,['MoneyMentor integrates multi-horizon volatility, extreme-event probabilities and stock/sector connectedness.','HAR market-only model shows useful short- and medium-horizon volatility performance.','Company-risk features provide a limited 20-session event-ranking gain.','News features did not improve the tested models and remain gated off.','Future work: point-in-time data, reproducible circuit/pledge history, human news validation and prospective score validation.'])
    s=add_slide(prs,'Thank You','Questions and discussion')
    add_text(s,1.2,2.2,10.9,1.5,'MoneyMentor is a research risk-monitoring system,\nnot an investment or trading recommendation.',25,NAVY,True,PP_ALIGN.CENTER)
    out=OUT/'MoneyMentor_Final_Presentation_Draft.pptx'; prs.save(out); return out

if __name__=='__main__':
    print('Created:', build_docx())
    print('Created:', build_pptx())
