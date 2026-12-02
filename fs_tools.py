"""File-system tools for an LLM resume assistant.

Every tool returns plain JSON-serialisable data (dicts / lists) so the result
can be passed straight back to an LLM as a tool result. Tools never raise:
failures are reported as ``{"success": False, "error": "..."}`` so the model
can read the error and recover (e.g. retry with a corrected path).

Supported document formats for reading: .pdf, .txt, .md, .docx

Tools
-----
read_file(filepath)                    -> dict
list_files(directory, extension=None)  -> list[dict]
write_file(filepath, content)          -> dict
search_in_file(filepath, keyword)      -> dict

``TOOL_SCHEMAS`` describes the tools in JSON-Schema form for LLM function
calling, and ``TOOL_REGISTRY`` maps tool names to the Python callables.
"""

from __future__ import annotations

import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

TEXT_EXTENSIONS = {".txt", ".md", ".csv", ".json"}
SUPPORTED_EXTENSIONS = TEXT_EXTENSIONS | {".pdf", ".docx"}
MAX_FILE_BYTES = 20 * 1024 * 1024  # refuse to parse files larger than 20 MB
CONTEXT_CHARS = 80  # characters of context shown on each side of a match
MAX_MATCHES = 50


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _error(message: str, **extra: Any) -> dict:
    return {"success": False, "error": message, **extra}


def _file_metadata(path: Path) -> dict:
    stat = path.stat()
    return {
        "name": path.name,
        "path": str(path),
        "extension": path.suffix.lower(),
        "size_bytes": stat.st_size,
        "size_human": _human_size(stat.st_size),
        "modified": datetime.fromtimestamp(stat.st_mtime).isoformat(timespec="seconds"),
    }


def _human_size(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


def _normalise_extension(ext: str | None) -> str | None:
    if not ext:
        return None
    ext = ext.strip().lower()
    return ext if ext.startswith(".") else f".{ext}"


def _extract_pdf(path: Path) -> tuple[str, dict]:
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    pages = [page.extract_text() or "" for page in reader.pages]
    return "\n\n".join(pages).strip(), {"pages": len(reader.pages)}


def _extract_docx(path: Path) -> tuple[str, dict]:
    import docx

    document = docx.Document(str(path))
    lines = [p.text for p in document.paragraphs]
    # Resumes often put skills / dates in tables; include table text too.
    for table in document.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells if c.text.strip()]
            if cells:
                lines.append(" | ".join(cells))
    return "\n".join(lines).strip(), {"paragraphs": len(document.paragraphs)}


def _extract_text(path: Path) -> tuple[str, dict]:
    for encoding in ("utf-8", "latin-1"):
        try:
            return path.read_text(encoding=encoding).strip(), {"encoding": encoding}
        except UnicodeDecodeError:
            continue
    raise ValueError("could not decode text file")


def _load_text(path: Path) -> tuple[str, dict]:
    """Return (text, format-specific metadata) for a supported document."""
    ext = path.suffix.lower()
    if ext == ".pdf":
        return _extract_pdf(path)
    if ext == ".docx":
        return _extract_docx(path)
    if ext in TEXT_EXTENSIONS:
        return _extract_text(path)
    raise ValueError(
        f"unsupported file type '{ext}'. Supported: {', '.join(sorted(SUPPORTED_EXTENSIONS))}"
    )


def _check_readable(filepath: str) -> Path | dict:
    """Validate a path for reading; return a Path or an error dict."""
    if not filepath or not str(filepath).strip():
        return _error("filepath is empty")
    path = Path(filepath).expanduser()
    if not path.exists():
        return _error(f"file not found: {filepath}")
    if not path.is_file():
        return _error(f"not a file: {filepath}")
    if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
        return _error(
            f"unsupported file type '{path.suffix}'. "
            f"Supported: {', '.join(sorted(SUPPORTED_EXTENSIONS))}"
        )
    if path.stat().st_size > MAX_FILE_BYTES:
        return _error(f"file too large ({_human_size(path.stat().st_size)}): {filepath}")
    return path


