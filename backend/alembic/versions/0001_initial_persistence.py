"""Initial SQLite persistence schema (simulations, comparisons, reports, assistant).

Revision ID: 0001_initial_persistence
Revises:
Create Date: 2026-12-22
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0001_initial_persistence"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "simulation_runs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("supplier_id", sa.String(length=32), nullable=False),
        sa.Column("scenario_type", sa.String(length=64), nullable=False),
        sa.Column("severity", sa.Float(), nullable=False),
        sa.Column("feature_period", sa.String(length=16), nullable=True),
        sa.Column("result_json", sa.JSON(), nullable=False),
        sa.Column("is_simulated", sa.Boolean(), nullable=False),
        sa.Column("data_origin", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_simulation_runs_supplier_id", "simulation_runs", ["supplier_id"])
    op.create_index("ix_simulation_runs_scenario_type", "simulation_runs", ["scenario_type"])
    op.create_index("ix_simulation_runs_created_at", "simulation_runs", ["created_at"])
    op.create_index("ix_simulation_runs_supplier_created", "simulation_runs", ["supplier_id", "created_at"])

    op.create_table(
        "simulation_comparisons",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=True),
        sa.Column("simulation_ids", sa.JSON(), nullable=False),
        sa.Column("comparison_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_simulation_comparisons_created_at", "simulation_comparisons", ["created_at"])

    op.create_table(
        "report_records",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("supplier_id", sa.String(length=32), nullable=False),
        sa.Column("feature_period", sa.String(length=16), nullable=False),
        sa.Column("include_simulation", sa.Boolean(), nullable=False),
        sa.Column("scenario_type", sa.String(length=64), nullable=True),
        sa.Column("severity", sa.Float(), nullable=True),
        sa.Column("filename", sa.String(length=200), nullable=False),
        sa.Column("data_origin", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_report_records_supplier_id", "report_records", ["supplier_id"])
    op.create_index("ix_report_records_created_at", "report_records", ["created_at"])

    op.create_table(
        "assistant_conversations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_assistant_conversations_created_at", "assistant_conversations", ["created_at"])

    op.create_table(
        "assistant_messages",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("conversation_id", sa.String(length=36), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["conversation_id"], ["assistant_conversations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_assistant_messages_conversation_id", "assistant_messages", ["conversation_id"])


def downgrade() -> None:
    op.drop_index("ix_assistant_messages_conversation_id", table_name="assistant_messages")
    op.drop_table("assistant_messages")
    op.drop_index("ix_assistant_conversations_created_at", table_name="assistant_conversations")
    op.drop_table("assistant_conversations")
    op.drop_index("ix_report_records_created_at", table_name="report_records")
    op.drop_index("ix_report_records_supplier_id", table_name="report_records")
    op.drop_table("report_records")
    op.drop_index("ix_simulation_comparisons_created_at", table_name="simulation_comparisons")
    op.drop_table("simulation_comparisons")
    op.drop_index("ix_simulation_runs_supplier_created", table_name="simulation_runs")
    op.drop_index("ix_simulation_runs_created_at", table_name="simulation_runs")
    op.drop_index("ix_simulation_runs_scenario_type", table_name="simulation_runs")
    op.drop_index("ix_simulation_runs_supplier_id", table_name="simulation_runs")
    op.drop_table("simulation_runs")
