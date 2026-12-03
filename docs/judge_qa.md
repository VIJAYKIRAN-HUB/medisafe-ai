# MediSafe AI — Technical & Clinical Judge Q&A Guide

---

### Q1: What makes this different from a standard drug interaction checker?
> **Answer**: Traditional interaction checkers rely exclusively on rigid, static lookup tables that fail on complex multi-drug regimens, lack context-aware uncertainty classification, and often produce overwhelming alert fatigue. MediSafe AI couples an authoritative 17,042 DailyMed interaction census with a 23-feature gradient-boosted ML classifier that assesses interaction probabilities on unobserved pairs, backed by deterministic uncertainty classification and a non-destructive human review queue.

### Q2: Why use Machine Learning if you already have authoritative interaction tables?
> **Answer**: Authoritative tables only document studied, known drug pairs. Modern clinical polypharmacy introduces novel multi-drug regimens that have not been explicitly tested in clinical trials. Our ML model evaluates chemical structure properties, mechanism of action, ATC drug classification hierarchy, and pharmacological metabolic pathways (e.g. CYP450 enzyme competition) to predict interaction probabilities on unstudied pairs, while explicitly categorizing low-confidence cases for human review.

### Q3: How do you prevent AI hallucinations?
> **Answer**: We intentionally avoid using open-ended generative LLMs for clinical safety classification. Our pipeline is structured with a deterministic FDA DailyMed table, an audited 23-feature `HistGradientBoostingClassifier`, fixed decision thresholds (0.20 and 0.50), and an exact ontology of 3,346 pharmaceutical entities. If an extracted candidate does not match an ontological entity, the system refuses to guess.

### Q4: What happens if a medication name is unknown or unrecognized?
> **Answer**: The candidate is classified as `UNRESOLVED`. The Phase 5.6 aggregator forces `phase4_eligible = False`, completely blocking Phase 4 clinical execution. The analysis returns status `REVIEW_REQUIRED` and routes the unverified candidate to the licensed pharmacist review queue.

### Q5: What happens if OCR makes an error or a scanned image is blurry?
> **Answer**: If OCR character recognition confidence falls below threshold, or if fuzzy matching cannot resolve the candidate within strict distance margins, the candidate is categorized as `UNRESOLVED` or `AMBIGUOUS`. The system strictly prohibits automated clearance on ambiguous input.

### Q6: Why can't the system declare that a medication combination is "safe"?
> **Answer**: In pharmacology, absence of documented evidence is not proof of biological safety. Drug-drug interactions can emerge from individual patient genetics, renal impairment, or unstudied metabolic pathways. The system returns `NO_DOCUMENTED_INTERACTION` accompanied by a mandatory clinical disclaimer that professional medical judgment is required.

### Q7: How does the human review workflow work without corrupting the AI model?
> **Answer**: Human review is strictly additive. When a pharmacist investigates an unresolved candidate, their review action (`CONFIRMED`, `DISMISSED`, `NEEDS_MORE_INFORMATION`) is recorded in a separate `review_actions` table and appended to the compliance audit log. The original AI output remains permanently immutable, preserving full regulatory accountability.

### Q8: How do you protect sensitive patient information?
> **Answer**: We enforce strict data minimization: test environments use 100% synthetic data, prescription binaries are stored with generated random UUID filenames outside PostgreSQL, path traversal attacks are blocked by boundary checks, and credentials and PHI are scrubbed from operational logs.

### Q9: Can this system be immediately deployed in a hospital?
> **Answer**: MediSafe AI is a hackathon-ready release candidate designed for clinical decision support. Deployment in an institutional hospital environment would require formal clinical governance review, EHR integration via HL7/FHIR, and enterprise infrastructure provisioning (HIPAA BAA and multi-region high-availability PostgreSQL clusters).

### Q10: What prevents unauthorized access or URL tampering (IDOR)?
> **Answer**: All protected API endpoints enforce Role-Based Access Control and ownership validation. Clinicians are strictly restricted to analyses they authored (`analysis.user_id == current_user.id`); tampering with URL identifiers returns HTTP 403 Forbidden.

### Q11: How does the system scale?
> **Answer**: Digital PDF text extraction takes < 10ms and ML safety classification takes ~4ms. For high-volume scanned raster documents, the CPU-bound OCR engine can be offloaded to horizontal Celery/Redis worker queues with GPU acceleration.

### Q12: What is your biggest limitation?
> **Answer**: CPU-based OCR on scanned raster images takes 1.5–2.5 seconds per page, and complex cursive handwritten notes remain challenging for automated OCR, requiring human review intervention.

### Q13: What would you build next?
> **Answer**: Bi-directional EHR integration via SMART on FHIR, asynchronous Redis worker task queues for batch prescription scanning, and patient-specific genomic/renal profile integration.
