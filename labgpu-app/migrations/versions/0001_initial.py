"""initial schema

Revision ID: 0001
Revises:
Create Date: 2026-12-03
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

TZ = sa.DateTime(timezone=True)
UUID = postgresql.UUID(as_uuid=True)


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("username", sa.String(64), nullable=False, unique=True),
        sa.Column("display_name", sa.String(64), nullable=False),
        sa.Column("gpu_account_alias", sa.String(64), unique=True),
        sa.Column("password_hash", sa.Text, nullable=False),
        sa.Column("created_at", TZ, nullable=False, server_default=sa.func.now()),
    )
    op.create_table(
        "gpu_servers",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("display_name", sa.String(128), nullable=False),
        sa.Column("source", sa.String(8), nullable=False),
        sa.Column("created_at", TZ, nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("source IN ('real','mock')", name="ck_gpu_servers_source"),
    )
    op.create_table(
        "gpus",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("server_id", sa.String(64), sa.ForeignKey("gpu_servers.id"), nullable=False),
        sa.Column("gpu_uuid", sa.String(128), nullable=False),
        sa.Column("gpu_index", sa.Integer, nullable=False),
        sa.Column("model", sa.String(128), nullable=False),
        sa.Column("memory_total_mib", sa.Integer, nullable=False),
        sa.Column("memory_used_mib", sa.Integer, nullable=False),
        sa.Column("utilization_pct", sa.Integer, nullable=False),
        sa.Column("process_count", sa.Integer, nullable=False),
        sa.Column("users_json", postgresql.JSONB, nullable=False),
        sa.Column("valid", sa.Boolean, nullable=False),
        sa.Column("last_collected_at", TZ),
        sa.Column("idle_since", TZ),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("state_changed_at", TZ),
        sa.UniqueConstraint("server_id", "gpu_uuid", name="uq_gpus_server_uuid"),
    )
    op.create_table(
        "agent_samples",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("server_id", sa.String(64), sa.ForeignKey("gpu_servers.id"), nullable=False),
        sa.Column("sample_id", sa.String(64), nullable=False),
        sa.Column("collected_at", TZ, nullable=False),
        sa.Column("received_at", TZ, nullable=False),
        sa.Column("valid", sa.Boolean, nullable=False),
        sa.UniqueConstraint("server_id", "sample_id", name="uq_agent_samples_server_sample"),
    )
    op.create_table(
        "gpu_samples",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("agent_sample_id", UUID, sa.ForeignKey("agent_samples.id"), nullable=False),
        sa.Column("gpu_id", UUID, sa.ForeignKey("gpus.id"), nullable=False),
        sa.Column("valid", sa.Boolean, nullable=False),
        sa.Column("memory_used_mib", sa.Integer, nullable=False),
        sa.Column("utilization_pct", sa.Integer, nullable=False),
        sa.Column("process_count", sa.Integer, nullable=False),
        sa.Column("users_json", postgresql.JSONB, nullable=False),
        sa.UniqueConstraint("agent_sample_id", "gpu_id", name="uq_gpu_samples_sample_gpu"),
    )
    op.create_table(
        "reservations",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("gpu_id", UUID, sa.ForeignKey("gpus.id"), nullable=False),
        sa.Column("user_id", UUID, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("start_at", TZ, nullable=False),
        sa.Column("end_at", TZ, nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("created_at", TZ, nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("start_at < end_at", name="ck_reservations_range"),
        sa.CheckConstraint("status IN ('CONFIRMED','CANCELLED')", name="ck_reservations_status"),
    )
    op.create_index("ix_reservations_gpu_range", "reservations", ["gpu_id", "start_at", "end_at"])
    op.create_table(
        "subscriptions",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("gpu_id", UUID, sa.ForeignKey("gpus.id"), nullable=False),
        sa.Column("user_id", UUID, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("created_at", TZ, nullable=False, server_default=sa.func.now()),
        sa.Column("triggered_at", TZ),
        sa.CheckConstraint("status IN ('PENDING','TRIGGERED','CANCELLED')", name="ck_subscriptions_status"),
    )
    op.create_index(
        "uq_subscriptions_pending", "subscriptions", ["user_id", "gpu_id"],
        unique=True, postgresql_where=sa.text("status = 'PENDING'"),
    )
    op.create_table(
        "notifications",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("subscription_id", UUID, sa.ForeignKey("subscriptions.id"), nullable=False, unique=True),
        sa.Column("user_id", UUID, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("gpu_id", UUID, sa.ForeignKey("gpus.id"), nullable=False),
        sa.Column("message", sa.Text, nullable=False),
        sa.Column("created_at", TZ, nullable=False, server_default=sa.func.now()),
        sa.Column("read_at", TZ),
    )
    op.create_index("ix_notifications_user_created", "notifications", ["user_id", "created_at"])


def downgrade() -> None:
    for name in ("notifications", "subscriptions", "reservations", "gpu_samples", "agent_samples", "gpus",
                 "gpu_servers", "users"):
        op.drop_table(name)
