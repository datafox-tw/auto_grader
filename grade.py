#!/usr/bin/env python3
"""
Automated grading script for student homework submissions.
Reads HW1, HW2, HW3 directories, extracts content per student,
sends to Gemini API for disambiguation scoring (0-2), and writes JSONL output.
"""

import os
import re
import json
import time
import sys
from pathlib import Path
from dotenv import load_dotenv

# Load env
load_dotenv(Path(__file__).parent / ".env")

import fitz  # PyMuPDF
from google import genai
from google.genai import types
from openai import OpenAI
import argparse

# ── Config ────────────────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).parent
HW_DIRS = ["HW1", "HW2", "HW3"]
PROMPT_PATH = BASE_DIR / "prompt.md"

# Default models
DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"
DEFAULT_OPENAI_MODEL = "gpt-4o"

# API Keys
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "")

# Regex: first alphanumeric token (student ID), e.g. b11502061 or r13922a03
STUDENT_ID_RE = re.compile(r'^([a-zA-Z][a-zA-Z0-9]{7,})', re.IGNORECASE)
# Name between # and first ( or _NTU or _number — capture Chinese+ASCII name
NAME_RE = re.compile(r'#_([^_]+?)(?:_\d|_\()', re.UNICODE)
NAME_RE2 = re.compile(r'#_(.+?)\s*\(', re.UNICODE)


def parse_filename(filename: str):
    """Extract student_id and name from filename."""
    base = Path(filename).name
    # student id
    sid_match = STUDENT_ID_RE.match(base)
    student_id = sid_match.group(1).lower() if sid_match else "unknown"

    # name: between first # and first ( — handles "b13902071#_張存億 (CHANG TSUN-YI)_..."
    name_match = NAME_RE2.search(base)
    if name_match:
        name = name_match.group(1).strip().strip('_').strip()
    else:
        # fallback: everything between # and  next underscore
        nm = NAME_RE.search(base)
        name = nm.group(1).strip() if nm else "unknown"

    return student_id, name


def read_text_file(path: Path) -> str:
    """Read plain text files (txt, md, html)."""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except Exception as e:
        return f"[Error reading {path.name}: {e}]"


def extract_pdf_text(path: Path) -> str:
    """Extract text from PDF using PyMuPDF. Falls back to a note if empty."""
    try:
        doc = fitz.open(str(path))
        pages = []
        for page in doc:
            pages.append(page.get_text())
        doc.close()
        text = "\n".join(pages).strip()
        if not text:
            return f"[PDF {path.name}: no extractable text — possibly scanned image]"
        return text
    except Exception as e:
        return f"[Error extracting PDF {path.name}: {e}]"


def extract_content(path: Path) -> str:
    """Dispatch to appropriate extractor based on file extension."""
    ext = path.suffix.lower()
    if ext == ".pdf":
        return extract_pdf_text(path)
    elif ext in (".txt", ".md", ".html", ".htm"):
        return read_text_file(path)
    else:
        return f"[Unsupported file type: {path.name}]"


def collect_students(hw_dir: Path) -> dict:
    """
    Scan hw_dir, group files by student ID.
    Returns: {student_id: {"name": str, "files": [Path, ...]}}
    """
    students = {}
    for f in sorted(hw_dir.iterdir()):
        if f.name.startswith(".") or f.is_dir():
            continue
        sid, name = parse_filename(f.name)
        if sid == "unknown":
            print(f"  [WARN] Could not parse student ID from: {f.name}")
            continue
        if sid not in students:
            students[sid] = {"name": name, "files": []}
        students[sid]["files"].append(f)
        # update name if longer (more complete)
        if len(name) > len(students[sid]["name"]):
            students[sid]["name"] = name
    return students


def build_student_document(student_id: str, info: dict) -> str:
    """Combine all files for a student into one text document."""
    parts = [f"=== Student: {info['name']} ({student_id}) ===\n"]
    for fpath in info["files"]:
        parts.append(f"\n--- File: {fpath.name} ---\n")
        parts.append(extract_content(fpath))
    return "\n".join(parts)


