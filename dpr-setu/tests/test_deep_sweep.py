"""Unit tests for the extended-pass deep-sweep check (Deep-sweep candidates C1–C13).

Each test builds the smallest synthetic input that exercises one
sub-check; PDF-table sub-checks that need real table extraction (C5–C7,
C13) are covered by the full-sample v3 run instead and are not faked here.
"""

from dprsetu.checks import deep_sweep

from conftest import make_corpus, pdf_doc, wb_doc


def _wb(sheets, formulas=None):
    """An estimate workbook (a RECAP sheet makes it discoverable)."""
    sheets.setdefault("RECAP", [["Recapitulation"]])
    return make_corpus(workbooks=[wb_doc("Cost Estimate.xlsx", sheets,
                                         formula_sheets=formulas)])


def _titles(outcome):
    return [f.title for f in outcome.findings]


# --------------------------------------------------------------------- C1
_RECAP_HAM = [
    [None, "Sub Estimate No. 1 : Road Works", 50_000_000],
    ["", "Total Civil Cost:", 100_000_000],
    ["(A)", "Total (A)", 110_000_000],
    ["", "GST @ 18%", 19_800_000],
    ["(B)", "Total (B)", 129_800_000],
    ["(C)", "Total (C)", 140_000_000],
    ["(D)", "Total Centages", 5_000_000],
    ["(E)", "Pre-Construction Activities", 6_000_000],
    ["", "Total Project Cost (B+C+D+E)", 151_000_000],
]

_MAIN_COST_TEXT = (
    "Table 10-1 Total Civil Cost incl. labour cess & utility shifting: "
    "Rs. 11,00,00,000 GST @ 18% on Civil Cost Rs. 19,800,000 "
    "Total Estimated Civil Construction Cost with GST (A+i): Rs. 129,800,000 "
    "Total Estimated Project Cost (A+ii+iii+iv): Rs. 140,000,000 "
    "Total Centages (v+vi+vii+viii): Rs. 5,000,000 "
    "Pre-Construction Activities Cost (ix+x+xi): Rs. 6,000,000 "
    "Total Project Cost (B+C+D+E): Rs. 151,000,000"
)


def test_c1_agreeing_cost_table_has_no_finding():
    corpus = make_corpus(
        pdfs=[pdf_doc("Main Report.pdf", [_MAIN_COST_TEXT])],
        workbooks=[wb_doc("Cost Estimate.xlsx", {"RECAP (HAM)": _RECAP_HAM})])
    outcome = deep_sweep.run(corpus)
    assert not any("Table 10-1" in t for t in _titles(outcome))


def test_c1_differing_cost_table_is_major():
    text = _MAIN_COST_TEXT.replace("Rs. 151,000,000", "Rs. 152,500,000")
    corpus = make_corpus(
        pdfs=[pdf_doc("Main Report.pdf", [text])],
        workbooks=[wb_doc("Cost Estimate.xlsx", {"RECAP (HAM)": _RECAP_HAM})])
    outcome = deep_sweep.run(corpus)
    hits = [f for f in outcome.findings if "Table 10-1" in f.title]
    assert len(hits) == 1 and hits[0].severity == "Major"


# --------------------------------------------------------------------- C2
def _c2_corpus(formula):
    values = [
        [None, "Sub Estimate No. 1 : Road Works", 50_000_000],
        ["", "Total Civil Cost:", 100_000_000],
        ["(A)", "Total (A)", 110_000_000],
        ["", "Financing Cost @ 1.5% on Debt (70% of (A))", 1_050_000],
    ]
    formulas = [list(r) for r in values]
    formulas[3] = ["", "Financing Cost @ 1.5% on Debt (70% of (A))", formula]
    return _wb({"RECAP (HAM)": values}, formulas={"RECAP (HAM)": formulas})


def test_c2_debt_computed_on_civil_cost_is_major():
    # Formula takes its base from row 2 (Total Civil Cost), not the (A) row.
    outcome = deep_sweep.run(_c2_corpus("=+C2*70%*1.5%"))
    hits = [f for f in outcome.findings if "Financing Cost and IDC" in f.title]
    assert len(hits) == 1 and hits[0].severity == "Major"


