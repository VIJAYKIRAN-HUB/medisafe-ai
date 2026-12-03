# MediSafe AI — System Limitations & Boundary Disclosures

In adherence to healthcare technology ethics, transparent disclosure of system constraints and operational limitations is required.

---

## 1. Document Ingestion & Optical Character Recognition (OCR)

1. **Document Quality Sensitivity**:
   - Extraction accuracy depends heavily on input image resolution, lighting contrast, and skew angle.
   - Low-resolution raster scans (< 150 DPI) or heavy noise artifacts may trigger low confidence scores, resulting in `REVIEW_REQUIRED`.
2. **Handwritten Prescriptions & Cursive Notes**:
   - While EasyOCR provides character recognition on clear printed and typed fonts, complex handwritten cursive physician notes remain challenging.
   - **Safety Fail-Safe**: The system refuses to hallucinate drug names from ambiguous cursive text; unresolvable candidates are routed to the human review queue.
3. **CPU Execution Throughput**:
   - While digital PDF parsing executes in sub-10ms, raster image OCR on CPU takes 1.5 to 2.5 seconds per page. Discrete GPU acceleration or asynchronous Celery worker pools are required for enterprise document throughput.

---

## 2. Clinical Knowledge Base & Evidence Coverage

1. **Finite Entity Coverage**:
   - The master pharmaceutical catalog contains 3,346 canonical pharmaceutical entities. Experimental compounds, non-pharmacological herbal supplements, and brand names unmapped to active ingredients may trigger `UNRESOLVED`.
2. **Authoritative DailyMed Census Scope**:
   - The authoritative interaction table covers 17,042 validated pairwise interactions extracted from FDA DailyMed structured product labeling. Unstudied combinations are evaluated by machine learning.
3. **Machine Learning Negatives Are Not Proven Safe**:
   - An ML classification of `NO_DOCUMENTED_INTERACTION` indicates that the combination lacks documented evidence of severe adverse interaction in training sets; **it does not guarantee biological or clinical safety**.

---

## 3. Regulatory & Deployment Status

1. **Not a Certified Medical Device (SaMD)**:
   - MediSafe AI is a hackathon-ready clinical decision-support copilot.
   - It is **not** cleared under FDA 510(k), CE marked under EU MDR, or certified as medical device software.
2. **No Autonomous Clinical Actions**:
   - The system contains strictly zero autonomous prescribing, diagnosis, or dosage modification logic.
   - All outputs are assistive and mandate professional review by a licensed healthcare provider.
3. **Infrastructure Prerequisites for Production**:
   - The local hackathon release uses local container storage and development databases. Formal hospital deployment requires dedicated HIPAA Business Associate Agreements (BAAs), SOC2 Type II certification, and multi-region high-availability PostgreSQL clusters.
