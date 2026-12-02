# LLM File Assistant: tool calling over resume files

A command-line assistant where an LLM (Cohere **Command A**) reads, lists, searches and writes resume files by **calling Python tools**. The model chooses which tools to use and with what arguments. The script runs those tools locally and sends the results back to the model until it can answer.

```
You: Find resumes mentioning Python experience
  plan: I will list the resumes, then search each one for "Python".
  → list_files(directory='resumes')                                   ⟶ 8 file(s)
  → search_in_file(filepath='resumes/resume_john_doe.pdf', keyword='Python')   ⟶ 4 match(es)
  → search_in_file(filepath='resumes/resume_carlos_mendez.pdf', keyword='Python') ⟶ 0 match(es)
  ...
Assistant: 4 resumes mention Python: John Doe, Priya Sharma, Aisha Khan, Emily Watson ...
```

## Project layout

| File | Purpose |
|---|---|
| `fs_tools.py` | **Part A.** The four file-system tools, their JSON-Schema definitions (`TOOL_SCHEMAS`) and a validating dispatcher (`execute_tool`). |
| `llm_file_assistant.py` | **Part B.** Cohere integration and the agent (tool-calling) loop, with interactive and one-shot CLI modes. |
| `app.py` | Streamlit web UI: a chat that shows each tool call live, a sidebar file browser, resume upload, and viewing or downloading generated files. |
| `resumes/` | Sample data: 8 fictional resumes (3 PDF, 3 DOCX, 2 TXT). |
| `make_sample_data.py` | Regenerates the sample resumes. |
| `test_fs_tools.py` | Unit tests for the tools and the path sandbox. |
| `output/` | Created at runtime. Summaries and reports written by the assistant go here. |

## Setup