def test_c2_debt_computed_on_a_row_is_clean():
    outcome = deep_sweep.run(_c2_corpus("=+C3*70%*1.5%"))
    assert not any("Financing Cost and IDC" in t for t in _titles(outcome))


# ------------------------------------------------------------------ C3/C4
def test_c3_summary_block_contradicting_costing_sheets_is_major():
    sheets = {
        "Summary Str.": [
            ["Sr No.", "Description", None, "Type of Structure", None,
             "Nos. of Structure"],
            [1, "x", None, "Box Culvert", None, 10],
        ],
        "Culvert": [
            [1, None, "Box Culvert"],
            [2, None, "Box Culvert"],
            [3, None, "Pipe Culvert"],
        ],
    }
    outcome = deep_sweep.run(_wb(sheets))
    hits = [f for f in outcome.findings if "Summary Str." in f.title]
    assert len(hits) == 1 and hits[0].severity == "Major"


def test_c4_major_bridge_total_mismatch_is_minor():
    sheets = {"Major Bridge": [
        ["Major Bridge"],
        ["Sr. No.", "Chainage"],
        [1, "130+000"],
        [2, "140+000"],
        ["Total", "1 No."],
    ]}
    outcome = deep_sweep.run(_wb(sheets))
    hits = [f for f in outcome.findings if "Major Bridge" in f.title]
    assert len(hits) == 1 and hits[0].severity == "Minor"


def test_c4_major_bridge_total_agreeing_is_clean():
    sheets = {"Major Bridge": [
        ["Major Bridge"],
        ["Sr. No.", "Chainage"],
        [1, "130+000"],
        [2, "140+000"],
        ["Total", "2 No."],
    ]}
    outcome = deep_sweep.run(_wb(sheets))
    assert not any("Major Bridge" in t for t in _titles(outcome))


# --------------------------------------------------------------------- C8
_TREE_TEXT = (
    "Nos. of Trees\n"
    "1\n123+000\n123+400\n400\n53\n"
    "2\n123+400\n123+800\n400\n54\n"
    "Total\n800\n108"
)


def test_c8_tree_total_mismatch_is_minor():
    corpus = make_corpus(pdfs=[pdf_doc("Schedule C.pdf", [_TREE_TEXT])])
    outcome = deep_sweep.run(corpus)
    hits = [f for f in outcome.findings if "tree-plantation" in f.title]
    assert len(hits) == 1 and hits[0].severity == "Minor"


def test_c8_tree_total_agreeing_is_clean():
    corpus = make_corpus(pdfs=[pdf_doc("Schedule C.pdf",
                                       [_TREE_TEXT.replace("108", "107")])])
    outcome = deep_sweep.run(corpus)
    assert not any("tree-plantation" in t for t in _titles(outcome))


# --------------------------------------------------------------------- C9
def _ra_sheet(second_rate_b):
    return [
        ["ITEM NO", "ITEM", "RATE", "UNIT", None, None, None, "RATE"],
        ["1", "ITEM_A", 100, "Cum", None, None, None, 100],
        ["2", "ITEM_B", 100, "Cum", None, None, None, second_rate_b],
        ["3", "9_PCC M15", 50, "Cum", None, None, None, 50],
    ]


def test_c9_duplicate_rate_columns_disagreeing_is_minor():
    outcome = deep_sweep.run(_wb({"RA": _ra_sheet(200)}))
    hits = [f for f in outcome.findings if "'RA' sheet" in f.title]
    assert len(hits) == 1 and hits[0].severity == "Minor"
    values = hits[0].evidence[0].values
    # The code-named item (9_PCC M15) is a priced item and must be counted.
    assert values["items_compared"] == 3
    assert values["items_disagreeing"] == 1


def test_c9_duplicate_rate_columns_agreeing_is_clean():
    outcome = deep_sweep.run(_wb({"RA": _ra_sheet(100)}))
    assert not any("'RA' sheet" in t for t in _titles(outcome))


