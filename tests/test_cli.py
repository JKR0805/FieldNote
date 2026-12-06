import shutil
from pathlib import Path

from typer.testing import CliRunner

from conftest import manifest_row, sha, write_manifest
from fieldnote.cli import app

runner = CliRunner()


def test_ingest_then_bm25_index(tmp_path: Path, digital_pdf: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    data = tmp_path / "data"
    (data / "pdfs").mkdir(parents=True)
    shutil.copy(digital_pdf, data / "pdfs" / "dig.pdf")
    m = write_manifest(tmp_path / "m.csv", [manifest_row("dig", sha(digital_pdf), 2)])
    monkeypatch.setenv("FIELDNOTE_DATA", str(data))
    r = runner.invoke(app, ["ingest", "--manifest", str(m), "--dpi", "72"])
    assert r.exit_code == 0 and '"status":"ok"' in r.output
    r = runner.invoke(app, ["index", "text", "--skip-dense"])
    assert r.exit_code == 0 and (data / "index" / "bm25.pkl").exists()


def test_eval_retrieval_exits_2_without_gold_questions(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    # Use an empty gold set so the result does not depend on the project's real gold data.
    (tmp_path / "gold").mkdir()
    (tmp_path / "gold" / "questions_dev.jsonl").write_text("")
    monkeypatch.setenv("FIELDNOTE_DATA", str(tmp_path))
    r = runner.invoke(app, ["eval", "retrieval", "configs/search_bm25.yaml"])
    assert r.exit_code == 2


def test_eval_holdout_refuses_unsealed(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    (tmp_path / "gold").mkdir()
    monkeypatch.setenv("FIELDNOTE_DATA", str(tmp_path))
    r = runner.invoke(app, ["eval", "retrieval", "configs/search_bm25.yaml", "--split", "holdout"])
    assert r.exit_code == 2 and "not sealed" in r.output
