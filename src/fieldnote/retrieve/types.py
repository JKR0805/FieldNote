from typing import Protocol

from fieldnote.schema import Candidate


class Searcher(Protocol):
    source: str

    def search(self, query: str, k: int) -> list[Candidate]: ...
