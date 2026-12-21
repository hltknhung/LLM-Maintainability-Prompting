# Blinded re-assessment package

This folder supports an independent second assessment of the 100 generated responses and a check of the statistics reported in the paper. It uses only the files already in this repository.

| File | Purpose | Who may open it |
|---|---|---|
| `blinded_items/R001.md` … `R100.md` | One response per file: SonarQube rule, original snippet, revised code. The prompt condition (C1/C2) and issue identity are hidden, and the order is shuffled with the fixed seed `blinded-review-v1`. | Second rater |
| `second_rater_sheet.csv` | Rating sheet: one row per item, columns `label` (A, P or R) and `note`. | Second rater |
| `blinding_key.csv` | Maps each item to its issue and condition. | Analyst only, **after** rating is finished |
| `original_labels.csv` | The original reviewer's A/P/R label for each issue and condition (to be filled in from the study records). | Analyst |
| `second_assessment_llm.csv` | Completed blinded second assessment by an LLM (see below), one label and justification per item. | Anyone |
| `analyze_labels.py` | Checks that the original labels reproduce the paper's tables and statistics, and computes agreement with the second rater. | Analyst |

## Instructions for the second rater

1. Do not open `blinding_key.csv`, `original_labels.csv`, the `prompts/` folder, or the `responses/` folder.
2. For each item, judge only the code shown. Ask four questions:
   - Does the change address the reported SonarQube rule?
   - Does it preserve behavior and exception semantics?
   - Does it keep interfaces and change scope intact?
   - Does it improve the code rather than merely suppress the warning?
3. Record one label in `second_rater_sheet.csv`:
   - **A (Acceptable):** plausible issue-specific improvement; no evident serious defect in the available code context.
   - **P (Partial):** potential improvement with incompleteness, uncertainty, or a substantial quality concern.
   - **R (Rejected):** clear behavior/interface defect, unconvincing warning workaround, or otherwise unacceptable change.
4. Do not use an LLM for the rating, so that this assessment is fully independent of the original LLM-assisted review. Add a short note for every P or R.

## Analysis

From the repository root (Python 3.8 or later, standard library only):

```bash
python review/analyze_labels.py                 # original labels must print MATCHES THE MANUSCRIPT
python review/analyze_labels.py --second-rater  # agreement: raw %, Cohen's kappa, weighted kappa
```

The second command also prints a sentence with the agreement figures that can be inserted into the paper.

## Completed LLM-based second assessment

`second_assessment_llm.csv` contains a second assessment of all 100 items, carried out on 21 December 2026 by Claude Opus 5.5 (Anthropic, model ID `claude-opus-5-5`) acting as a single, independent rater. Each item was judged from `blinded_items/` against the rubric above. A whitespace-insensitive diff between the original snippet and the response was used as a reading aid, and the full item file was consulted where the diff alone was insufficient. Every label has a one-line justification. The file was fixed before unblinding; its SHA-256 hash is

`8806c915bbb6c479230fb1feb2b816001fa297ffd3bd4cf78d42fcfbf1920fe0`

Limitations to keep in mind:
- The assessor is an LLM, not a human expert.
- It had read the manuscript, so it knew the original review's aggregate results and the three case examples described there, although not the label of any individual response.
- The original review's per-response labels are not part of this repository, so item-level agreement (Cohen's kappa) cannot be computed. Only the aggregate results can be compared.

Reproduce its statistics with:

```bash
python review/analyze_labels.py --assessment review/second_assessment_llm.csv
```
