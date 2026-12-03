"""Phase 11 Live Knowledge & Evidence Cache Schema

Revision ID: 002_live_evidence_cache
Revises: 001_initial_phase8_schema
Create Date: 2026-10-04 22:30:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = '002_live_evidence_cache'
down_revision: Union[str, None] = '001_initial_phase8_schema'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. External Drug Identity Cache (e.g. RxNorm)
    op.create_table(
        'external_drug_identity_cache',
        sa.Column('id', sa.String(length=36), primary_key=True),
        sa.Column('provider', sa.String(length=32), nullable=False),
        sa.Column('lookup_key', sa.String(length=255), nullable=False),
        sa.Column('normalized_name', sa.String(length=255), nullable=True),
        sa.Column('external_id', sa.String(length=64), nullable=True),
        sa.Column('payload_hash', sa.String(length=64), nullable=False),
        sa.Column('payload_json', sa.Text(), nullable=False),
        sa.Column('status', sa.String(length=32), nullable=False),
        sa.Column('retrieved_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)
    )
    op.create_index('ix_external_drug_identity_cache_provider', 'external_drug_identity_cache', ['provider'])
    op.create_index('ix_external_drug_identity_cache_lookup_key', 'external_drug_identity_cache', ['lookup_key'])
    op.create_index('ix_external_drug_identity_cache_external_id', 'external_drug_identity_cache', ['external_id'])
    op.create_index('ix_external_drug_identity_cache_expires_at', 'external_drug_identity_cache', ['expires_at'])
    op.create_index('ix_drug_identity_provider_key', 'external_drug_identity_cache', ['provider', 'lookup_key'])

    # 2. External Evidence Cache (e.g. openFDA)
    op.create_table(
        'external_evidence_cache',
        sa.Column('id', sa.String(length=36), primary_key=True),
        sa.Column('provider', sa.String(length=32), nullable=False),
        sa.Column('lookup_key', sa.String(length=255), nullable=False),
        sa.Column('evidence_type', sa.String(length=64), nullable=False),
        sa.Column('payload_hash', sa.String(length=64), nullable=False),
        sa.Column('payload_json', sa.Text(), nullable=False),
        sa.Column('status', sa.String(length=32), nullable=False),
        sa.Column('retrieved_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)
    )
    op.create_index('ix_external_evidence_cache_provider', 'external_evidence_cache', ['provider'])
    op.create_index('ix_external_evidence_cache_lookup_key', 'external_evidence_cache', ['lookup_key'])
    op.create_index('ix_external_evidence_cache_evidence_type', 'external_evidence_cache', ['evidence_type'])
    op.create_index('ix_external_evidence_cache_expires_at', 'external_evidence_cache', ['expires_at'])
    op.create_index('ix_evidence_provider_key_type', 'external_evidence_cache', ['provider', 'lookup_key', 'evidence_type'])


def downgrade() -> None:
    op.drop_table('external_evidence_cache')
    op.drop_table('external_drug_identity_cache')
