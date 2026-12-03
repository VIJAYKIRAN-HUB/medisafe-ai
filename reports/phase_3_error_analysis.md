# MediSafe AI — Phase 3: Clinical & Algorithmic Error Analysis Report

**Generated:** 2026-10-04  
**Project:** MediSafe AI — AI-Powered Medication Error & Drug Interaction Safety Copilot  
**Evaluated Set:** Held-out Test Set (N = 7,670)  
**Distribution:** TP = 2,335, TN = 1,530, FP = 3,593, FN = 212  

---

## 1. Executive Summary

This error analysis examines the structural, topological, and pharmacological characteristics of misclassifications produced by the Champion model on the held-out test fold.

In healthcare safety-screening systems:
- **False Negatives (Missed Interactions):** Constitute the primary clinical hazard. An alert is suppressed for a known FDA-documented interaction.
- **False Positives (False Alarms):** Constitute the primary usability hazard. Excessive false alarms induce clinician alert fatigue, leading to alert overrides.

---

## 2. Representative False Negatives (FN — Missed Clinical Interactions)

These are true known FDA interactions (`label = 1`) that the model failed to flag as alerts:

| Pair ID | Drug A | Drug B | Model Probability | Actual Outcomes (Post-Hoc Evidence) | Degree Sum | Max ATC Prefix | Failure Mechanism |
| :--- | :--- | :--- | :---: | :--- | :---: | :---: | :--- |
| `chloral hydrate||furoscix` | chloral hydrate | furoscix | **0.0278** | increase tachycardia... | 28 | 0 | Taxonomic Disparity (distinct anatomical classes) |
| `doxepin hydrochloride||tolazamide` | doxepin hydrochloride | tolazamide | **0.0460** | hypoglycemia|risk hypoglycemia... | 34 | 0 | Taxonomic Disparity (distinct anatomical classes) |
| `temozolomide||valproic acid` | temozolomide | valproic acid | **0.0548** | decrease drug exposure... | 150 | 0 | Taxonomic Disparity (distinct anatomical classes) |
| `abilify||famotidine` | abilify | famotidine | **0.0577** | decrease drug exposure... | 57 | 0 | Taxonomic Disparity (distinct anatomical classes) |
| `antipyrine||cesamet` | antipyrine | cesamet | **0.0588** | increase drug exposure... | 54 | 0 | Taxonomic Disparity (distinct anatomical classes) |
| `cefepime hydrochloride and dextrose||phylloquinone` | cefepime hydrochloride and dextrose | phylloquinone | **0.0608** | risk bleeding risk... | 30 | 2 | Combination Product Semantic Ambiguity |
| `temodar||valproic acid` | temodar | valproic acid | **0.0619** | decrease drug exposure... | 153 | 0 | Taxonomic Disparity (distinct anatomical classes) |
| `nilutamide||phylloquinone` | nilutamide | phylloquinone | **0.0645** | decrease bleeding risk|increase drug exposure... | 30 | 0 | Taxonomic Disparity (distinct anatomical classes) |
| `diclofenac potassium||diflunisal` | diclofenac potassium | diflunisal | **0.0681** | increase bleeding risk|increase gi bleeding... | 66 | 0 | Taxonomic Disparity (distinct anatomical classes) |
| `bismuth subsalicylate/metronidazole/tetracycline hydrochloride||busulfan` | bismuth subsalicylate/metronidazole/tetracycline hydrochloride | busulfan | **0.0740** | drug exposure... | 43 | 0 | Taxonomic Disparity (distinct anatomical classes) |

### Pharmacological Root Causes for False Negatives:
1. **Entity Sparsity (Low Degree Penalty):** Drugs with very few connections in the training fold (e.g. rare antineoplastics or orphan drugs) receive low prior scores because their training degrees are near zero.
2. **Cross-Class Metabolic Interactions:** Interactions mediated by specific CYP450 isoenzymes (e.g. CYP3A4, CYP2D6) between drugs from completely different organ systems (e.g. antifungal vs antiarrhythmic) have `max_atc_prefix_depth = 0`. Without explicit pharmacokinetic enzyme features, the model relies on degree alone.
3. **Combination Multi-Ingredient Formulations:** Multi-agent drugs (e.g. `carbidopa, levodopa and entacapone`) often have fragmented ATC codes in source ontologies, weakening taxonomic similarity scores.

---

## 3. Representative False Positives (FP — False Alarms / Plausible Interactions)

These are sampled-unobserved candidate pairs (`label = 0`) where the model assigned high interaction probability:

