"""Add product comments

Revision ID: 002
Revises: 001
Create Date: 2026-05-27

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "002"
down_revision: Union[str, None] = "001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "product_comments",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("parent_comment_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["parent_comment_id"], ["product_comments.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_product_comments_parent_comment_id", "product_comments", ["parent_comment_id"], unique=False)
    op.create_index("ix_product_comments_product_id", "product_comments", ["product_id"], unique=False)
    op.create_index("ix_product_comments_user_id", "product_comments", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_product_comments_user_id", table_name="product_comments")
    op.drop_index("ix_product_comments_product_id", table_name="product_comments")
    op.drop_index("ix_product_comments_parent_comment_id", table_name="product_comments")
    op.drop_table("product_comments")
