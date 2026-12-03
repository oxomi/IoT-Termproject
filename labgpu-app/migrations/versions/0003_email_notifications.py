"""users.email, notifications 메일 발송 대기열(outbox)

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-03
"""
import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("email", sa.String(254), nullable=True))
    op.add_column("notifications", sa.Column("email_status", sa.String(16), nullable=True))
    op.add_column("notifications", sa.Column("email_attempts", sa.Integer, nullable=False, server_default="0"))
    op.add_column("notifications", sa.Column("emailed_at", sa.DateTime(timezone=True), nullable=True))
    op.create_check_constraint(
        "ck_notifications_email_status", "notifications",
        "email_status IN ('PENDING','SENT','FAILED','EXPIRED')",
    )
    op.create_index(
        "ix_notifications_email_pending", "notifications", ["created_at"],
        postgresql_where=sa.text("email_status = 'PENDING'"),
    )


def downgrade() -> None:
    op.drop_index("ix_notifications_email_pending", table_name="notifications")
    op.drop_constraint("ck_notifications_email_status", "notifications", type_="check")
    op.drop_column("notifications", "emailed_at")
    op.drop_column("notifications", "email_attempts")
    op.drop_column("notifications", "email_status")
    op.drop_column("users", "email")
