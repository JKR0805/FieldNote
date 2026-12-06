"""Table cell grids and their text rendering for retrieval."""

from fieldnote.schema import Cell, Table


def _grid(table: Table) -> list[list[str]]:
    grid = [["" for _ in range(table.n_cols)] for _ in range(table.n_rows)]
    for c in table.cells:
        grid[c.row][c.col] = c.text
    return grid


def render_table_text(table: Table) -> str:
    grid = _grid(table)
    if not grid:
        return ""
    has_header = any(c.is_header and c.row == 0 for c in table.cells)
    if not has_header:
        return "\n".join(" | ".join(row) for row in grid)
    header = grid[0]
    if len(grid) == 1:
        return " | ".join(header)
    lines = []
    for row in grid[1:]:
        parts = [f"{h}: {v}" for h, v in zip(header, row, strict=False) if v.strip()]
        lines.append("; ".join(parts))
    return "\n".join(lines)


def table_from_grid(block_id: str, grid: list[list[str]], header_rows: int = 1) -> Table:
    cells = [
        Cell(row=r, col=c, text=text, is_header=r < header_rows)
        for r, row in enumerate(grid)
        for c, text in enumerate(row)
    ]
    table = Table(
        block_id=block_id,
        n_rows=len(grid),
        n_cols=max((len(r) for r in grid), default=0),
        cells=cells,
        text_rendering="",
    )
    return table.model_copy(update={"text_rendering": render_table_text(table)})
