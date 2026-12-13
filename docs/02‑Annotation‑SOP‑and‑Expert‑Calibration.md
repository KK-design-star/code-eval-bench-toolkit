# Annotation SOP and Expert Calibration
> Objective: Ensure consistent 8‑dimension scoring across annotators and evaluation batches.
> Core principle: **Scores without traceable evidence are invalid**. Agreement metrics such as κ are required before scaling annotation volume.

## 1. Annotation workflow
1. Read objective hard‑metric outputs first: diff statistics, lint, F2P/P2P, regression flags. These are factual pre‑computed results and establish context.
2. Inspect final diff: identify modified files and scope of changes to build intuition for D1 / D6 / D7.
3. Replay trajectory step‑by‑step: examine pre‑edit exploration actions (D2), planning content (D3), tool‑call failures (D4), recovery behavior after test failures (D5).
4. Score each of the eight dimensions. For every deducted point, record corresponding trajectory step numbers as supporting evidence. Full‑score entries do not require evidence notes.
5. Assign one primary tag and supplementary secondary tags from a predefined tag vocabulary. Do not invent custom labels.
6. Flag conflicting cases (PASS with soft score <50, or FAIL with soft score ≥85) for later review, adding a short conflict description.

Prohibited practices:
- Do not view LLM‑judge scores before manual labeling (prevents contamination).
- Do not reference scores from other parallel annotations.
- Avoid lenient scoring based on prior global impressions of model quality. Blind annotation is required to reliably measure judge bias.

## 2. Double‑annotation and calibration
- Double‑label requirement: 100% double‑annotation for initial batches; may reduce to 20% spot‑check after stable agreement is achieved.
- Agreement metric: per‑dimension Cohen’s κ for the three‑point scale {0, 1, 2}. Implemented in `scripts/agreement.py`.

| κ Value | Interpretation | Required Action |
|---|---|---|
| ≥0.6 | Acceptable agreement | Safe to scale annotation and automate scoring. |
| 0.4–0.6 | Marginal agreement | Hold calibration meetings to resolve divergent cases; revise anchor wording and re‑run pilot annotations. |
| <0.4 | Insufficient agreement | Freeze scaling activities. Revise rubric criteria and re‑run pilot trials. |

Calibration meeting agenda (regular periodic review):
1. Review samples exhibiting large human‑human score delta.
2. Vote and document resolutions for ambiguous edge‑case trajectories.
3. Sync updated wording back into rubric anchors and annotation documentation.

> Observation from our pilot dataset: overall κ reaches acceptable levels, yet dimensions D1 and D5 show marginal agreement. This indicates anchor boundaries remain ambiguous for those dimensions and would require refinement before large‑scale annotation.

## 3. Common annotation pitfalls (quality‑control checklist)
| # | Pitfall | Manifestation | Mitigation |
|---|---|---|---|
| 1 | Outcome halo effect | High test‑pass outcome inflates process‑dimension scores (D5/D6). | Enforce strict separation between outcome result and process evaluation. |
| 2 | Deduction without evidence | Points subtracted but no trajectory‑step evidence provided. | Tooling rejects incomplete annotation entries. |
| 3 | Multiple penalties for one root cause | A single defect simultaneously penalized across multiple dimensions. | Assign penalty to one primary dimension; mention secondary observations only in comments. |
| 4 | Penalizing necessary large modifications | Large diff automatically assigned low D6 score regardless of necessity. | Judge based on whether changes are functionally required, not raw modification size. |
| 5 | Ignoring regression damage | Only inspect F2P pass status and overlook PASS_TO_PASS regression. | Regression metrics must feed into D7 assessment. |
| 6 | Inventing custom tags | Using labels outside predefined vocabulary. | Restrict annotation template to fixed‑dropdown tag options. |
| 7 | Manual modification of pre‑computed hard metrics | Annotators alter objective factual fields. | Hard‑metric fields are locked; only scripts may update them. |
| 8 | Penalizing for unclear task descriptions | Reduce agent score when the original problem statement itself is ambiguous. | Tag as sample‑quality issue instead of deducting agent‑process points. |
| 9 | Inconsistent scoring for identical tasks | Large score variance across repeated sampling of identical task. | Prioritize these cases during double‑annotation spot‑checks. |
| 10 | Copy‑paste uniform scores | Identical score patterns across many consecutive trajectories. | Flag during spot‑checks, trigger re‑annotation when detected. |

## 4. Dispute‑resolution workflow
```

Annotator disagreement
→ Senior reviewer resolves according to literal rubric anchor text
→ Persistent disagreement escalates to joint review
→ Document case resolution (case id, dimension, arguments, final decision, anchor patch notes)
→ If anchor wording requires change: trigger formal rubric version‑update process described above.

```
Dispute cases act as implicit bug reports for rubric wording. When ≥5 similar disputes accumulate for a single dimension, the anchor text should be rewritten rather than resolving each case individually.

## 5. Annotation acceptance criteria
- Each trajectory has complete 8‑dimension scores; all point deductions carry supporting step‑level evidence; tags are selected from the predefined vocabulary.
- Spot‑check sampling applied during annotation batches.
- Batch acceptance threshold: double‑annotation κ ≥0.6, spot‑check agreement ≥85%.
- Artifact deliverables: annotated spreadsheet, agreement report, dispute‑resolution log.
