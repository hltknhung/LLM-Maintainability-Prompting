# LLM-Based Software Maintainability Issue Resolution: Research Artifact

This repository contains the experimental materials for the study comparing a minimal prompt (C1) and a constraint-based prompt (C2) for 50 real-world Java maintainability issues using `openai/gpt-oss-120b` through the Groq API.

## Contents

```text
LLM-Maintainability-Prompting/
├── README.md
├── data/
│   ├── issue_manifest.csv
│   └── original_code/             # 50 supplied Java snippets
├── prompts/                       # C1 and C2 prompts for each issue
├── responses/                     # 100 generated response text files
├── metadata/
│   ├── generation_results.csv
│   ├── campaign_config.json
│   └── attempts.jsonl
├── scripts/
│   ├── verify_artifact.py
│   └── sonar_batch_v3.py
└── review/                        # blinded re-assessment package and statistics
    ├── README.md
    ├── blinded_items/             # 100 shuffled responses, prompt condition hidden
    ├── blinding_key.csv
    ├── second_assessment_llm.csv  # labels and justifications of the second assessment
    ├── second_rater_sheet.csv     # empty sheet for a further independent rater
    ├── original_labels.csv        # template for per-response labels of the original review
    └── analyze_labels.py
```

## Experimental materials

- **50 issues** selected from the maintainability-issue dataset associated with Nunes et al.
- **100 prompt files:** one C1 minimal prompt and one C2 structured prompt per issue.
- **100 generated responses:** the text outputs returned for the two conditions.
- **Generation metadata:** campaign configuration, request-attempt records, model identifiers, generation settings, timestamps, status fields, and SHA-256 hashes.

The C1 prompt asks the model to fix the specified SonarQube issue and return the complete revised Java code. C2 adds explicit constraints concerning behavior and side-effect preservation, minimal change scope, compatibility with surrounding code, and avoidance of new compilation, test, or maintainability problems. The exact prompt wording is retained in the corresponding files under `prompts/`.

## Generation configuration

The main campaign used `openai/gpt-oss-120b` through the Groq API with temperature 0, a maximum of 8,192 completion tokens, medium reasoning effort, and one response per issue-condition. Requests were stateless and did not use conversation history or model tools. The generation metadata records `validation_status=NOT_TESTED`. Successful response generation must not be interpreted as successful compilation, testing, or repair.

## File integrity check

Run the following command from the repository root using Python 3.8 or later:

```bash
python scripts/verify_artifact.py
```

The script checks the SHA-256 hashes of all 100 prompt and response files against `metadata/generation_results.csv`. This check verifies file integrity only; it does not reproduce the model generation or establish repair correctness.

## Inspection-based assessment and statistics

The `review/` folder contains a blinded package for independent re-assessment of all 100 responses, together with the labels and one-line justifications of the blinded second assessment reported in the paper. To reproduce the statistics of that assessment (label counts, paired discordances, exact McNemar test, Newcombe confidence interval, and rule-level counts), run:

```bash
python review/analyze_labels.py --assessment review/second_assessment_llm.csv
```

See `review/README.md` for the rubric, the blinding procedure, and the instructions for a further independent rater.

## Technical validation script limitation

`scripts/sonar_batch_v3.py` is included as a record of the SonarQube batch-validation procedure. The supplied source archive did not include its imported `validate_repairs.py` dependency. Therefore, this script is **not standalone and cannot be executed from this repository as packaged**. The full generation driver and some supporting validation modules were also not present in the supplied archive. The repository consequently preserves the available experimental materials but does not claim that the complete experiment can be rerun end-to-end from this package.

## Source data and redistribution

The original Java snippets were obtained from the replication materials associated with Nunes et al. Before making this repository public, verify that the upstream dataset licence and terms permit redistribution of the snippets. If redistribution is not permitted, remove `data/original_code/` and provide a link and instructions for obtaining the source snippets from the original dataset. The original GitHub repositories are not included in this repository.

## Sensitive information

Raw API response JSON files are intentionally not included. They contained additional provider response fields, including model-reasoning content, which is not required for inspecting the generated code. No API credentials should be added to this repository.

## Reproducibility and interpretation

The repository includes the prompts, generated response text, issue manifest, and generation metadata needed to inspect the paired prompt comparison. The available package does not include every original execution script or all dependencies needed to reproduce the project-level build, test, and SonarQube validation pipeline. The paper reports these technical validation outcomes separately and with the limitations described in the manuscript.

## Citation

If you use these materials, please cite the accompanying paper: *An Empirical Evaluation of Prompting Strategies for LLM-Based Software Maintainability Issue Resolution*. Add the final conference bibliographic details and DOI here once available.

## License

No new licence is asserted for third-party source snippets. The repository maintainer should select and add an appropriate licence for original scripts and documentation only after checking the rights associated with all included materials.
