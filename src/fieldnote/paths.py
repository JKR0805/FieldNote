"""Directory constants, relative to FIELDNOTE_DATA (default: data)."""

import os
from pathlib import Path


def data_dir() -> Path:
    return Path(os.environ.get("FIELDNOTE_DATA", "data"))


def pdfs_dir() -> Path:
    return data_dir() / "pdfs"


def pages_dir() -> Path:
    return data_dir() / "pages"


def page_image(image_path: str) -> Path:
    """Resolve a Page.image_path (POSIX, relative to the pages dir) to a local file."""
    return pages_dir().joinpath(*image_path.split("/"))


def parsed_dir() -> Path:
    return data_dir() / "parsed"


def vectors_dir() -> Path:
    return data_dir() / "vectors"


def index_dir() -> Path:
    return data_dir() / "index"


def gold_dir() -> Path:
    return data_dir() / "gold"