# --------------------------------------------------------------------------- #
# Tools
# --------------------------------------------------------------------------- #
def read_file(filepath: str) -> dict:
    """Read a resume (PDF, TXT, DOCX) and return its text plus metadata.

    Returns:
        On success::

            {"success": True, "content": "...", "metadata": {
                "name", "path", "extension", "size_bytes", "size_human",
                "modified", "word_count", "char_count", ...format-specific}}

        On failure: ``{"success": False, "error": "..."}``
    """
    path = _check_readable(filepath)
    if isinstance(path, dict):
        return path
    try:
        text, extra = _load_text(path)
    except Exception as exc:  # corrupt PDF, bad DOCX zip, etc.
        return _error(f"could not read {path.name}: {exc}")

    metadata = _file_metadata(path) | extra
    metadata["char_count"] = len(text)
    metadata["word_count"] = len(text.split())
    result = {"success": True, "content": text, "metadata": metadata}
    if not text:
        result["warning"] = "no text could be extracted (the file may be scanned/image-only)"
    return result


def list_files(directory: str, extension: str | None = None) -> list[dict]:
    """List files in ``directory`` (non-recursive), optionally filtered by extension.

    Args:
        directory: Folder to list.
        extension: e.g. ".pdf" or "pdf". Case-insensitive. ``None`` lists all files.

    Returns:
        A list of ``{"name", "path", "extension", "size_bytes", "size_human", "modified"}``
        sorted by name. On failure, a single-element list holding an error dict
        (so the return type is always a list).
    """
    if not directory or not str(directory).strip():
        return [_error("directory is empty")]
    path = Path(directory).expanduser()
    if not path.exists():
        return [_error(f"directory not found: {directory}")]
    if not path.is_dir():
        return [_error(f"not a directory: {directory}")]

    ext = _normalise_extension(extension)
    try:
        entries = sorted(path.iterdir(), key=lambda p: p.name.lower())
    except PermissionError:
        return [_error(f"permission denied: {directory}")]

    return [
        _file_metadata(p)
        for p in entries
        if p.is_file()
        and not p.name.startswith(".")
        and (ext is None or p.suffix.lower() == ext)
    ]


def write_file(filepath: str, content: str) -> dict:
    """Write ``content`` to ``filepath`` (UTF-8), creating parent folders as needed.

    Overwrites the file if it exists.

    Returns:
        ``{"success": True, "path", "bytes_written", "created"}`` where ``created``
        is False when an existing file was overwritten; or an error dict.
    """
    if not filepath or not str(filepath).strip():
        return _error("filepath is empty")
    if content is None:
        return _error("content is None")
    path = Path(filepath).expanduser()
    if path.exists() and path.is_dir():
        return _error(f"path is a directory: {filepath}")
    if path.suffix.lower() in {".pdf", ".docx"}:
        return _error("write_file writes plain text; use a .txt or .md extension")
    try:
        existed = path.exists()
        path.parent.mkdir(parents=True, exist_ok=True)
        data = str(content).encode("utf-8")
        path.write_bytes(data)
    except OSError as exc:
        return _error(f"could not write {filepath}: {exc}")
    return {
        "success": True,
        "path": str(path),
        "bytes_written": len(data),
        "created": not existed,
    }


def search_in_file(filepath: str, keyword: str) -> dict:
    """Case-insensitive search for ``keyword`` in a document.

    Returns:
        ``{"success": True, "file", "keyword", "match_count", "matches": [
            {"line": int, "position": int, "context": "...surrounding text..."}]}``
        Line numbers are 1-based within the extracted text. Up to ``MAX_MATCHES``
        matches are returned; ``match_count`` is the true total.
    """
    if not keyword or not str(keyword).strip():
        return _error("keyword is empty")
    path = _check_readable(filepath)
    if isinstance(path, dict):
        return path
    try:
        text, _ = _load_text(path)
    except Exception as exc:
        return _error(f"could not read {path.name}: {exc}")

    pattern = re.compile(re.escape(keyword.strip()), re.IGNORECASE)
    line_starts = [0] + [m.end() for m in re.finditer("\n", text)]

    matches = []
    total = 0
    for m in pattern.finditer(text):
        total += 1
        if len(matches) >= MAX_MATCHES:
            continue
        start = max(0, m.start() - CONTEXT_CHARS)
        end = min(len(text), m.end() + CONTEXT_CHARS)
        snippet = " ".join(text[start:end].split())  # collapse whitespace/newlines
        prefix = "..." if start > 0 else ""
        suffix = "..." if end < len(text) else ""
        line_no = _line_number(line_starts, m.start())
        matches.append(
            {"line": line_no, "position": m.start(), "match": m.group(0),
             "context": f"{prefix}{snippet}{suffix}"}
        )

    return {
        "success": True,
        "file": path.name,
        "path": str(path),
        "keyword": keyword,
        "match_count": total,
        "matches": matches,
    }


