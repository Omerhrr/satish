"""Agent access: keys for AI assistants (MCP), agent wallet, agent payments

Revision ID: b7c8d9e0f1a2
Revises: d0e1f2a3b4c6
Create Date: 2026-12-29

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b7c8d9e0f1a2"
down_revision: str | None = "d0e1f2a3b4c6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "agent_keys",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False, index=True),
        sa.Column("name", sa.String(60), nullable=False),
        sa.Column("prefix", sa.String(16), nullable=False),
        sa.Column("key_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("scopes", sa.JSON(), nullable=False),
        sa.Column("max_per_payment_sats", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("max_per_day_sats", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("paused", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("last_used_at", sa.DateTime(), nullable=True),
        sa.Column("revoked_at", sa.DateTime(), nullable=True),
    )
    op.create_table(
        "agent_wallets",
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("network", sa.String(16), nullable=False),
        sa.Column("mnemonic_enc", sa.String(512), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "agent_payments",
        sa.Column("id", sa.String(16), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False, index=True),
        sa.Column("key_id", sa.String(36), nullable=True),
        sa.Column("route", sa.String(16), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("destination", sa.String(600), nullable=False),
        sa.Column("destination_kind", sa.String(16), nullable=False),
        sa.Column("amount_sats", sa.BigInteger(), nullable=False),
        sa.Column("fee_sats", sa.BigInteger(), nullable=True),
        sa.Column("note", sa.String(140), nullable=True),
        sa.Column("reason", sa.String(200), nullable=True),
        sa.Column("payment_ref", sa.String(128), nullable=True),
        sa.Column("idempotency_key", sa.String(64), nullable=True, index=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, index=True),
        sa.Column("decided_at", sa.DateTime(), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("agent_payments")
    op.drop_table("agent_wallets")
    op.drop_table("agent_keys")