def _parse_retry_delay(err_str: str) -> int:
    """Parse retryDelay seconds from a 429 error message string."""
    m = re.search(r'retryDelay["\s:]*["\']?(\d+)s', err_str)
    if m:
        return int(m.group(1)) + 5
    m2 = re.search(r'retry in ([\d.]+)s', err_str)
    if m2:
        return int(float(m2.group(1))) + 5
    return 30  # default fallback


def call_gemini(client: genai.Client, model: str, prompt_text: str, student_doc: str) -> dict:
    """
    Call Gemini API with the prompt + student content.
    Returns {"score": int, "feedback": str, "raw": str}
    """
    full_prompt = f"{prompt_text}\n\n---\n\n## Student Submission\n\n{student_doc}"

    for attempt in range(5):
        try:
            response = client.models.generate_content(
                model=model,
                contents=full_prompt,
                config=types.GenerateContentConfig(
                    thinking_config=types.ThinkingConfig(thinking_budget=8000) if "thinking" in model.lower() else None,
                    temperature=0.1,
                ),
            )
            raw = response.text or ""
            score, feedback = parse_score_from_response(raw)
            return {"score": score, "feedback": feedback, "raw": raw}
        except Exception as e:
            err_str = str(e)
            is_quota = "429" in err_str or "RESOURCE_EXHAUSTED" in err_str
            if is_quota:
                if "PerDay" in err_str or "per_day" in err_str.lower() or "free_tier" in err_str.lower():
                    print(f"\n  ⚠️  DAILY QUOTA EXHAUSTED for {model} free tier.")
                    sys.exit(1)
                wait = _parse_retry_delay(err_str)
                print(f"    [Rate limit attempt {attempt+1}/5]: waiting {wait}s…")
                time.sleep(wait)
            else:
                wait = 10 * (attempt + 1)
                print(f"    [Gemini error attempt {attempt+1}/5]: {e} — retrying in {wait}s")
                time.sleep(wait)

    return {"score": -1, "feedback": f"Gemini API call ({model}) failed after 5 attempts.", "raw": ""}


def call_openai(client: OpenAI, model: str, prompt_text: str, student_doc: str) -> dict:
    """
    Call OpenAI API with the prompt + student content.
    Returns {"score": int, "feedback": str, "raw": str}
    """
    full_prompt = f"{prompt_text}\n\n---\n\n## Student Submission\n\n{student_doc}"

    for attempt in range(5):
        try:
            response = client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": "You are a helpful and precise teaching assistant grading student homework."},
                    {"role": "user", "content": full_prompt}
                ],
                temperature=0.1,
            )
            raw = response.choices[0].message.content or ""
            score, feedback = parse_score_from_response(raw)
            return {"score": score, "feedback": feedback, "raw": raw}
        except Exception as e:
            err_str = str(e)
            if "429" in err_str or "rate_limit" in err_str.lower():
                wait = 20 * (attempt + 1)
                print(f"    [OpenAI rate limit attempt {attempt+1}/5]: waiting {wait}s…")
                time.sleep(wait)
            else:
                wait = 10 * (attempt + 1)
                print(f"    [OpenAI error attempt {attempt+1}/5]: {e} — retrying in {wait}s")
                time.sleep(wait)

    return {"score": -1, "feedback": f"OpenAI API call ({model}) failed after 5 attempts.", "raw": ""}


def parse_score_from_response(raw: str) -> tuple[int, str]:
    """
    Extract score (0, 1, 2) from Gemini response.
    Searches for patterns like 'Score: 2', '**Score:** 1', etc.
    """
    # Try explicit score patterns first
    patterns = [
        r'[Ss]core[:\s*]*(\d)',
        r'\*\*[Ss]core\*\*[:\s]*(\d)',
        r'評分[:\s：]*(\d)',
        r'得分[:\s：]*(\d)',
        r'\b([012])\s*/\s*2\b',
    ]
    for p in patterns:
        m = re.search(p, raw)
        if m:
            score = int(m.group(1))
            if score in (0, 1, 2):
                return score, raw.strip()

    # Fallback: look for score as a standalone number near key words
    m = re.search(r'(?:assign|give|score|rating)[^\d]*([012])', raw, re.IGNORECASE)
    if m:
        return int(m.group(1)), raw.strip()

    return -1, raw.strip()  # -1 means parse failed


