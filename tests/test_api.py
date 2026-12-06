from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image

from answer_helpers import make_deps, reply
from fieldnote.answer.sufficiency import SufficiencyConfig
from fieldnote.api import create_app
from fieldnote.errors import ProviderTimeout
from fieldnote.retrieve.search import SearchConfig
from fieldnote.runtime import Runtime


def runtime(script, tmp_path: Path) -> Runtime:  # type: ignore[no-untyped-def]
    deps, _ = make_deps(script)
    (tmp_path / "d").mkdir(exist_ok=True)
    Image.new("RGB", (10, 10)).save(tmp_path / "d" / "0001.png")
    return Runtime(
        deps=deps,
        search_cfg=SearchConfig(use=["bm25"]),
        suff_cfg=SufficiencyConfig("both", 0.0),
        pages_root=tmp_path,
        index_counts={"bm25": 1},
    )


def test_health_query_and_page(tmp_path: Path) -> None:
    c = TestClient(create_app(runtime(lambda s, p: reply(), tmp_path)))
    assert c.get("/health").json() == {"status": "ok", "indexes": {"bm25": 1}}
    r = c.post("/query", json={"question": "max pressure?", "mode": "text"})
    assert r.status_code == 200 and r.json()["answer"] == "350 kPa" and not r.json()["abstained"]
    img = c.get("/page/d/1")
    assert img.status_code == 200 and img.headers["X-Page-Width-Pt"] == "612.0"
    assert c.get("/page/d/99").status_code == 404
    assert c.get("/page/..%2F..%2Fx/1").status_code == 404


def test_validation_and_errors(tmp_path: Path) -> None:
    c = TestClient(create_app(runtime(lambda s, p: reply(), tmp_path)))
    assert c.post("/query", json={"question": ""}).status_code == 422
    assert c.post("/query", json={"question": "   "}).status_code == 422
    assert c.post("/query", json={"question": "x" * 1001}).status_code == 422
    assert c.post("/query", json={"question": "q", "mode": "bogus"}).status_code == 422

    not_ready = TestClient(create_app(None))
    r = not_ready.post("/query", json={"question": "q"})
    assert r.status_code == 503 and r.json() == {"error": "index_not_ready"}

    def boom(s, p):  # type: ignore[no-untyped-def]
        raise ProviderTimeout("slow")

    assert (
        TestClient(create_app(runtime(boom, tmp_path)))
        .post("/query", json={"question": "q"})
        .status_code
        == 504
    )