Requires Python 3.10+ and a Cohere API key (a free trial key works: https://dashboard.cohere.com/api-keys).

```bash
cd llm_assigment
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env               # then put your key in .env
# or: export COHERE_API_KEY=...
```

Optional: `python make_sample_data.py` regenerates `resumes/`, and `pytest -q` runs the tests.

## Usage

**Web UI:**

```bash
streamlit run app.py
```

This opens http://localhost:8501. Click an example or type a question. Each answer has a "🛠️ N tool call(s)" panel showing what the model called and the raw results. Files the assistant writes appear under **Generated files** in the sidebar, where you can open or download them.

**Terminal chat** (keeps context between questions; type `reset` to clear, `exit` to quit):

```bash
python llm_file_assistant.py
```

**One-off query:**

```bash
python llm_file_assistant.py "Read all resumes in the resumes folder"
python llm_file_assistant.py "Find resumes mentioning Python experience"
python llm_file_assistant.py "Create a summary file for resume_john_doe.pdf"
```

Options: `--quiet` hides the tool-call trace, `--model <id>` picks another Cohere model (or set `COHERE_MODEL`), and `--root <dir>` changes the folder the assistant can access.

More queries to try:
- "Which candidates have Kubernetes experience? Compare their years of experience."
- "List only the DOCX resumes with their sizes."
- "Write a shortlist for a backend Python role to output/shortlist.md, ranked with reasons."
- "Read resume_jane.pdf". The file doesn't exist, so watch the model recover by listing the folder.

## Part A: the tools (`fs_tools.py`)

Every tool returns JSON-serialisable data and **never raises**. Failures come back as `{"success": false, "error": "..."}` so the LLM can read the error and recover.

### `read_file(filepath: str) -> dict`
Extracts text from **PDF** (pypdf), **DOCX** (python-docx, including table cells), and **TXT/MD**.
```json
{"success": true,
 "content": "John Doe\nSenior Backend Engineer ...",
 "metadata": {"name": "resume_john_doe.pdf", "path": "resumes/resume_john_doe.pdf", "extension": ".pdf",
              "size_bytes": 1728, "size_human": "1.7 KB", "modified": "2026-12-02T08:48:54",
              "pages": 1, "char_count": 767, "word_count": 108}}
```
Handles missing files, directories, unsupported types, files over 20 MB, corrupt files and non-UTF-8 text. Image-only PDFs come back with a `warning`.

### `list_files(directory: str, extension: str = None) -> list`
Lists the files in a folder (not recursive; hidden files skipped), sorted by name. The extension filter is case-insensitive and the dot is optional (`".pdf"`, `"pdf"`, `"PDF"` all work).
```json
[{"name": "resume_aisha_khan.docx", "path": "resumes/resume_aisha_khan.docx", "extension": ".docx",
  "size_bytes": 37038, "size_human": "36.2 KB", "modified": "2026-12-02T08:48:54"}, ...]
```

### `write_file(filepath: str, content: str) -> dict`
Writes UTF-8 text, creates missing parent folders, and overwrites existing files. It refuses `.pdf`/`.docx` targets because it writes plain text.
```json
{"success": true, "path": "output/john_doe_summary.md", "bytes_written": 1342, "created": true}
```

### `search_in_file(filepath: str, keyword: str) -> dict`
Case-insensitive literal search, so `C++` and `C#` work. Returns each match with its line number and about 80 characters of context on each side.
```json
{"success": true, "file": "resume_john_doe.pdf", "keyword": "python", "match_count": 4,
 "matches": [{"line": 5, "position": 170, "match": "Python",
              "context": "...building scalable APIs and data pipelines in Python and Go. Experience Senior..."}]}
```

### Tool schemas and dispatch
`TOOL_SCHEMAS` describes each tool's name, description and JSON-Schema parameters, which is what the LLM sees. `execute_tool(name, args)` looks up the function in `TOOL_REGISTRY`, checks for missing or unknown arguments, and calls it.

## Part B: LLM integration (`llm_file_assistant.py`)

How the agent loop works:

1. The user's message is added to the conversation, along with a system prompt describing the workspace.
2. `co.chat(model, messages, tools=TOOL_SCHEMAS)` is called.
3. If the response contains **`tool_calls`**, each call is run locally (several can arrive in one step and run together). Each result goes back as a `role: "tool"` message linked by `tool_call_id`, and the loop returns to step 2.
4. If there are no tool calls, the model's text is the final answer.

Safety and robustness:
- **Path sandbox.** Every `filepath`/`directory` argument is resolved against the workspace root, and anything outside it (for example `../../etc/passwd` or absolute paths) is rejected before a tool runs.
- **Step limit.** A request may make at most 15 model round-trips, which prevents runaway loops.
- **Large results** are cut to 30k characters before being sent to the model.
- Invalid JSON arguments, unknown tools and API errors are reported instead of crashing.

To use a different provider, only `FileAssistant.ask` needs to change. The tools and schemas are provider-neutral: OpenAI and Anthropic accept the same JSON-Schema `parameters` and only wrap them differently.

## Demo video outline (2–3 min)

1. **(0:00) Intro, 15s.** Show the project layout and `resumes/` with its mix of PDF, DOCX and TXT files.
2. **(0:15) Tools, 30s.** Scroll through `TOOL_SCHEMAS` in `fs_tools.py` and run `pytest -q`.
3. **(0:45) Query 1, 30s.** Run `streamlit run app.py` (or the CLI), then ask "Read all resumes in the resumes folder". The trace shows `list_files` followed by parallel `read_file` calls.
4. **(1:15) Query 2, 30s.** Ask "Find resumes mentioning Python experience". The trace shows `search_in_file` running on each file, with match counts.
5. **(1:45) Query 3, 30s.** Ask "Create a summary file for resume_john_doe.pdf", then `cat output/john_doe_summary.md`.
6. **(2:15) Error recovery, 20s.** Ask "Read resume_jane.pdf". The model receives a "file not found" error, lists the folder and explains.

## Sample data

All resumes in `resumes/` are fictional and generated by `make_sample_data.py`. Four of them mention Python (John Doe, Priya Sharma, Aisha Khan, Emily Watson) and four don't, which makes the search demo easy to check.
