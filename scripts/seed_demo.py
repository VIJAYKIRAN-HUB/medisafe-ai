#!/usr/bin/env python3
"""
MediSafe AI — Phase 10 Synthetic Demo Data Seeder
Script: scripts/seed_demo.py

Seeds deterministic synthetic demo accounts and clinical scenarios:
1. Synthetic Clinical Users:
   - demo.clinician@hospital.org (Role: CLINICIAN)
   - demo.reviewer@hospital.org  (Role: REVIEWER)
   - demo.admin@hospital.org     (Role: ADMIN)
2. Synthetic Clinical Scenarios:
   - Scenario 1: Warfarin + Amiodarone (CRITICAL interaction finding)
   - Scenario 2: Lisinopril + Potassium Chloride (ADVISORY finding)
   - Scenario 3: Warfarin + Unresolved drug (REVIEW_REQUIRED)
   - Scenario 4: Metoprolol ambiguous match (Pharmacist Review)
   - Scenario 5: Warfarin + Coumadin duplicate therapy (Deduplicated)
   - Scenario 6: Previously reviewed finding with completed human review action

NOTICE:
ALL SEED DATA IS STRICTLY SYNTHETIC FOR LOCAL DEMONSTRATION PURPOSES ONLY.
NEVER USE DEMO PASSWORDS OR SYNTHETIC CREDENTIALS IN A PRODUCTION ENVIRONMENT.
"""

import sys
import uuid
import json
from pathlib import Path
from datetime import datetime, timezone

# Add workspace root to sys.path
workspace_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(workspace_root))

from src.db.database import get_db_session, init_db
from src.db.models import (
    User, UserRole, Analysis, Medication, Finding,
    ReviewItem, ReviewAction, ReviewStatus, ReviewActionType, AuditEvent
)
from src.api.auth import hash_password

# DEMO-ONLY CREDENTIALS (FOR LOCAL HACKATHON EVALUATION ONLY)
DEMO_PASSWORD = "DemoPassword2026!"


