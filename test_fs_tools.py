"""Unit tests for fs_tools.py.  Run: pytest -q"""

from pathlib import Path

import pytest

import fs_tools as t
from llm_file_assistant import sandbox_arguments

RESUMES = Path(__file__).parent / "resumes"


@pytest.fixture
def txt(tmp_path: Path) -> Path:
    p = tmp_path / "cv.txt"
    p.write_text("Jane Roe\nSkills: Python, SQL\nBuilt python tools.\n")
    return p


# read_file ------------------------------------------------------------------
@pytest.mark.parametrize("name", ["resume_john_doe.pdf", "resume_aisha_khan.docx", "resume_rahul_verma.txt"])
def test_read_each_format(name):
    r = t.read_file(str(RESUMES / name))
    assert r["success"] and r["content"]
    assert r["metadata"]["name"] == name
    assert r["metadata"]["word_count"] > 20


def test_read_missing_file():
    r = t.read_file("does/not/exist.pdf")
    assert r == {"success": False, "error": "file not found: does/not/exist.pdf"}


def test_read_unsupported_type(tmp_path):
    p = tmp_path / "x.exe"
    p.write_bytes(b"\x00")
    assert "unsupported" in t.read_file(str(p))["error"]


def test_read_corrupt_pdf(tmp_path):
    p = tmp_path / "bad.pdf"
    p.write_text("not a pdf")
    r = t.read_file(str(p))
    assert r["success"] is False and "could not read" in r["error"]


# list_files -----------------------------------------------------------------
def test_list_all_and_filter():
    all_files = t.list_files(str(RESUMES))
    pdfs = t.list_files(str(RESUMES), "PDF")  # no dot, upper case
    assert len(all_files) == 8
    assert len(pdfs) == 3 and all(f["extension"] == ".pdf" for f in pdfs)
    assert {"name", "size_bytes", "modified"} <= set(pdfs[0])


def test_list_missing_dir():
    assert t.list_files("nope")[0]["success"] is False


# write_file -----------------------------------------------------------------
def test_write_creates_dirs(tmp_path):
    p = tmp_path / "a" / "b" / "summary.md"
    r = t.write_file(str(p), "# Hi")
    assert r["success"] and r["created"] and p.read_text() == "# Hi"
    assert t.write_file(str(p), "again")["created"] is False


def test_write_rejects_directory_and_binary(tmp_path):
    assert t.write_file(str(tmp_path), "x")["success"] is False
    assert t.write_file(str(tmp_path / "x.pdf"), "x")["success"] is False


# search_in_file -------------------------------------------------------------
def test_search_case_insensitive_with_context(txt):
    r = t.search_in_file(str(txt), "PYTHON")
    assert r["match_count"] == 2
    assert [m["line"] for m in r["matches"]] == [2, 3]
    assert "Skills" in r["matches"][0]["context"]


def test_search_no_match_and_empty_keyword(txt):
    assert t.search_in_file(str(txt), "Rust")["match_count"] == 0
    assert t.search_in_file(str(txt), " ")["success"] is False


def test_search_special_chars_are_literal(tmp_path):
    p = tmp_path / "c.txt"
    p.write_text("C++ and C# developer")
    assert t.search_in_file(str(p), "c++")["match_count"] == 1


# dispatcher + sandbox -------------------------------------------------------
def test_execute_tool_validation():
    assert "unknown tool" in t.execute_tool("delete_all", {})["error"]
    assert "missing" in t.execute_tool("read_file", {})["error"]
    assert "unexpected" in t.execute_tool("read_file", {"filepath": "x", "mode": "r"})["error"]


def test_sandbox_blocks_escape(tmp_path):
    assert isinstance(sandbox_arguments({"filepath": "../secret.txt"}, tmp_path), str)
    assert isinstance(sandbox_arguments({"filepath": "/etc/passwd"}, tmp_path), str)
    ok = sandbox_arguments({"directory": "resumes"}, tmp_path)
    assert ok["directory"] == str(tmp_path / "resumes")
