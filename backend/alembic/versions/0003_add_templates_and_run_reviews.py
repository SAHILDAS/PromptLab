"""add templates and run reviews

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-03 14:35:46.275217

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    templates = op.create_table(
        "prompt_templates",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("category", sa.String(length=80), nullable=False),
        sa.Column("system_prompt", sa.Text(), nullable=False),
        sa.Column("user_prompt", sa.Text(), nullable=False),
        sa.Column("builtin", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.bulk_insert(
        templates,
        [
            dict(
                name="Summarize text",
                category="Summarization",
                system_prompt="Summarize the source in three concise bullets. Preserve key facts.",
                user_prompt="{{text}}",
                builtin=True,
            ),
            dict(
                name="Classify text",
                category="Classification",
                system_prompt="Choose exactly one label from {{labels}}. Return the label only.",
                user_prompt="{{text}}",
                builtin=True,
            ),
            dict(
                name="Extract information",
                category="Extraction",
                system_prompt="Extract {{fields}} from the supplied text. Mark missing fields as unknown.",
                user_prompt="{{text}}",
                builtin=True,
            ),
            dict(
                name="Generate code",
                category="Code generation",
                system_prompt="Write readable {{language}} code for the request. Explain important assumptions.",
                user_prompt="{{request}}",
                builtin=True,
            ),
            dict(
                name="Explain code",
                category="Code explanation",
                system_prompt="Explain how the code works, its inputs, and important edge cases.",
                user_prompt="{{code}}",
                builtin=True,
            ),
            dict(
                name="Draft an email",
                category="Email",
                system_prompt="Draft a {{tone}} email with a subject line.",
                user_prompt="{{brief}}",
                builtin=True,
            ),
            dict(
                name="Analyze sentiment",
                category="Sentiment",
                system_prompt="Classify the message as positive, negative, neutral, or mixed. Briefly justify the label.",
                user_prompt="{{text}}",
                builtin=True,
            ),
            dict(
                name="Translate text",
                category="Translation",
                system_prompt="Translate the text into {{language}}. Preserve formatting and meaning.",
                user_prompt="{{text}}",
                builtin=True,
            ),
            dict(
                name="Answer with context",
                category="Question answering",
                system_prompt="Answer using the supplied context. Say when the context is insufficient.",
                user_prompt="Context:\n{{context}}\n\nQuestion:\n{{question}}",
                builtin=True,
            ),
            dict(
                name="Write a short story",
                category="Creative writing",
                system_prompt="Write a short story in the {{genre}} genre.",
                user_prompt="Use this premise: {{premise}}",
                builtin=True,
            ),
            dict(
                name="Generate JSON",
                category="Structured JSON",
                system_prompt="Return a single JSON object that conforms to this schema:\n{{schema}}",
                user_prompt="Source information:\n{{text}}",
                builtin=True,
            ),
        ],
    )
    op.add_column("experiment_runs", sa.Column("rating", sa.Integer(), nullable=True))
    op.add_column("experiment_runs", sa.Column("notes", sa.Text(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("experiment_runs", "notes")
    op.drop_column("experiment_runs", "rating")
    op.drop_table("prompt_templates")
