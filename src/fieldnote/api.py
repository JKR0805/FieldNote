"""Local single-user API. No authentication; bind to 127.0.0.1 only."""

from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, StringConstraints

from fieldnote.answer.pipeline import answer
from fieldnote.errors import ProviderTimeout
from fieldnote.runtime import Runtime
from fieldnote.schema import QueryResponse

VIEWER = Path(__file__).resolve().parents[2] / "viewer" / "index.html"


class QueryRequest(BaseModel):
    question: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)
    ]
    mode: Literal["text", "multimodal"] = "multimodal"


def create_app(runtime: Runtime | None) -> FastAPI:
    app = FastAPI(title="Fieldnote", docs_url=None, redoc_url=None)

    @app.get("/health")
    def health() -> dict[str, object]:
        return {"status": "ok", "indexes": runtime.index_counts if runtime else {}}

    @app.get("/documents")
    def documents() -> list[dict[str, object]]:
        rows = runtime.manifest if runtime else []
        return [
            {
                "doc_id": r.doc_id,
                "title": r.title,
                "publisher": r.publisher,
                "url": r.url,
                "pages": r.pages,
            }
            for r in rows
        ]

    @app.post("/query", response_model=QueryResponse)
    def query(req: QueryRequest) -> QueryResponse | JSONResponse:
        if runtime is None or not runtime.deps.searchers:
            return JSONResponse({"error": "index_not_ready"}, status_code=503)
        try:
            return answer(
                req.question, runtime.search_cfg, runtime.suff_cfg, req.mode, runtime.deps
            )
        except ProviderTimeout:
            return JSONResponse({"error": "provider_timeout"}, status_code=504)

    @app.get("/page/{doc_id}/{page_no}")
    def page(doc_id: str, page_no: int) -> FileResponse:
        p = runtime.deps.store.page(doc_id, page_no) if runtime else None
        if p is None or not p.image_path:
            raise HTTPException(404, "page not found")
        file = runtime.pages_root.joinpath(*p.image_path.split("/")) if runtime else None
        if file is None or not file.exists():
            raise HTTPException(404, "page image not found")
        return FileResponse(
            file,
            media_type="image/png",
            headers={
                "X-Page-Width-Pt": str(p.width),
                "X-Page-Height-Pt": str(p.height),
                "Access-Control-Expose-Headers": "X-Page-Width-Pt, X-Page-Height-Pt",
            },
        )

    @app.get("/", include_in_schema=False)
    def viewer() -> FileResponse:
        if not VIEWER.exists():
            raise HTTPException(404, "viewer not installed")
        return FileResponse(VIEWER, media_type="text/html")

    return app
