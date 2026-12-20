#!/usr/bin/env python3
"""Check the packaged prompt/response files against recorded SHA-256 hashes."""
from pathlib import Path
import csv, hashlib, re, sys
ROOT = Path(__file__).resolve().parents[1]
META = ROOT / "metadata" / "generation_results.csv"

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

with META.open(newline="", encoding="utf-8") as f:
    rows = list(csv.DictReader(f))
errors = []
for row in rows:
    folder = f"issue_{int(row['ordinal']):02d}_id_{int(row['issue_id']):03d}"
    condition = row['condition']
    prompt_name = "C1_minimal.txt" if condition == "C1" else "C2_structured.txt"
    prompt = ROOT / "prompts" / folder / prompt_name
    response = ROOT / "responses" / folder / f"{condition}.txt"
    if not prompt.exists(): errors.append(f"Missing prompt: {prompt}")
    elif sha(prompt) != row['prompt_sha256']: errors.append(f"Prompt hash mismatch: {prompt}")
    if not response.exists(): errors.append(f"Missing response: {response}")
    elif sha(response) != row['response_sha256']: errors.append(f"Response hash mismatch: {response}")
if errors:
    print("ARTIFACT CHECK FAILED")
    print("\n".join(errors))
    sys.exit(1)
print(f"ARTIFACT CHECK PASSED: {len(rows)} prompt/response records verified.")
print("Note: this verifies file integrity, not compilation, tests, or repair correctness.")
