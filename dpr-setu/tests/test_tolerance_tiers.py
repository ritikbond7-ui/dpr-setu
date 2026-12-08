"""Unit tests for the final-pass tiered money tolerance (tolerance work).

Covers: the Tier-1 exact band / Tier-2 rounding-chain band in
``dprsetu.common``, the digit-relation detector (using the actual
before/after values of the review-pass seeded defects, manifest
``the seeded-defect manifest``), and the per-call-site
classification (estimate line/total, RECAP Layer 1 + Layer 2 chains,
deep-sweep C10).
"""

import pytest

from dprsetu.checks import deep_sweep, estimate, recap
from dprsetu.common import (digit_relation, money_close, money_close_chain,
                            money_close_exact, money_mismatch_kind)

from conftest import make_corpus, wb_doc


# ---------------------------------------------------------------------------
# Tier bands
# ---------------------------------------------------------------------------

def test_exact_band_has_no_relative_term():
    # The old loose band passed this pair (0.05% of Rs. 31.6 crore is
    # ~Rs. 1.58 lakh); the exact band must not.
    assert money_close(316_282_902.0, 316_283_302.0)          # legacy, for contrast
    assert not money_close_exact(316_282_902.0, 316_283_302.0)
    assert money_close_exact(316_282_902.0, 316_282_903.50)   # small-rupee rounding
    assert money_close_exact(100.0, 100.01)                   # paise rounding


def test_chain_band_is_absolute_only():
    assert money_close_chain(100_050.0, 100_000.0, abs_tol=100.0)
    assert not money_close_chain(105_000.0, 100_000.0, abs_tol=100.0)
    # No relative term: 0.05% of Rs. 10 crore would be Rs. 50,000 of slack.
    assert not money_close_chain(100_005_000.0, 100_000_000.0, abs_tol=1000.0)
    assert money_close_chain(100_000_500.0, 100_000_000.0, abs_tol=1000.0)


# ---------------------------------------------------------------------------
# Digit relations — actual review-pass seeded-defect value pairs
# ---------------------------------------------------------------------------

SEEDED_SWAPS = [
    (316_282_902, 316_282_920.0),        # SD-01 RECAP (HAM) Drain feeder
    (110_242_997, 110_242_979.0),        # SD-02 RECAP (HAM) Toe Wall feeder
    (27_847_782.96, 27_847_728.96),      # SD-03 RECAP (EPC) Junction feeder
    (3_364_347.072, 3_364_374.072),      # SD-04 Abs-Drain line total
    (500_718.50, 500_781.50),            # SD-05 Abs-Junction line total
    (10_974_843.846, 10_974_834.846),    # SD-06 ABS Breast Wall line total
    (127_728_720, 127_728_702.0),        # SD-22 Forest-LA Grand Total
    (9_010_982, 9_010_928.0),            # SD-24 Abs-Bus Bay 'Say Rs.'
    (836_151_501.875, 836_151_510.875),  # SD-26 RECAP (EPC) centages total
    (69_239_694, 69_239_649.0),          # SD-27 Abs-Lighting feeder
    (2_356_525_539, 2_356_525_593.0),    # SD-28 Abs-MCW(RE) total
]


@pytest.mark.parametrize("before,after", SEEDED_SWAPS)
def test_seeded_swaps_are_transpositions_beyond_exact_band(before, after):
    assert not money_close_exact(before, after)
    assert digit_relation(before, after) == "transposition"
    assert money_mismatch_kind(before, after) == "transposition"


def test_digit_relation_permutation_and_substitution():
    # Non-adjacent swap of the same digits (first/last) -> permutation.
    assert digit_relation(82_958_357, 72_958_358) == "digit-permutation"
    assert money_mismatch_kind(82_958_357, 72_958_358) == "digit-swap"
    # One digit changed at the thousands place -> substitution.
    assert digit_relation(82_958_357, 82_959_357) == "substitution"
    assert money_mismatch_kind(82_958_357, 82_959_357) == "digit-swap"


def test_digit_relation_rejects_non_relations():
    assert digit_relation(100.0, 100.0) is None            # equal
    assert digit_relation(100.10, 100.20) is None          # paise-place change
    assert digit_relation(1_000_000.0, 100_000.0) is None  # different lengths
    assert digit_relation(123_456.0, 789_012.0) is None    # unrelated digits
    assert digit_relation(None, 100.0) is None


def test_mismatch_kind_rounding_and_other():
    assert money_mismatch_kind(100.0, 100.01) is None
    # Beyond the exact band but inside a documented chain allowance.
    assert money_mismatch_kind(100_050.0, 100_000.0,
                               chain_abs_tol=100.0) == "rounding"
    # Beyond both, with no digit relation. (Note: 100,500 vs 100,000 is
    # NOT used here — it is a single high-place substitution, i.e. a
    # digit-swap kind, by design.)
    assert money_mismatch_kind(123_456.0, 100_000.0,
                               chain_abs_tol=100.0) == "other"
    assert money_mismatch_kind(123_456.0, 100_000.0) == "other"


# ---------------------------------------------------------------------------
# Call site: estimate line amount = quantity x rate (Tier 1)
# ---------------------------------------------------------------------------

def _estimate_corpus(amount, quantity=1, rate=3_364_347.07):
    sheets = {"Abs-Drain": [
        ["Sub Estimate No. 1 : Drain"],
        ["Sr No", "Description", "Quantity", "Rate", "Amount"],
        [1, "Drain work", quantity, rate, amount],
        ["Total Rs.", None, None, None, amount],
        ["Say Rs.", None, None, None, amount],
    ]}
    return make_corpus(workbooks=[wb_doc("Cost Estimate.xlsx", sheets)])


