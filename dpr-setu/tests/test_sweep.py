"""Unit tests for the headline-parameter sweep."""

from dprsetu.checks import sweep

from conftest import make_corpus


def test_crust_table_extraction():
    flat = ("Table 9-1 Proposed Crust Composition for MCW: "
            "10% 150 40 50 250 200 end of table")
    assert sweep._crust_table(flat, "Table 9-1") == (10.0, 150.0, 40.0,
                                                      50.0, 250.0, 200.0)


def test_crust_table_absent_returns_none():
    assert sweep._crust_table("no tables here", "Table 9-1") is None


def test_empty_corpus_not_exercised():
    outcome = sweep.run(make_corpus())
    assert not outcome.exercised and outcome.findings == []


def _s1_corpus(tmp_path, main_text):
    """Real files on disk: sweep sub-check S4 re-opens Schedule A with fitz."""
    from dprsetu.ingest import build_corpus
    from conftest import write_pdf
    write_pdf(tmp_path / "Schedule A.pdf",
              ["Design Ch. 116+670 to Design Ch. 172+900"])
    write_pdf(tmp_path / "Main Report.pdf", [main_text])
    return build_corpus(str(tmp_path))


def test_s1_design_length_mismatch_flagged(tmp_path):
    corpus = _s1_corpus(tmp_path,
                        "The design length of the project is 56.228 km.")
    outcome = sweep.run(corpus)
    hits = [f for f in outcome.findings if "design length / end chainage" in f.title]
    assert len(hits) == 1 and hits[0].severity == "Advisory"


def test_s1_agreeing_length_is_clean(tmp_path):
    corpus = _s1_corpus(tmp_path,
                        "The design length of the project is 56.230 km.")
    outcome = sweep.run(corpus)
    assert outcome.findings == []
    assert "agree with the design length" in outcome.note