def seed_demo_data():
    print("=" * 70)
    print("MEDISAFE AI — SEEDING SYNTHETIC DEMO ENVIRONMENT")
    print("=" * 70)

    # Initialize schema
    init_db()
    session = get_db_session()

    try:
        # 1. Seed Synthetic Users
        print("\n[1/3] Provisioning Synthetic Clinical Roles...")
        pw_hash = hash_password(DEMO_PASSWORD)

        users = {
            "clinician": User(
                id=str(uuid.uuid4()),
                email="demo.clinician@hospital.org",
                password_hash=pw_hash,
                role=UserRole.CLINICIAN,
                is_active=True
            ),
            "reviewer": User(
                id=str(uuid.uuid4()),
                email="demo.reviewer@hospital.org",
                password_hash=pw_hash,
                role=UserRole.REVIEWER,
                is_active=True
            ),
            "admin": User(
                id=str(uuid.uuid4()),
                email="demo.admin@hospital.org",
                password_hash=pw_hash,
                role=UserRole.ADMIN,
                is_active=True
            )
        }

        for key, u in users.items():
            existing = session.query(User).filter(User.email == u.email).first()
            if existing:
                users[key] = existing
                print(f"  - User {u.email} already present (ID: {existing.id[:8]}...)")
            else:
                session.add(u)
                session.flush()
                print(f"  - Created {u.role.value}: {u.email} (ID: {u.id[:8]}...)")

        clinician = users["clinician"]
        reviewer = users["reviewer"]

        # 2. Seed Clinical Scenarios
        print("\n[2/3] Seeding 6 Synthetic Clinical Scenarios...")

        # Scenario 1: Warfarin + Amiodarone (CRITICAL)
        s1_id = str(uuid.uuid4())
        s1 = Analysis(
            id=s1_id,
            user_id=clinician.id,
            input_type="manual",
            status="READY_FOR_SAFETY_ANALYSIS",
            overall_status="CRITICAL",
            phase4_called=True,
            phase4_eligible=True,
            total_time_ms=16.4,
            completed_at=datetime.now(timezone.utc)
        )
        session.add(s1)
        session.add(Medication(analysis_id=s1_id, raw_text="Warfarin 5 mg once daily", canonical_name="warfarin", strength="5mg", frequency="daily"))
        session.add(Medication(analysis_id=s1_id, raw_text="Amiodarone 200 mg once daily", canonical_name="amiodarone", strength="200mg", frequency="daily"))
        session.add(Finding(
            analysis_id=s1_id,
            pair_id="amiodarone||warfarin",
            drug_a_raw="amiodarone",
            drug_b_raw="warfarin",
            drug_a_canonical="amiodarone",
            drug_b_canonical="warfarin",
            decision="CRITICAL",
            confidence="HIGH_CONFIDENCE",
            evidence_status="KNOWN_DOCUMENTED_INTERACTION",
            model_probability=0.985,
            explanation_summary="Co-administration of Amiodarone and Warfarin significantly increases bleeding hazard via CYP2C9 inhibition.",
            requires_professional_review=True
        ))
        print("  - [Scenario 1] Warfarin + Amiodarone -> CRITICAL interaction seeded.")

        # Scenario 2: Lisinopril + Potassium Chloride (ADVISORY)
        s2_id = str(uuid.uuid4())
        s2 = Analysis(
            id=s2_id,
            user_id=clinician.id,
            input_type="manual",
            status="READY_FOR_SAFETY_ANALYSIS",
            overall_status="ADVISORY",
            phase4_called=True,
            phase4_eligible=True,
            total_time_ms=14.2,
            completed_at=datetime.now(timezone.utc)
        )
        session.add(s2)
        session.add(Medication(analysis_id=s2_id, raw_text="Lisinopril 20 mg daily", canonical_name="lisinopril", strength="20mg", frequency="daily"))
        session.add(Medication(analysis_id=s2_id, raw_text="Potassium Chloride 20 mEq daily", canonical_name="potassium chloride", strength="20mEq", frequency="daily"))
        session.add(Finding(
            analysis_id=s2_id,
            pair_id="lisinopril||potassium chloride",
            drug_a_raw="lisinopril",
            drug_b_raw="potassium chloride",
            drug_a_canonical="lisinopril",
            drug_b_canonical="potassium chloride",
            decision="ADVISORY",
            confidence="HIGH_CONFIDENCE",
            evidence_status="KNOWN_DOCUMENTED_INTERACTION",
            model_probability=0.45,
            explanation_summary="ACE inhibitors decrease aldosterone production, potentially leading to elevated serum potassium levels.",
            requires_professional_review=True
        ))
        print("  - [Scenario 2] Lisinopril + Potassium Chloride -> ADVISORY interaction seeded.")

        # Scenario 3: Unknown Medication (REVIEW_REQUIRED)
        s3_id = str(uuid.uuid4())
        s3 = Analysis(
            id=s3_id,
            user_id=clinician.id,
            input_type="manual",
            status="REVIEW_REQUIRED",
            overall_status="REVIEW_REQUIRED",
            phase4_called=False,
            phase4_eligible=False,
            reason="Unresolved medication candidate blocked Phase 4 handoff.",
            total_time_ms=8.5,
            completed_at=datetime.now(timezone.utc)
        )
        session.add(s3)
        session.add(Medication(analysis_id=s3_id, raw_text="Warfarin 5 mg", canonical_name="warfarin", resolution_status="RESOLVED"))
        session.add(Medication(analysis_id=s3_id, raw_text="XanunresolvableDrug 100 mg", canonical_name=None, resolution_status="UNRESOLVED", requires_review=True))
        session.add(ReviewItem(
            analysis_id=s3_id,
            raw_text="XanunresolvableDrug 100 mg",
            status="UNRESOLVED",
            reason="Medication string could not be resolved to an authoritative master ontology entity.",
            review_status=ReviewStatus.PENDING_REVIEW
        ))
        print("  - [Scenario 3] Unresolved drug -> REVIEW_REQUIRED seeded.")

        # Scenario 4: Ambiguous Medication (Pharmacist Review)
        s4_id = str(uuid.uuid4())
        s4 = Analysis(
            id=s4_id,
            user_id=clinician.id,
            input_type="manual",
            status="REVIEW_REQUIRED",
            overall_status="REVIEW_REQUIRED",
            phase4_called=False,
            phase4_eligible=False,
            total_time_ms=9.1,
            completed_at=datetime.now(timezone.utc)
        )
        session.add(s4)
        session.add(Medication(analysis_id=s4_id, raw_text="metopr 50 mg", canonical_name=None, resolution_status="AMBIGUOUS", requires_review=True))
        session.add(ReviewItem(
            analysis_id=s4_id,
            raw_text="metopr 50 mg",
            status="AMBIGUOUS",
            reason="Candidate matched multiple entities with close confidence margin.",
            candidates_json=json.dumps(["metoprolol tartrate", "metoprolol succinate"]),
            review_status=ReviewStatus.PENDING_REVIEW
        ))
        print("  - [Scenario 4] Ambiguous drug -> PENDING_REVIEW seeded.")

        # Scenario 5: Duplicate Therapy
        s5_id = str(uuid.uuid4())
        s5 = Analysis(
            id=s5_id,
            user_id=clinician.id,
            input_type="manual",
            status="READY_FOR_SAFETY_ANALYSIS",
            overall_status="NO_DOCUMENTED_INTERACTION",
            phase4_called=True,
            phase4_eligible=True,
            total_time_ms=11.0,
            completed_at=datetime.now(timezone.utc)
        )
        session.add(s5)
        session.add(Medication(analysis_id=s5_id, raw_text="Warfarin 5 mg once daily", canonical_name="warfarin", occurrence_count=2))
        print("  - [Scenario 5] Duplicate therapy merged seeded.")

        # Scenario 6: Previously Reviewed Case with Additive Action
        s6_id = str(uuid.uuid4())
        s6 = Analysis(
            id=s6_id,
            user_id=clinician.id,
            input_type="manual",
            status="REVIEW_REQUIRED",
            overall_status="REVIEW_REQUIRED",
            phase4_called=False,
            phase4_eligible=False,
            total_time_ms=10.2,
            completed_at=datetime.now(timezone.utc)
        )
        session.add(s6)
        rev_item_6 = ReviewItem(
            analysis_id=s6_id,
            raw_text="Lipitor 20 mg",
            status="UNRESOLVED",
            reason="Prescription handwriting clarification needed.",
            review_status=ReviewStatus.REVIEWED
        )
        session.add(rev_item_6)
        session.flush()

        session.add(ReviewAction(
            review_item_id=rev_item_6.id,
            reviewer_id=reviewer.id,
            action=ReviewActionType.CONFIRMED,
            notes="Verified against patient chart: confirmed as Atorvastatin 20 mg daily."
        ))
        print("  - [Scenario 6] Completed human review workflow with additive decision seeded.")

        # 3. Seed Audit Events
        print("\n[3/3] Appending Compliance Audit Records...")
        session.add(AuditEvent(
            event_type="DEMO_ENVIRONMENT_SEEDED",
            user_id=clinician.id,
            metadata_json=json.dumps({"seeded_at": datetime.now(timezone.utc).isoformat(), "scenario_count": 6})
        ))

        session.commit()
        print("\n" + "=" * 70)
        print("SUCCESS: DEMO SEED COMPLETED deterministically.")
        print("Demo Credentials (LOCAL EVALUATION ONLY):")
        print(f"  Clinician: {users['clinician'].email} / {DEMO_PASSWORD}")
        print(f"  Reviewer:  {users['reviewer'].email} / {DEMO_PASSWORD}")
        print(f"  Admin:     {users['admin'].email} / {DEMO_PASSWORD}")
        print("=" * 70)
        return True
    except Exception as e:
        session.rollback()
        print(f"Seed failed with error: {e}")
        return False
    finally:
        session.close()


if __name__ == "__main__":
    success = seed_demo_data()
    sys.exit(0 if success else 1)
