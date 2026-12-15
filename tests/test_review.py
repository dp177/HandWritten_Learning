"""Tests for the review screen's data: citation, edit and verdict."""
from __future__ import annotations

import pytest

from notes_after_midterms.config import Settings
from notes_after_midterms.orchestrator import ingest_all, run_section
from notes_after_midterms.review import record_review, review_payload
from notes_after_midterms.storage import Store


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    root = tmp_path_factory.mktemp("review")
    settings = Settings(db_path=root / "notes.db", index_dir=root / "index", runs_dir=root / "runs")
    ingest_all(settings)
    result = run_section(settings, "3.1")
    store = Store(settings.db_path)
    yield store, result["run_id"]
    store.close()


def test_every_line_carries_its_quote_and_page(run):
    store, run_id = run
    payload = review_payload(store, run_id)
    assert payload["found"]
    assert payload["lines"]
    for line in payload["lines"]:
        assert line["quote"].strip()
        assert line["page"]["viewer_page"] is not None
        assert line["span_id"]
        assert line["review_verdict"] in {"supported", "wrong", "edited"}
    assert payload["counts"]["lines"] == len(payload["lines"])


def test_an_edit_keeps_the_citation_and_records_the_verdict(run):
    store, run_id = run
    first = review_payload(store, run_id)["lines"][0]
    result = record_review(store, run_id, first["claim_id"], "edited", "  a corrected line  ", None)
    assert result["kept_citation"] and result["span_id"] == first["span_id"]
    assert result["quote"] == first["quote"]
    assert result["edited_text"] == "a corrected line"

    after = next(l for l in review_payload(store, run_id)["lines"] if l["claim_id"] == first["claim_id"])
    assert after["effective_text"] == "a corrected line"
    assert after["text"] == first["text"]          # the writer's line is untouched
    assert after["edited"] is True
    # An edit that the verifier cannot support keeps the citation but loses the badge.
    assert after["review_verdict"] == "unverified"
    assert after["support_basis"] == "recheck_failed"
    assert after["recheck_verdict"] and after["recheck_verdict"] != "supported"
    assert after["quote"] == first["quote"]
    assert after["page"]["viewer_page"] == first["page"]["viewer_page"]


def test_marking_a_line_wrong_does_not_rewrite_it(run):
    store, run_id = run
    line = review_payload(store, run_id)["lines"][1]
    record_review(store, run_id, line["claim_id"], "wrong", None, "the condition is dropped")
    after = next(l for l in review_payload(store, run_id)["lines"] if l["claim_id"] == line["claim_id"])
    assert after["review_verdict"] == "wrong"
    assert after["review_note"] == "the condition is dropped"
    assert after["effective_text"] == line["text"]
    assert after["reviewed_at"]


def test_unknown_claim_and_unknown_verdict_are_refused(run):
    store, run_id = run
    with pytest.raises(KeyError):
        record_review(store, run_id, "clm-not-real", "supported", None, None)
    line = review_payload(store, run_id)["lines"][0]
    with pytest.raises(ValueError):
        record_review(store, run_id, line["claim_id"], "maybe", None, None)


def test_a_run_with_no_claims_is_reported_as_not_found(run):
    store, _ = run
    payload = review_payload(store, "run-that-does-not-exist")
    assert payload["found"] is False and payload["lines"] == []


