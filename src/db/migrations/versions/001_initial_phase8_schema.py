"""Initial Phase 8 Database Schema

Revision ID: 001_initial_phase8_schema
Revises: None
Create Date: 2026-10-04 18:25:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = '001_initial_phase8_schema'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Users
    op.create_table(
        'users',
        sa.Column('id', sa.String(length=36), primary_key=True),
        sa.Column('email', sa.String(length=255), nullable=False),
        sa.Column('password_hash', sa.String(length=255), nullable=False),
        sa.Column('role', sa.String(length=32), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False, default=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)
    )
    op.create_index('ix_users_email', 'users', ['email'], unique=True)

    # 2. Analyses
    op.create_table(
        'analyses',
        sa.Column('id', sa.String(length=36), primary_key=True),
        sa.Column('user_id', sa.String(length=36), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('input_type', sa.String(length=32), nullable=False),
        sa.Column('status', sa.String(length=64), nullable=False),
        sa.Column('overall_status', sa.String(length=64), nullable=True),
        sa.Column('phase4_called', sa.Boolean(), nullable=False, default=False),
        sa.Column('phase4_eligible', sa.Boolean(), nullable=False, default=False),
        sa.Column('reason', sa.Text(), nullable=True),
        sa.Column('idempotency_key', sa.String(length=128), nullable=True),
        sa.Column('pipeline_processing_time_ms', sa.Float(), default=0.0),
        sa.Column('phase4_processing_time_ms', sa.Float(), default=0.0),
        sa.Column('total_time_ms', sa.Float(), default=0.0),
        sa.Column('pages_processed', sa.Integer(), default=1),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True)
    )
    op.create_index('ix_analyses_user_id', 'analyses', ['user_id'])
    op.create_index('ix_analyses_idempotency_key', 'analyses', ['idempotency_key'], unique=True)

    # 3. Medications
    op.create_table(
        'medications',
        sa.Column('id', sa.String(length=36), primary_key=True),
        sa.Column('analysis_id', sa.String(length=36), sa.ForeignKey('analyses.id', ondelete='CASCADE'), nullable=False),
        sa.Column('raw_text', sa.Text(), nullable=False),
        sa.Column('canonical_name', sa.String(length=255), nullable=True),
        sa.Column('display_name', sa.String(length=255), nullable=True),
        sa.Column('pubchem_cid', sa.String(length=64), nullable=True),
        sa.Column('atc_codes_json', sa.Text(), nullable=True),
        sa.Column('occurrence_count', sa.Integer(), default=1),
        sa.Column('strength', sa.String(length=128), nullable=True),
        sa.Column('frequency', sa.String(length=128), nullable=True),
        sa.Column('resolution_status', sa.String(length=32), default='RESOLVED'),
        sa.Column('resolution_confidence', sa.Float(), default=1.0),
        sa.Column('ocr_confidence', sa.Float(), nullable=True),
        sa.Column('source_type', sa.String(length=64), nullable=True),
        sa.Column('source_page', sa.Integer(), default=1),
        sa.Column('has_conflict', sa.Boolean(), default=False),
        sa.Column('requires_review', sa.Boolean(), default=False),
        sa.Column('review_reasons_json', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)
    )
    op.create_index('ix_medications_analysis_id', 'medications', ['analysis_id'])
    op.create_index('ix_medications_canonical_name', 'medications', ['canonical_name'])

    # 4. Findings
    op.create_table(
        'findings',
        sa.Column('id', sa.String(length=36), primary_key=True),
        sa.Column('analysis_id', sa.String(length=36), sa.ForeignKey('analyses.id', ondelete='CASCADE'), nullable=False),
        sa.Column('pair_id', sa.String(length=255), nullable=False),
        sa.Column('drug_a_raw', sa.String(length=255), nullable=False),
        sa.Column('drug_b_raw', sa.String(length=255), nullable=False),
        sa.Column('drug_a_canonical', sa.String(length=255), nullable=False),
        sa.Column('drug_b_canonical', sa.String(length=255), nullable=False),
        sa.Column('decision', sa.String(length=64), nullable=False),
        sa.Column('confidence', sa.String(length=64), nullable=False),
        sa.Column('evidence_status', sa.String(length=64), nullable=False),
        sa.Column('model_probability', sa.Float(), nullable=True),
        sa.Column('requires_professional_review', sa.Boolean(), default=True),
        sa.Column('explanation_summary', sa.Text(), default=''),
        sa.Column('clinical_evidence_json', sa.Text(), nullable=True),
        sa.Column('why_flagged_json', sa.Text(), nullable=True),
        sa.Column('uncertainty_notes_json', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)
    )
    op.create_index('ix_findings_analysis_id', 'findings', ['analysis_id'])
    op.create_index('ix_findings_pair_id', 'findings', ['pair_id'])

    # 5. Review Items
    op.create_table(
        'review_items',
        sa.Column('id', sa.String(length=36), primary_key=True),
        sa.Column('analysis_id', sa.String(length=36), sa.ForeignKey('analyses.id', ondelete='CASCADE'), nullable=False),
        sa.Column('candidate_id', sa.String(length=64), nullable=True),
        sa.Column('raw_text', sa.Text(), nullable=False),
        sa.Column('status', sa.String(length=32), nullable=False),
        sa.Column('reason', sa.Text(), nullable=False),
        sa.Column('candidates_json', sa.Text(), nullable=True),
        sa.Column('source_page', sa.Integer(), default=1),
        sa.Column('review_status', sa.String(length=32), default='PENDING_REVIEW', nullable=False),
        sa.Column('assigned_to_id', sa.String(length=36), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)
    )
    op.create_index('ix_review_items_analysis_id', 'review_items', ['analysis_id'])
    op.create_index('ix_review_items_review_status', 'review_items', ['review_status'])

    # 6. Review Actions
    op.create_table(
        'review_actions',
        sa.Column('id', sa.String(length=36), primary_key=True),
        sa.Column('review_item_id', sa.String(length=36), sa.ForeignKey('review_items.id', ondelete='CASCADE'), nullable=False),
        sa.Column('reviewer_id', sa.String(length=36), sa.ForeignKey('users.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('action', sa.String(length=32), nullable=False),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)
    )
    op.create_index('ix_review_actions_review_item_id', 'review_actions', ['review_item_id'])
    op.create_index('ix_review_actions_reviewer_id', 'review_actions', ['reviewer_id'])

    # 7. Analysis Files
    op.create_table(
        'analysis_files',
        sa.Column('id', sa.String(length=36), primary_key=True),
        sa.Column('analysis_id', sa.String(length=36), sa.ForeignKey('analyses.id', ondelete='CASCADE'), nullable=False),
        sa.Column('original_filename', sa.String(length=255), nullable=False),
        sa.Column('content_type', sa.String(length=128), nullable=False),
        sa.Column('size_bytes', sa.Integer(), nullable=False),
        sa.Column('sha256_hash', sa.String(length=64), nullable=False),
        sa.Column('storage_reference', sa.String(length=512), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)
    )
    op.create_index('ix_analysis_files_analysis_id', 'analysis_files', ['analysis_id'])
    op.create_index('ix_analysis_files_sha256_hash', 'analysis_files', ['sha256_hash'])

    # 8. Audit Events
    op.create_table(
        'audit_events',
        sa.Column('id', sa.String(length=36), primary_key=True),
        sa.Column('event_id', sa.String(length=36), nullable=False),
        sa.Column('event_type', sa.String(length=64), nullable=False),
        sa.Column('user_id', sa.String(length=36), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('analysis_id', sa.String(length=36), sa.ForeignKey('analyses.id', ondelete='SET NULL'), nullable=True),
        sa.Column('ip_address', sa.String(length=64), nullable=True),
        sa.Column('timestamp_utc', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('metadata_json', sa.Text(), nullable=True)
    )
    op.create_index('ix_audit_events_event_id', 'audit_events', ['event_id'], unique=True)
    op.create_index('ix_audit_events_event_type', 'audit_events', ['event_type'])
    op.create_index('ix_audit_events_user_id', 'audit_events', ['user_id'])
    op.create_index('ix_audit_events_analysis_id', 'audit_events', ['analysis_id'])


def downgrade() -> None:
    op.drop_table('audit_events')
    op.drop_table('analysis_files')
    op.drop_table('review_actions')
    op.drop_table('review_items')
    op.drop_table('findings')
    op.drop_table('medications')
    op.drop_table('analyses')
    op.drop_table('users')