| Pair ID | Drug A | Drug B | Model Probability | Degree Sum | Same ATC L1 | Max ATC Prefix | Pharmacological Driver |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| `invokamet||xigduo` | invokamet | xigduo | **0.9824** | 43 | Yes | 7 | High Pharmacological Overlap (shared drug class) |
| `tramadol hcl||ultram er` | tramadol hcl | ultram er | **0.9609** | 64 | Yes | 7 | High Pharmacological Overlap (shared drug class) |
| `(r)-warfarin||warfarin` | (r)-warfarin | warfarin | **0.8808** | 789 | Yes | 7 | High-Degree Hub Attraction (e.g. Warfarin, Ketoconazole) |
| `(s)-warfarin||warfarin sodium` | (s)-warfarin | warfarin sodium | **0.7961** | 453 | Yes | 7 | High-Degree Hub Attraction (e.g. Warfarin, Ketoconazole) |
| `heparin sodium in sodium chloride||jantoven` | heparin sodium in sodium chloride | jantoven | **0.7957** | 243 | Yes | 4 | High Pharmacological Overlap (shared drug class) |
| `atorvastatin||zetia` | atorvastatin | zetia | **0.7955** | 251 | Yes | 4 | High Pharmacological Overlap (shared drug class) |
| `apri||estradiol` | apri | estradiol | **0.7624** | 240 | Yes | 3 | High Pharmacological Overlap (shared drug class) |
| `morphine||sumatriptan and naproxen sodium` | morphine | sumatriptan and naproxen sodium | **0.7556** | 149 | Yes | 3 | High Pharmacological Overlap (shared drug class) |
| `angiotensin ii||bisoprolol fumarate` | angiotensin ii | bisoprolol fumarate | **0.7468** | 283 | Yes | 2 | Organ System Co-occurrence |
| `estradiol||norethisterone` | estradiol | norethisterone | **0.7384** | 294 | Yes | 3 | High Pharmacological Overlap (shared drug class) |

### Pharmacological Root Causes for False Positives:
1. **Hub Attraction Bias:** High-degree hub drugs (e.g. Warfarin, Amiodarone, Ketoconazole) have hundreds of training connections. The model assigns higher prior risk whenever a hub is present.
2. **True Biological Plausibility (Open-World Hypothesis):** In the Positive-Unlabeled (PU) setting, `label = 0` denotes *unobserved in DailyMed*, not *pharmacologically safe*. Many False Positives involve drugs from the same therapeutic family (e.g. two QT-prolonging or CNS-depressant agents) where an unlabelled interaction is clinically plausible.

---

## 4. Representative True Positives (TP — High-Confidence Detected Interactions)

| Pair ID | Drug A | Drug B | Model Probability | Observed Clinical Outcomes | Degree Sum | ATC Prefix Depth |
| :--- | :--- | :--- | :---: | :--- | :---: | :---: |
| `alfuzosin||alfuzosin hydrochloride` | alfuzosin | alfuzosin hydrochloride | **0.9841** | drug exposure|hypotension|increase hypotensio... | 53 | 7 |
| `tramadol||tramadol hcl` | tramadol | tramadol hcl | **0.9835** | cns depression|decrease drug exposure|increas... | 174 | 7 |
| `naloxone||pentazocine and naloxone` | naloxone | pentazocine and naloxone | **0.9834** | increase respiratory depression|risk hyperten... | 148 | 7 |
| `abacavir||abacavir, lamivudine and zidovudine` | abacavir | abacavir, lamivudine and zidovudine | **0.9831** | increase drug exposure... | 54 | 7 |
| `tramadol||ultram er` | tramadol | ultram er | **0.9831** | decrease drug exposure|decrease serotonin syn... | 154 | 7 |

---

## 5. Representative True Negatives (TN — Correctly Suppressed Unobserved Pairs)

| Pair ID | Drug A | Drug B | Model Probability | Degree Sum | Max ATC Prefix Depth |
| :--- | :--- | :--- | :---: | :---: | :---: |
| `fenofibric acid||urokinase` | fenofibric acid | urokinase | **0.0232** | 19 | 0 |
| `escitalopram||omnitrope` | escitalopram | omnitrope | **0.0236** | 64 | 0 |
| `lazanda||st. john's wort` | lazanda | st. john's wort | **0.0237** | 54 | 2 |
| `albuterol sulate||zolpidem tartrate` | albuterol sulate | zolpidem tartrate | **0.0251** | 29 | 0 |
| `prograf||proleukin` | prograf | proleukin | **0.0272** | 72 | 2 |

---

## 6. Actionable Clinical Design Recommendations for MediSafe AI Copilot

1. **Tiered Alert Severity:**
   - Differentiate high-confidence alerts (probability $\ge 0.70$) from advisory warnings ($0.35 \le \text{probability} < 0.70$).
   - Show DailyMed documented outcome categories whenever an interaction is known.
2. **Explicit Uncertainty Indicator for Rare / Low-Degree Drugs:**
   - If `train_degree_sum < 10`, display an advisory tag: *"Low historical evidence in package insert corpus; proceed with clinical reference."*
3. **Mandatory Human-in-the-Loop Confirmation:**
   - As a safety decision-support copilot, predictions must mandate clinical review; never autonomously alter dosages or medications.