def _line_number(line_starts: list[int], offset: int) -> int:
    lo, hi = 0, len(line_starts) - 1
    while lo < hi:  # binary search for the last line start <= offset
        mid = (lo + hi + 1) // 2
        if line_starts[mid] <= offset:
            lo = mid
        else:
            hi = mid - 1
    return lo + 1


# --------------------------------------------------------------------------- #
# Tool definitions for LLM function calling (JSON Schema)
# --------------------------------------------------------------------------- #
TOOL_SCHEMAS: list[dict] = [
    {
        "name": "read_file",
        "description": (
            "Read a resume or document (PDF, TXT, MD or DOCX) and return its full text "
            "content plus metadata (size, modified date, word count, pages)."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "filepath": {"type": "string", "description": "Path to the file, e.g. 'resumes/jane_smith.pdf'."}
            },
            "required": ["filepath"],
        },
    },
    {
        "name": "list_files",
        "description": (
            "List the files in a directory with name, path, size and modified date. "
            "Optionally filter by extension. Use this first to discover which files exist."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "directory": {"type": "string", "description": "Directory to list, e.g. 'resumes'."},
                "extension": {"type": "string", "description": "Optional extension filter such as '.pdf', '.txt' or '.docx'."},
            },
            "required": ["directory"],
        },
    },
    {
        "name": "write_file",
        "description": (
            "Write text content to a file (.txt or .md), creating parent directories if needed. "
            "Overwrites existing files. Use for summaries, reports and notes."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "filepath": {"type": "string", "description": "Destination path, e.g. 'summaries/jane_smith_summary.md'."},
                "content": {"type": "string", "description": "The full text to write."},
            },
            "required": ["filepath", "content"],
        },
    },
    {
        "name": "search_in_file",
        "description": (
            "Case-insensitive keyword search inside one document (PDF, TXT, MD or DOCX). "
            "Returns the number of matches and each match with surrounding context."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "filepath": {"type": "string", "description": "Path to the file to search."},
                "keyword": {"type": "string", "description": "Word or phrase to find, e.g. 'Python'."},
            },
            "required": ["filepath", "keyword"],
        },
    },
]

TOOL_REGISTRY: dict[str, Callable[..., Any]] = {
    "read_file": read_file,
    "list_files": list_files,
    "write_file": write_file,
    "search_in_file": search_in_file,
}


def execute_tool(name: str, arguments: dict) -> Any:
    """Dispatch a tool call by name, validating arguments. Never raises."""
    func = TOOL_REGISTRY.get(name)
    if func is None:
        return _error(f"unknown tool '{name}'. Available: {', '.join(TOOL_REGISTRY)}")
    schema = next(s for s in TOOL_SCHEMAS if s["name"] == name)
    allowed = set(schema["parameters"]["properties"])
    missing = [p for p in schema["parameters"]["required"] if p not in arguments]
    if missing:
        return _error(f"missing required argument(s): {', '.join(missing)}")
    unknown = set(arguments) - allowed
    if unknown:
        return _error(f"unexpected argument(s): {', '.join(sorted(unknown))}")
    try:
        return func(**arguments)
    except Exception as exc:  # defensive: tools already catch their own errors
        return _error(f"{name} failed: {exc}")


if __name__ == "__main__":  # tiny manual smoke test: python fs_tools.py [dir]
    import json
    import sys

    folder = sys.argv[1] if len(sys.argv) > 1 else "resumes"
    print(json.dumps(list_files(folder), indent=2))
