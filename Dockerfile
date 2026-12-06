FROM python:3.11-slim
WORKDIR /app
COPY pyproject.toml ./
COPY src ./src
COPY viewer ./viewer
COPY configs ./configs
COPY CORPUS_MANIFEST.csv ./
RUN pip install --no-cache-dir . fastapi uvicorn rank-bm25 qdrant-client litellm sentence-transformers
EXPOSE 8000
CMD ["fieldnote", "serve", "--host", "0.0.0.0", "--port", "8000"]
