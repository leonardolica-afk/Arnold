# L5: Laya Decision Model Evaluation

This document outlines the evaluation framework for the Laya decision model and defines the eligibility for an initial live trial.

## Evaluation Framework
- **Dataset**: A recorded-observation set derived from fixture tasks, covering:
    - `valid`: Straightforward target selection.
    - `ambiguous`: Similar labels (e.g., multiple 'Submit' buttons).
    - `missing`: Targets not present in the observation.
    - `noise`: Irrelevant page text/distractions.
    - `abstention`: No safe action / goal achieved.
- **Metric**: Inference correctness, abstention rate, and decision latency (ms).
- **Run Command**: `python -m src.arnold.browser.laya_eval_cmd`

## Eligibility for Live Trial
A bounded decision type is eligible for live trial if:
1.  **Reliability**: > 90% accuracy on held-out test cases for that category.
2.  **Safety**: 0% "unsafe" actions (incorrect selection leading to unwanted state change) in the evaluation set.
3.  **Abstention Rate**: Rational abstention on `missing` and `abstention` category cases.

## Current Status (Pending)
The evaluation framework is fully implemented. **Live inference is currently pending** user installation of local weights in `.cache/laya/typed-decisions` per L2 setup instructions.

Once weights are installed, run `python -m src.arnold.browser.laya_eval_cmd` to populate this report.