def test_estimate_line_crore_scale_transposition_now_fires():
    # SD-04 pattern: +Rs. 27 on a Rs. 33.6 lakh line — inside the old
    # 0.05% relative tolerance, outside the Tier-1 band.
    outcome = estimate.run(_estimate_corpus(3_364_374.07))
    hits = [f for f in outcome.findings
            if "Line amount does not equal quantity x rate" in f.title]
    assert len(hits) == 1
    assert "transposition" in hits[0].description


def test_estimate_line_paise_rounding_still_passes():
    outcome = estimate.run(_estimate_corpus(100.0, quantity=3, rate=33.333))
    assert not any("Line amount" in f.title for f in outcome.findings)


def test_estimate_total_transposition_now_fires():
    # SD-28 pattern at fixture scale: stated total is the sum with two
    # adjacent digits swapped.
    sheets = {"Abs-MCW": [
        ["Sub Estimate No. 1 : MCW"],
        ["Sr No", "Description", "Quantity", "Rate", "Amount"],
        [1, "Work", 1, 9_010_982, 9_010_982],
        ["Total Rs.", None, None, None, 9_010_928],
        ["Say Rs.", None, None, None, 9_010_928],
    ]}
    outcome = estimate.run(make_corpus(
        workbooks=[wb_doc("Cost Estimate.xlsx", sheets)]))
    hits = [f for f in outcome.findings
            if "Abstract total does not equal" in f.title]
    assert len(hits) == 1
    assert hits[0].evidence[0].values["mismatch_kind"] == "transposition"


# ---------------------------------------------------------------------------
# Call sites: RECAP Layer 1 (Tier 1) and Layer 2 chains (Tier 2)
# ---------------------------------------------------------------------------

def _recap_corpus(recap_amount, cess=3_162_829.02, gst=None,
                  civil=316_282_902):
    sheets = {
        "Abs-Drain": [
            ["Sub Estimate No. 1 : Drain"],
            ["Sr No", "Description", "Quantity", "Rate", "Amount"],
            [1, "Drain work", 1, 316_282_902, 316_282_902],
            ["Total Rs.", None, None, None, 316_282_902],
            ["Say Rs.", None, None, None, 316_282_902],
        ],
        "RECAP": [
            ["Recapitulation", "Sub Estimate", "Amount (Rs.)"],
            [None, "Sub Estimate No. 1 : Drain", recap_amount],
            [None, "Total Civil Cost", civil],
            [None, "Labour Cess @ 1%", cess],
            ["(A)", "Total (A)", civil + cess],
        ],
    }
    if gst is not None:
        sheets["RECAP"].append([None, "GST @ 18%", gst])
    return make_corpus(workbooks=[wb_doc("Cost Estimate.xlsx", sheets)])


def test_recap_layer1_crore_scale_transposition_now_fires():
    # SD-01 pair, verbatim: RECAP books ...920, the abstract states ...902.
    outcome = recap.run(_recap_corpus(316_282_920))
    hits = [f for f in outcome.findings
            if f.title.startswith("RECAP amount differs from abstract total")]
    assert len(hits) == 1 and hits[0].severity == "Major"
    assert hits[0].evidence[1].values["mismatch_kind"] == "transposition"
    assert "transposition" in hits[0].description


def test_recap_layer1_exact_amount_is_clean():
    outcome = recap.run(_recap_corpus(316_282_902))
    assert not any("RECAP amount differs" in f.title for f in outcome.findings)


def test_recap_chain_cess_within_100_still_passes():
    # 1% of civil is 3,162,829.02; a stated cess Rs. 50 higher is inside
    # the documented Rs. 100 rounding-chain allowance.
    outcome = recap.run(_recap_corpus(316_282_902, cess=3_162_879.02))
    assert not any("Labour Cess is not 1%" in f.title
                   for f in outcome.findings)


def test_recap_chain_gst_beyond_1000_now_fires():
    # GST stated Rs. 5,000 above 18% of (A): the old default rel_tol
    # (~Rs. 5.75 lakh of slack at this scale) swallowed it; the Tier-2
    # band is the documented Rs. 1,000 only.
    a_total = 316_282_902 + 3_162_829.02
    outcome = recap.run(_recap_corpus(316_282_902,
                                      gst=0.18 * a_total + 5_000.0))
    hits = [f for f in outcome.findings if "GST is not 18%" in f.title]
    assert len(hits) == 1


# ---------------------------------------------------------------------------
# Call site: deep-sweep C10 Forest-LA column sum vs Grand Total (Tier 1)
# ---------------------------------------------------------------------------

def _forest_corpus(grand_total):
    sheets = {
        "RECAP": [["Recapitulation"]],
        "Forest-LA": [
            ["S. No.", "Forest Type", None, None, None, None, None, None,
             "CA Amount (Rs.)", "Total Amount (Rs.)"],
            ["1", "2", None, None, None, None, None, None, "9", "10"],
            [1, "Reserved Forest", None, None, None, None, None, None,
             127_728_720, 300],
            ["Grand Total:", None, None, None, None, None, None, None,
             grand_total, 300],
        ],
    }
    return make_corpus(workbooks=[wb_doc("Cost Estimate.xlsx", sheets)])


def test_c10_grand_total_transposition_now_fires():
    # SD-22 pair, verbatim: rows sum to ...720, Grand Total states ...702.
    outcome = deep_sweep.run(_forest_corpus(127_728_702))
    hits = [f for f in outcome.findings if "Forest-LA" in f.title]
    assert len(hits) == 1
    assert "transposition" in hits[0].description


def test_c10_grand_total_exact_is_clean():
    outcome = deep_sweep.run(_forest_corpus(127_728_720))
    assert not any("Forest-LA" in f.title for f in outcome.findings)
