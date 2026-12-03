# MediSafe AI — Phase 10 Database Backup & Disaster Recovery Strategy

**Document:** `reports/phase_10_backup_strategy.md`  
**Date:** 2026-10-04  
**Status:** SPECIFIED & DOCUMENTED  
**Scope:** Relational Database (PostgreSQL), Audit Trail, and Controlled File Storage  

---

## 1. Executive Summary & Environment Scope

This document specifies the database backup, restoration, and disaster recovery strategy for MediSafe AI. It distinguishes between the local hackathon/evaluation environment and the target enterprise production configuration.

> **CRITICAL REALITY NOTICE**:
> Automated off-site backups are **documented specifications** for production readiness. In the local hackathon environment, synthetic demo data is recreated reproducibly via migration scripts and `scripts/seed_demo.py`. No claim of active multi-region HA or cloud backups is made for the local evaluation environment.

---

## 2. Hackathon & Local Evaluation Strategy

In development, local demonstration, and hackathon evaluation:
1. **Synthetic Data Policy**: All stored records (users, analyses, medications, review items) are 100% synthetic. Zero real patient information or PHI is stored.
2. **Deterministic Re-creation**:
   - Schema can be completely rebuilt from zero state at any time via:
     ```bash
     alembic upgrade head
     ```
   - Standard clinical demo scenarios can be re-seeded deterministically via:
     ```bash
     python scripts/seed_demo.py
     ```
3. **Local Database Fallback**: Development SQLite database (`data/medisafe_dev.db`) or local container PostgreSQL (`medisafe-postgres`) can be dropped and recreated in seconds without clinical data loss.

---

## 3. Production Enterprise Backup Strategy

For production deployment in a clinical or hospital setting:

### 3.1 PostgreSQL Backup Architecture
1. **Automated Daily Snapshots**:
   - Managed PostgreSQL (AWS RDS / GCP Cloud SQL / Azure Database for PostgreSQL).
   - Automated daily logical backups using `pg_dump` with encrypted storage (`AES-256`).
2. **Point-In-Time Recovery (PITR)**:
   - Continuous Write-Ahead Logging (WAL) archiving to durable object storage (e.g. S3 / GCS).
   - Recovery Point Objective (RPO): < 5 minutes.
   - Recovery Time Objective (RTO): < 30 minutes.
3. **Retention Schedule**:
   - Hourly transaction logs: Retained for 7 days.
   - Daily automated snapshots: Retained for 35 days.
   - Monthly compliance archives: Retained for 7 years (statutory clinical audit requirement).

### 3.2 Controlled File Storage Backup
1. **Prescription Binaries (`storage/prescriptions/`)**:
   - In cloud production, mapped to versioned, encrypted object storage (S3 bucket with cross-region replication).
   - Lifecycle policy: Immutable (WORM - Write Once, Read Many) to prevent tampering.

---

## 4. Restoration Testing & Verification Protocol

1. **Quarterly Restoration Drills**: Automated restoration of snapshot to an isolated staging database.
2. **Schema Integrity Check**: Execution of `alembic check` and table count audits.
3. **Integrity Validation**: SHA-256 hash recalculation across stored prescription binaries.