def test_demo_route_runs_a_section_and_opens_it_for_review(tmp_path):
    """The one-click path: fixtures in, a section written, the review screen out."""
    from fastapi.testclient import TestClient

    from notes_after_midterms.api import create_app

    settings = Settings(db_path=tmp_path / "demo.db", index_dir=tmp_path / "index", runs_dir=tmp_path / "runs")
    client = TestClient(create_app(settings))
    response = client.get("/demo", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"].startswith("/review/")
    run_id = response.headers["location"].split("/")[-1]
    payload = client.get(f"/review/{run_id}.json").json()
    assert payload["found"] and payload["lines"]
    assert all(line["quote"] and line["page"]["viewer_page"] is not None for line in payload["lines"])


def test_every_line_carries_the_layout_confidence_behind_its_type(run):
    """A person reviewing a line can see when its block type was not trusted."""
    store, run_id = run
    payload = review_payload(store, run_id)
    for line in payload["lines"]:
        assert "block_confidence" in line
        assert "layout_uncertain" in line
        assert isinstance(line["layout_flags"], list)


def test_an_edit_that_the_quote_does_support_keeps_a_supported_badge(run):
    store, run_id = run
    first = review_payload(store, run_id)["lines"][0]
    record_review(store, run_id, first["claim_id"], "edited", first["quote"], None)
    after = next(l for l in review_payload(store, run_id)["lines"] if l["claim_id"] == first["claim_id"])
    assert after["edited"] is True
    assert after["support_basis"] == "recheck"
    assert after["review_verdict"] == "supported"
    assert after["recheck_verdict"] == "supported"


def test_the_printable_sheet_carries_every_line_and_names_what_is_missing(run, tmp_path):
    from notes_after_midterms.render import render_print_pdf

    store, run_id = run
    claims = []
    for row in store.claims_for_run(run_id):
        span = store.span(row["span_id"])
        claims.append({"claim_id": row["claim_id"], "text": row["text"], "block_type": row["block_type"],
                       "viewer_page": span.viewer_page if span else None,
                       "heading": span.heading_path[-1] if span and span.heading_path else None})
    out = tmp_path / "sheet.pdf"
    render_print_pdf(claims, "3.1", "Binary Trees", "standard", out,
                     missing_outcomes=["O12: Describe the three traversals and the cost of each."])
    data = out.read_bytes()
    assert data[:5] == b"%PDF-"
    from pypdf import PdfReader

    text = "".join((page.extract_text() or "") for page in PdfReader(str(out)).pages)
    assert "Syllabus outcomes this section does not touch" in text
    assert "not proof that it supports the line" in text
    assert claims[0]["text"][:20] in text


def test_an_outcome_is_named_only_when_its_subject_appears():
    from notes_after_midterms.api import _outcome_named

    written = "each traversal visits every node exactly once and costs o(n)"
    # "traversals" appears, so the subject is touched even though the three are never enumerated.
    assert _outcome_named("Describe the three traversals and the cost of each.", written) is True
    # "height" appears, so the section touches this outcome even if it never says "balance".
    assert _outcome_named("Define height balance at a node.", "a single-node tree has height 0") is True
    assert _outcome_named("Define height balance at a node.", "a tree is height balanced at every node") is True
    assert _outcome_named("Describe stack push and pop and their cost.", "stack push and pop each cost o(1)") is True
    assert _outcome_named("State the red-black properties and the resulting height bound.", "hash tables map keys to buckets") is False


def test_a_borrowed_heading_is_labelled_with_its_own_section(tmp_path):
    from notes_after_midterms.render import render_print_pdf

    claims = [
        {"claim_id": "c1", "text": "A single-node tree has height 0.", "block_type": "bullet",
         "viewer_page": 4, "heading": "3.1.1 Definitions", "span_section": "3.1"},
        {"claim_id": "c2", "text": "A recursive procedure calls itself on a smaller input.", "block_type": "bullet",
         "viewer_page": 3, "heading": "2.3.1 Base case and recursive case", "span_section": "2.3"},
    ]
    out = tmp_path / "sheet.pdf"
    render_print_pdf(claims, "3.1", "Binary Trees", "standard", out, missing_outcomes=[])
    from pypdf import PdfReader

    text = "".join((page.extract_text() or "") for page in PdfReader(str(out)).pages)
    assert "3.1.1 Definitions" in text
    assert "2.3.1 Base case and recursive case" in text
    assert "(from section 2.3)" in text


def _upload_body(page_ids=("n01", "n02", "n03", "n04", "n05", "n06"), section="3.1"):
    import base64
    import json
    from pathlib import Path

    fixtures = Path(__file__).resolve().parents[1] / "fixtures"
    pages = []
    for page_id in page_ids:
        png = fixtures / "notes" / f"{page_id}.png"
        side = json.loads((fixtures / "notes" / f"{page_id}.json").read_text())
        pages.append({"name": f"{page_id}.png",
                      "image_b64": base64.b64encode(png.read_bytes()).decode(),
                      "text": side})
    return {"section": section, "pages": pages}


def test_upload_returns_a_sheet_and_keeps_nothing(tmp_path, monkeypatch):
    import glob

    from fastapi.testclient import TestClient

    from notes_after_midterms.api import create_app

    monkeypatch.setenv("NOTES_RUNS_DIR", str(tmp_path / "runs"))
    before = set(glob.glob("/tmp/notes-upload-*"))
    client = TestClient(create_app())
    response = client.post("/upload", json=_upload_body())
    assert response.status_code == 200, response.text
    assert response.content[:5] == b"%PDF-"
    assert response.headers["cache-control"] == "no-store"
    after = set(glob.glob("/tmp/notes-upload-*"))
    assert after == before, "the request's temporary directory was not deleted"


def test_upload_without_page_text_is_refused_with_a_reason():
    from fastapi.testclient import TestClient

    from notes_after_midterms.api import create_app

    body = _upload_body(page_ids=("n01",))
    body["pages"][0]["text"] = None
    response = TestClient(create_app()).post("/upload", json=body)
    assert response.status_code == 422
    assert "no text for" in response.json()["detail"]
    assert "cloud vision path is off" in response.json()["detail"]


def test_the_upload_page_explains_what_it_needs():
    from fastapi.testclient import TestClient

    from notes_after_midterms.api import create_app

    response = TestClient(create_app()).get("/upload")
    assert response.status_code == 200
    body = response.text
    assert "reads layout from a photo but not handwriting" in body
    assert "Nothing you upload is stored" in body


def test_the_cloud_flag_is_refused_when_it_is_not_configured(monkeypatch):
    from fastapi.testclient import TestClient

    from notes_after_midterms.api import create_app

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("NOTES_ALLOW_CLOUD", raising=False)
    body = _upload_body(page_ids=("n01",))
    body["ocr"] = "cloud"
    response = TestClient(create_app()).post("/upload", json=body)
    assert response.status_code == 409
    assert "not configured on this deployment" in response.json()["detail"]


def test_an_unknown_ocr_mode_is_refused():
    from fastapi.testclient import TestClient

    from notes_after_midterms.api import create_app

    body = _upload_body(page_ids=("n01",))
    body["ocr"] = "magic"
    response = TestClient(create_app()).post("/upload", json=body)
    assert response.status_code == 400


def test_sections_lists_the_textbook_for_the_picker():
    from fastapi.testclient import TestClient

    from notes_after_midterms.api import create_app

    rows = TestClient(create_app()).get("/sections").json()
    assert {"3.1", "3.2", "3.3"} <= {row["section_id"] for row in rows}
    assert all(row["title"] for row in rows)


def test_upload_writes_several_sections_into_one_sheet_with_contents():
    from fastapi.testclient import TestClient
    from pypdf import PdfReader

    from notes_after_midterms.api import create_app

    body = _upload_body()
    body["sections"] = ["3.1", "3.2"]
    response = TestClient(create_app()).post("/upload", json=body)
    assert response.status_code == 200, response.text
    open("/tmp/unit-sheet.pdf", "wb").write(response.content)
    reader = PdfReader("/tmp/unit-sheet.pdf")
    text = "".join((page.extract_text() or "") for page in reader.pages)
    assert "Contents" in text
    assert "3.1" in text and "3.2" in text
    assert len(reader.pages) >= 3   # contents plus one page per section


def test_subsections_print_in_number_order_and_borrowed_lines_come_last(tmp_path):
    from pypdf import PdfReader

    from notes_after_midterms.render import render_unit_pdf

    claims = [
        {"claim_id": "a", "text": "rotation line", "block_type": "bullet", "viewer_page": 5,
         "heading": "3.2.3 AVL rotations", "span_section": "3.2", "printed_section": "3.2"},
        {"claim_id": "b", "text": "cost line", "block_type": "bullet", "viewer_page": 5,
         "heading": "3.2.2 Cost of search", "span_section": "3.2", "printed_section": "3.2"},
        {"claim_id": "c", "text": "borrowed line", "block_type": "bullet", "viewer_page": 3,
         "heading": "2.3.1 Base case and recursive case", "span_section": "2.3", "printed_section": "3.2"},
    ]
    unit = [{"section_id": "3.2", "title": "Balanced Search Trees", "band": "standard",
             "claims": claims, "missing_outcomes": []}]
    out = tmp_path / "unit.pdf"
    render_unit_pdf(unit, out)
    text = "".join((page.extract_text() or "") for page in PdfReader(str(out)).pages)
    assert text.index("3.2.2 Cost of search") < text.index("3.2.3 AVL rotations")
    assert text.index("3.2.3 AVL rotations") < text.index("2.3.1 Base case and recursive case")
    assert "page 2" in text          # contents entry points at the section's page
    assert "page 1 of 2" in text     # contents page footer


def test_the_upload_page_status_line_does_not_call_the_text_optional():
    from fastapi.testclient import TestClient

    from notes_after_midterms.api import create_app

    body = TestClient(create_app()).get("/upload").text
    assert "if you have them" not in body
    assert "add the text file for each one" in body


def test_the_sample_unit_is_made_by_the_pipeline_and_keeps_nothing(tmp_path, monkeypatch):
    import glob

    from fastapi.testclient import TestClient
    from pypdf import PdfReader

    from notes_after_midterms.api import create_app

    before = set(glob.glob("/tmp/notes-sample-*"))
    response = TestClient(create_app()).get("/sample")
    assert response.status_code == 200, response.text
    assert response.content[:5] == b"%PDF-"
    assert response.headers["cache-control"] == "no-store"
    open(tmp_path / "sample.pdf", "wb").write(response.content)
    text = "".join((page.extract_text() or "") for page in PdfReader(str(tmp_path / "sample.pdf")).pages)
    assert "Contents" in text
    assert "3.1" in text and "3.3" in text
    assert set(glob.glob("/tmp/notes-sample-*")) == before, "the sample's temporary directory was not deleted"


def test_the_upload_page_points_at_the_sample():
    from fastapi.testclient import TestClient

    from notes_after_midterms.api import create_app

    body = TestClient(create_app()).get("/upload").text
    assert 'href="/sample"' in body
    assert "See a sample unit" in body


def _plain_upload_body(page_ids=("n01", "n02", "n03", "n04", "n05", "n06"), section="3.1"):
    """The same pages, with the text arriving as plain lines instead of sidecars."""
    import base64
    import json
    from pathlib import Path

    fixtures = Path(__file__).resolve().parents[1] / "fixtures"
    pages = []
    for page_id in page_ids:
        side = json.loads((fixtures / "notes" / f"{page_id}.json").read_text())
        text = "\n".join(line["text"] for line in side["lines"] if line["text"].strip())
        pages.append({"name": f"{page_id}.png",
                      "image_b64": base64.b64encode((fixtures / "notes" / f"{page_id}.png").read_bytes()).decode(),
                      "text": text})
    return {"sections": [section], "pages": pages}


def test_plain_text_pages_produce_the_same_sheet_as_sidecars(tmp_path):
    from fastapi.testclient import TestClient
    from pypdf import PdfReader

    from notes_after_midterms.api import create_app

    client = TestClient(create_app())
    plain = client.post("/upload", json=_plain_upload_body())
    assert plain.status_code == 200, plain.text
    sidecar = client.post("/upload", json=_upload_body())
    assert sidecar.status_code == 200, sidecar.text

    def sheet_text(content):
        (tmp_path / "sheet.pdf").write_bytes(content)
        reader = PdfReader(str(tmp_path / "sheet.pdf"))
        return "\n".join((page.extract_text() or "") for page in reader.pages)

    plain_text = sheet_text(plain.content)
    assert plain_text == sheet_text(sidecar.content)
    assert "A single-node tree has height 0. (p.4)" in plain_text


def test_a_text_file_with_the_wrong_number_of_lines_is_refused_with_both_numbers():
    from fastapi.testclient import TestClient

    from notes_after_midterms.api import create_app

    body = _plain_upload_body(("n01",))
    lines = body["pages"][0]["text"].count("\n") + 1
    body["pages"][0]["text"] = body["pages"][0]["text"] + "\none line too many"
    response = TestClient(create_app()).post("/upload", json=body)
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert "n01" in detail
    assert f"has {lines + 1} lines" in detail and f"shows {lines} lines" in detail


def _phone_photo_body(page_ids=("n01", "n02", "n03", "n04", "n05", "n06"), long_edge=2000):
    """The pages as a browser sends them after the downscale step, from a phone's size.

    Each fixture page is blown up to 3024x4032 first, which is what an iPhone writes,
    and then scaled to the long edge the upload page uses and re-encoded as JPEG. That
    is the exact path a photo takes on its way into a request, so a sheet made from
    these is the sheet a phone would produce.
    """
    import base64
    import io
    import json
    from pathlib import Path

    from PIL import Image

    fixtures = Path(__file__).resolve().parents[1] / "fixtures"
    pages = []
    for page_id in page_ids:
        side = json.loads((fixtures / "notes" / f"{page_id}.json").read_text())
        with Image.open(fixtures / "notes" / f"{page_id}.png") as opened:
            photo = opened.convert("RGB").resize((3024, 4032), Image.LANCZOS)
        width, height = photo.size
        scale = min(1.0, long_edge / max(width, height))
        photo = photo.resize((max(1, round(width * scale)), max(1, round(height * scale))), Image.LANCZOS)
        buffer = io.BytesIO()
        photo.save(buffer, "JPEG", quality=85)
        pages.append({"name": f"{page_id}.jpg",
                      "image_b64": base64.b64encode(buffer.getvalue()).decode(),
                      "text": side})
    return {"sections": ["3.1"], "pages": pages}


def test_photos_downscaled_the_way_the_page_does_it_make_the_same_sheet(tmp_path):
    """The downscale is the thing that makes a set of photos fit in one request.

    The host refuses a body over 4.5 MB at the edge, so this is measured as a body
    size and as the sheet, together: a smaller request that produced a different sheet
    would be a worse trade than a refusal.
    """
    import json

    from fastapi.testclient import TestClient

    from notes_after_midterms.api import create_app

    client = TestClient(create_app())
    shrunk = _phone_photo_body()
    body = json.dumps(shrunk)
    assert len(body) < 4_000_000, f"a six-page body of {len(body)} bytes would be refused at the edge"
    response = client.post("/upload", json=shrunk)
    assert response.status_code == 200, response.text
    assert response.content == client.post("/upload", json=_upload_body()).content


def test_a_page_photo_is_read_the_way_the_camera_meant_it():
    """A phone records the turn as a tag, and the layout pass only sees pixels."""
    import io

    from pathlib import Path

    from PIL import Image

    from notes_after_midterms.api import _page_image

    page = Path(__file__).resolve().parents[1] / "fixtures" / "notes" / "n01.png"
    with Image.open(page) as opened:
        upright = opened.convert("RGB")
    sideways = upright.rotate(90, expand=True)          # stored landscape
    exif = sideways.getexif()
    exif[274] = 6                                        # ... to be shown turned back upright
    buffer = io.BytesIO()
    sideways.save(buffer, "JPEG", quality=88, exif=exif.tobytes())

    turned = _page_image(buffer.getvalue(), "n01")
    with Image.open(io.BytesIO(turned)) as result:
        assert result.size == upright.size, "the page was left on its side"


def test_bytes_that_are_not_an_image_are_refused_with_a_reason():
    import base64

    from fastapi.testclient import TestClient

    from notes_after_midterms.api import create_app

    body = _upload_body(page_ids=("n01",))
    body["pages"][0]["image_b64"] = base64.b64encode(b"ftypheic not an image").decode()
    response = TestClient(create_app(), raise_server_exceptions=False).post("/upload", json=body)
    assert response.status_code == 422, response.text
    detail = response.json()["detail"]
    assert "n01" in detail and "JPEG and PNG" in detail and "HEIC" in detail


def test_the_upload_page_downscales_before_it_sends_and_refuses_an_oversized_body():
    from fastapi.testclient import TestClient

    from notes_after_midterms.api import create_app

    body = TestClient(create_app()).get("/upload").text
    assert "const MAX_EDGE = 2000;" in body
    assert "const MAX_BODY = 4000000;" in body
    assert "imageOrientation: \"from-image\"" in body
    assert "canvas.toBlob(resolve, \"image/jpeg\", 0.85)" in body
    assert "too large to send in one request" in body
    assert "response.status === 413" in body
    assert "scaled down in the browser" in body


def test_two_pages_with_the_same_name_do_not_overwrite_each_other(monkeypatch):
    """A Files app or a cloud drive hands you "image.jpg" twice.

    Each page was written to a path built from its own file name, so the second photo
    replaced the first inside the request, and the sheet came back built from one of
    them with a 200.
    """
    import base64
    import json
    from pathlib import Path

    from fastapi.testclient import TestClient

    import notes_after_midterms.api as api_module
    from notes_after_midterms.api import create_app

    fixtures = Path(__file__).resolve().parents[1] / "fixtures" / "notes"
    pages = []
    for page_id in ("n01", "n02"):
        pages.append({"name": "page.png",
                      "image_b64": base64.b64encode((fixtures / f"{page_id}.png").read_bytes()).decode(),
                      "text": json.loads((fixtures / f"{page_id}.json").read_text())})

    # What the pipeline is handed, read at the moment it is handed over: the request's
    # own directory is deleted before the response comes back.
    handed = {}
    real_ingest = api_module.ingest_all

    def recorder(settings, **kwargs):
        handed["images"] = [Path(page["png"]).read_bytes() for page in kwargs["pages"]]
        return real_ingest(settings, **kwargs)

    monkeypatch.setattr(api_module, "ingest_all", recorder)
    response = TestClient(create_app()).post("/upload", json={"sections": ["2.1"], "pages": pages})
    assert response.status_code == 200, response.text
    assert len(handed["images"]) == 2
    assert handed["images"][0] != handed["images"][1], "the second photo overwrote the first"
    assert handed["images"][0] == (fixtures / "n01.png").read_bytes()
    assert handed["images"][1] == (fixtures / "n02.png").read_bytes()


def test_a_photo_that_gives_no_lines_is_refused_instead_of_a_sheet_from_the_book():
    """The sheet is written from the textbook whether or not the pages contributed.

    So a blank photo with a real page's text used to come back as the same sheet as the
    real page: nothing in the request had noticed that none of it was used.
    """
    import base64
    import io
    import json
    from pathlib import Path

    from fastapi.testclient import TestClient
    from PIL import Image

    from notes_after_midterms.api import create_app

    fixtures = Path(__file__).resolve().parents[1] / "fixtures" / "notes"
    blank = io.BytesIO()
    Image.new("RGB", (1000, 1400), "white").save(blank, "PNG")
    body = {"sections": ["3.1"], "pages": [{
        "name": "blank.png",
        "image_b64": base64.b64encode(blank.getvalue()).decode(),
        "text": json.loads((fixtures / "n01.json").read_text()),
    }]}
    response = TestClient(create_app()).post("/upload", json=body)
    assert response.status_code == 422, response.text
    detail = response.json()["detail"]
    assert "none of your pages could be used" in detail
    assert "nothing was written" in detail


def test_the_upload_page_refuses_two_pages_with_the_same_name():
    from fastapi.testclient import TestClient

    from notes_after_midterms.api import create_app

    body = TestClient(create_app()).get("/upload").text
    assert "function duplicateStems(rows)" in body
    assert "cannot be told apart" in body
    assert "problems.length > 0" in body


def test_the_upload_page_selects_a_section_before_the_first_press():
    """The button answered "pick at least one section" to a first press.

    The page marked the row of data that /sections returned, not the option in the
    list, so nothing was selected and the first attempt always failed.
    """
    from fastapi.testclient import TestClient

    from notes_after_midterms.api import create_app

    body = TestClient(create_app()).get("/upload").text
    assert "function selectDefaultSection(sectionId)" in body
    assert "[...sectionsEl.options].find(o => o.value === sectionId)" in body
    assert "if (first) selectDefaultSection(first.section_id);" in body
    assert "if (first) first.selected = true;" not in body


def test_the_upload_page_names_the_text_file_it_paired_and_the_ones_it_dropped():
    """The two things a person cannot see on this page, and the two that go wrong."""
    from fastapi.testclient import TestClient

    from notes_after_midterms.api import create_app

    body = TestClient(create_app()).get("/upload").text
    assert "function unmatchedTexts(rows)" in body
    assert "no photo and will not be used" in body
    assert "goEl.disabled = rows.length === 0 || problems.length > 0;" in body
    assert "IMG_0001.jpg with IMG_0001.txt" in body
    assert "'<span class=\"ok\">text: ' + r.text.name + '</span>'" in body


def test_the_upload_page_leaves_the_sheet_as_a_link_and_keeps_its_url():
    from fastapi.testclient import TestClient

    from notes_after_midterms.api import create_app

    body = TestClient(create_app()).get("/upload").text
    assert 'id="sheet"' in body
    assert "document.body.appendChild(a);" in body
    assert "tap to open or download" in body
    # The object URL must outlive the link that points at it.
    assert "URL.revokeObjectURL(sheetUrl);" in body
    assert "a.click();\n  URL.revokeObjectURL(url);" not in body


def test_a_hostile_page_name_is_a_label_and_not_a_path():
    from notes_after_midterms.api import _page_label

    assert _page_label("n01.png") == "n01"
    assert "/" not in _page_label("../../etc/passwd.png")
    assert ".." not in _page_label("../../etc/passwd.png")
    assert "/" not in _page_label("a/../../b.png")
    assert "\x00" not in _page_label("a\x00b.png")
    assert len(_page_label("x" * 300 + ".png")) <= 48
    assert _page_label("") == "page"
    assert _page_label("...") == "page"


def test_a_page_name_that_could_not_be_a_file_name_still_makes_a_sheet():
    """A 300 character name raised OSError and a null byte raised ValueError: both 500."""
    import base64
    import json
    from pathlib import Path

    from fastapi.testclient import TestClient

    from notes_after_midterms.api import create_app

    fixtures = Path(__file__).resolve().parents[1] / "fixtures" / "notes"
    image = base64.b64encode((fixtures / "n01.png").read_bytes()).decode()
    text = json.loads((fixtures / "n01.json").read_text())
    client = TestClient(create_app(), raise_server_exceptions=False)
    plain = client.post("/upload", json={"sections": ["3.1"], "pages": [
        {"name": "n01.png", "image_b64": image, "text": text}]})
    assert plain.status_code == 200

    for name in ("x" * 300 + ".png", "a\x00b.png", "../../etc/passwd.png", "..png", ""):
        response = client.post("/upload", json={"sections": ["3.1"], "pages": [
            {"name": name, "image_b64": image, "text": text}]})
        assert response.status_code == 200, (name, response.text)
        assert response.content == plain.content, name


def test_a_section_asked_for_twice_is_written_once():
    import base64
    import json
    from pathlib import Path

    from fastapi.testclient import TestClient

    from notes_after_midterms.api import create_app

    fixtures = Path(__file__).resolve().parents[1] / "fixtures" / "notes"
    page = {"name": "n01.png",
            "image_b64": base64.b64encode((fixtures / "n01.png").read_bytes()).decode(),
            "text": json.loads((fixtures / "n01.json").read_text())}
    client = TestClient(create_app())
    once = client.post("/upload", json={"sections": ["3.1"], "pages": [page]})
    twice = client.post("/upload", json={"sections": ["3.1", "3.1"], "pages": [page]})
    assert once.status_code == 200 and twice.status_code == 200
    assert twice.content == once.content, "the section was written into the sheet twice"


def test_a_section_the_textbook_does_not_have_is_refused_by_name():
    """It used to blame the pages: "the pages produced no citable lines"."""
    import base64
    import json
    from pathlib import Path

    from fastapi.testclient import TestClient

    from notes_after_midterms.api import create_app

    fixtures = Path(__file__).resolve().parents[1] / "fixtures" / "notes"
    page = {"name": "n01.png",
            "image_b64": base64.b64encode((fixtures / "n01.png").read_bytes()).decode(),
            "text": json.loads((fixtures / "n01.json").read_text())}
    response = TestClient(create_app()).post("/upload", json={"sections": ["9.9"], "pages": [page]})
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert "no section 9.9" in detail
    assert "2.1" in detail and "3.3" in detail
    assert "no citable lines" not in detail



def test_a_refusal_names_every_page_whose_text_needs_checking():
    """One bad page per round trip meant three uploads for a six-page set."""
    import base64
    import json
    from pathlib import Path

    from fastapi.testclient import TestClient

    from notes_after_midterms.api import create_app

    fixtures = Path(__file__).resolve().parents[1] / "fixtures" / "notes"
    pages = []
    for page_id in ("n01", "n02", "n03"):
        side = json.loads((fixtures / f"{page_id}.json").read_text())
        text = "\n".join(line["text"] for line in side["lines"] if line["text"].strip())
        pages.append({"name": f"{page_id}.png",
                      "image_b64": base64.b64encode((fixtures / f"{page_id}.png").read_bytes()).decode(),
                      "text": text + "\none line too many"})
    response = TestClient(create_app()).post("/upload", json={"sections": ["3.1"], "pages": pages})
    assert response.status_code == 422, response.text
    detail = response.json()["detail"]
    assert detail.startswith("3 pages need their text checked.")
    for page_id in ("n01", "n02", "n03"):
        assert f"the text for {page_id} has" in detail
    # the general advice is said once, not once per page
    assert detail.count("with no wrapping") == 1


def test_one_bad_page_still_reads_as_one_page():
    import base64
    import json
    from pathlib import Path

    from fastapi.testclient import TestClient

    from notes_after_midterms.api import create_app

    fixtures = Path(__file__).resolve().parents[1] / "fixtures" / "notes"
    side = json.loads((fixtures / "n01.json").read_text())
    text = "\n".join(line["text"] for line in side["lines"] if line["text"].strip())
    page = {"name": "n01.png",
            "image_b64": base64.b64encode((fixtures / "n01.png").read_bytes()).decode(),
            "text": text + "\none line too many"}
    response = TestClient(create_app()).post("/upload", json={"sections": ["3.1"], "pages": [page]})
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail.startswith("the text for n01 has")
    assert "pages need their text checked" not in detail