def grade_hw(hw_name: str, client, model: str, provider: str, prompt_text: str):
    """Grade all students in one HW directory and write JSONL."""
    hw_dir = BASE_DIR / hw_name
    out_path = BASE_DIR / f"{hw_name}.jsonl"

    if not hw_dir.exists():
        print(f"[SKIP] {hw_name} directory not found.")
        return

    print(f"\n{'='*60}")
    print(f"Processing {hw_name}  →  {out_path.name}")
    print(f"{'='*60}")

    students = collect_students(hw_dir)
    print(f"Found {len(students)} students.")

    # Load already-graded IDs to allow resume
    graded_ids = set()
    if out_path.exists() and out_path.stat().st_size > 0:
        with open(out_path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                    graded_ids.add(rec.get("student_id", ""))
                except json.JSONDecodeError:
                    pass
        print(f"  Resuming — already graded: {len(graded_ids)} students.")

    with open(out_path, "a", encoding="utf-8") as out_f:
        for idx, (sid, info) in enumerate(students.items(), 1):
            if sid in graded_ids:
                print(f"  [{idx}/{len(students)}] {sid} ({info['name']}) — SKIP (already graded)")
                continue

            print(f"  [{idx}/{len(students)}] {sid} ({info['name']}) — grading…", end=" ", flush=True)

            doc = build_student_document(sid, info)
            if provider == "openai":
                result = call_openai(client, model, prompt_text, doc)
            else:
                result = call_gemini(client, model, prompt_text, doc)

            record = {
                "hw": hw_name,
                "model": model,
                "student_id": sid,
                "name": info["name"],
                "score": result["score"],
                "ai_response": result["raw"],
            }

            out_f.write(json.dumps(record, ensure_ascii=False) + "\n")
            out_f.flush()

            score_str = str(result["score"]) if result["score"] >= 0 else "PARSE_ERR"
            print(f"score={score_str}")

            # Rate limiting: be polite to the API
            # Gemini free tier = 10 RPM (6s delay)
            # OpenAI tier 1+ typically allows much more, but let's keep a small delay
            delay = 6 if provider == "gemini" else 1
            time.sleep(delay)

    print(f"\n✓ {hw_name} done. Results in {out_path}")


def main():
    parser = argparse.ArgumentParser(description="Automated grading script using Gemini or OpenAI.")
    parser.add_argument("hws", nargs="*", help="HW directories to process (e.g. HW1 HW2). Defaults to all.")
    parser.add_argument("--provider", choices=["gemini", "openai"], default="gemini", help="LLM provider to use.")
    parser.add_argument("--model", help="Model name (e.g. gemini-2.5-flash, gpt-4o). Defaults based on provider.")
    args = parser.parse_args()

    # Determine provider and model
    provider = args.provider
    if provider == "gemini":
        model = args.model or DEFAULT_GEMINI_MODEL
        api_key = GEMINI_API_KEY
        if not api_key:
            print("ERROR: GEMINI_API_KEY not found in .env")
            sys.exit(1)
        client = genai.Client(api_key=api_key)
    else:
        model = args.model or DEFAULT_OPENAI_MODEL
        api_key = OPENAI_API_KEY
        if not api_key:
            print("ERROR: OPENAI_API_KEY not found in .env")
            sys.exit(1)
        client = OpenAI(api_key=api_key)

    print(f"Using Provider: {provider.upper()}, Model: {model}")

    prompt_text = PROMPT_PATH.read_text(encoding="utf-8")

    # Determine which HWs to grade
    targets = args.hws if args.hws else HW_DIRS
    for hw in targets:
        grade_hw(hw, client, model, provider, prompt_text)

    print("\n🎉 All done!")


if __name__ == "__main__":
    main()