# -------------------------------------------------------------------- C10
def _forest_sheet(grand_total):
    return [
        ["S. No.", "Forest Type", None, None, None, None, None, None,
         "CA Amount (Rs.)", "Total Amount (Rs.)"],
        ["1", "2", None, None, None, None, None, None, "9", "10"],
        [1, "Reserved Forest", None, None, None, None, None, None, 100, 300],
        [2, "Protected Forest", None, None, None, None, None, None, 200, 400],
        ["Grand Total:", None, None, None, None, None, None, None, 300,
         grand_total],
    ]


def test_c10_forest_column_mismatch_is_minor():
    outcome = deep_sweep.run(_wb({"Forest-LA": _forest_sheet(999)}))
    hits = [f for f in outcome.findings if "Forest-LA" in f.title]
    assert len(hits) == 1 and hits[0].severity == "Minor"


def test_c10_forest_columns_reconciling_is_clean():
    # On the official sample both printed columns reconcile to their Grand
    # Totals, so the check must stay silent there (candidate C10 was
    # therefore carried as NOT AUTOMATED in the v3 report).
    outcome = deep_sweep.run(_wb({"Forest-LA": _forest_sheet(700)}))
    assert not any("Forest-LA" in t for t in _titles(outcome))


# -------------------------------------------------------------------- C11
def _mes_block(serial, desc, say, quantities_blank=True):
    rows = [[serial, desc] + [None] * 8]
    for i, (label, dims) in enumerate((("TCS-1", (2, 100, 7.92)),
                                       ("TCS-2", (2, 3776, 8.5)))):
        row = [None, None, label, None] + list(dims) + [None] * (9 - 4 - len(dims))
        row = row[:9]
        if not quantities_blank:
            row[8] = 123.0
        rows.append(row)
    rows.append([None] * 7 + ["Total", say])
    rows.append([None] * 7 + ["Say", say])
    return rows


def test_c11_dead_measurement_block_is_advisory():
    sheets = {
        "Mes-X": _mes_block(8, "Supplying & laying of filtering nonwoven "
                               "Geotextile for slope protection", 0),
        "Abs-X": [["Sub Estimate No. 8 : Road Works"],
                  [1, "Dry Lean Cement Concrete", 10, 100, 1000]],
    }
    outcome = deep_sweep.run(_wb(sheets))
    hits = [f for f in outcome.findings if "never reaches the abstract" in f.title]
    assert len(hits) == 1 and hits[0].severity == "Advisory"


def test_c11_block_reaching_abstract_is_clean():
    sheets = {
        "Mes-X": _mes_block(8, "Supplying & laying of filtering nonwoven "
                               "Geotextile for slope protection", 0),
        "Abs-X": [["Sub Estimate No. 8 : Road Works"],
                  [1, "Geotextile membrane layer", 10, 100, 1000]],
    }
    outcome = deep_sweep.run(_wb(sheets))
    assert not any("never reaches the abstract" in t for t in _titles(outcome))


# -------------------------------------------------------------------- C12
def _mes_sheet(with_dup_say):
    rows = []
    rows += _mes_block(3, "Construction of granular sub-base by providing "
                          "close graded material", 100)
    rows += _mes_block(3, "Construction of wet mix macadam by providing "
                          "graded aggregate", 200)
    if with_dup_say:
        rows += _mes_block(5, "Providing and laying dense graded bituminous "
                              "macadam grading two", 300)
        rows.append([None] * 7 + ["Say", 300])  # duplicated Say row
    return rows


def test_c12_duplicate_serials_with_duplicated_say_is_advisory():
    outcome = deep_sweep.run(_wb({"Mes-Y": _mes_sheet(True)}))
    hits = [f for f in outcome.findings if "Mes-Y" in f.title]
    assert len(hits) == 1 and hits[0].severity == "Advisory"


def test_c12_duplicate_serials_alone_are_clean():
    outcome = deep_sweep.run(_wb({"Mes-Y": _mes_sheet(False)}))
    assert not any("Mes-Y" in t for t in _titles(outcome))


def test_no_inputs_not_exercised():
    outcome = deep_sweep.run(make_corpus())
    assert outcome.findings == []
