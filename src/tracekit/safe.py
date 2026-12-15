"""Protects exported CSV and Excel files against formula injection."""
from typing import Any, Dict, Iterable, List

DANGEROUS_START = ("=", "+", "-", "@", "\t", "\r")


def safe_cell(value: Any) -> Any:
    """Prefixes text that a spreadsheet would run as a formula with an apostrophe."""
    if isinstance(value, str) and value.startswith(DANGEROUS_START):
        return "'" + value
    return value


def safe_row(row: Iterable[Any]) -> List[Any]:
    """Applies safe_cell to every value of a row."""
    return [safe_cell(v) for v in row]


def safe_dict(row: Dict[str, Any]) -> Dict[str, Any]:
    """Applies safe_cell to every value of a dict row."""
    return {k: safe_cell(v) for k, v in row.items()}
