"""Unit tests for dprsetu.ingest — package walk and per-file extraction."""

import zipfile

from dprsetu.ingest import build_corpus

from conftest import write_pdf, write_workbook


def test_build_corpus_parses_pdf_and_workbook(tmp_path):
    write_pdf(tmp_path / "Main Report.pdf", ["Hello DPR world"])
    write_workbook(tmp_path / "Cost Estimate.xlsx", {"RECAP": [[1, 2, 3]]})

    corpus = build_corpus(str(tmp_path))

    assert len(corpus.documents) == 2
    pdf = corpus.pdf("Main Report")
    assert pdf is not None and pdf.info.pages == 1
    assert "Hello DPR world" in pdf.text
    wb = corpus.workbook("Cost Estimate")
    assert wb is not None and wb.sheets["RECAP"] == [[1, 2, 3]]
    # The formula view is kept alongside the values view.
    assert "RECAP" in wb.formula_sheets


def test_corrupt_pdf_is_recorded_and_skipped(tmp_path):
    (tmp_path / "broken.pdf").write_bytes(b"this is not a pdf")
    write_pdf(tmp_path / "Good.pdf", ["readable"])

    corpus = build_corpus(str(tmp_path))

    assert len(corpus.documents) == 2            # the run survives the bad file
    assert corpus.pdf("Good") is not None
    assert "broken.pdf" not in corpus.pdfs
    broken = next(d for d in corpus.documents if d.name == "broken.pdf")
    assert broken.notes.startswith("EXTRACTION FAILED")


def test_empty_folder_yields_empty_corpus(tmp_path):
    corpus = build_corpus(str(tmp_path))
    assert corpus.documents == [] and corpus.pdfs == {} and corpus.workbooks == {}


def test_kmz_geometry_is_measured(tmp_path):
    kml = ('<?xml version="1.0"?><kml><Document><Placemark><LineString>'
           "<coordinates>77.0000,28.0000,0 77.0100,28.0000,0 "
           "77.0200,28.0000,0</coordinates></LineString></Placemark>"
           "</Document></kml>")
    with zipfile.ZipFile(tmp_path / "alignment.kmz", "w") as zf:
        zf.writestr("doc.kml", kml)

    corpus = build_corpus(str(tmp_path))

    assert corpus.kmz_points == 3
    assert corpus.kmz_geometries[0]["coordinate_system"].startswith("geographic")
    # 0.02 degrees of longitude at lat 28 is roughly 1.96 km.
    assert 1500 < corpus.kmz_length_m < 2500
