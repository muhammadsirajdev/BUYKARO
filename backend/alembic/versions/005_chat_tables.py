"""Add chat conversations and messages tables

Revision ID: 005
Revises: 004
Create Date: 2026-05-29

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "005"
down_revision: Union[str, None] = "004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

message_sender_role = postgresql.ENUM(
    "consumer",
    "seller",
    "admin",
    name="message_sender_role",
    create_type=False,
)


def upgrade() -> None:
    op.execute(
        "CREATE TYPE message_sender_role AS ENUM ('consumer', 'seller', 'admin')"
    )

    op.create_table(
        "chat_conversations",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("consumer_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("seller_profile_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("product_name", sa.String(200), nullable=False),
        sa.Column("product_image", sa.String(500), nullable=True),
        sa.Column("last_message", sa.Text(), nullable=True),
        sa.Column("last_message_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("consumer_unread_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("seller_unread_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("consumer_is_active", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("seller_is_active", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["consumer_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["seller_profile_id"], ["seller_profiles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "consumer_id",
            "seller_profile_id",
            "product_id",
            name="uq_chat_conversations_consumer_seller_product",
        ),
    )
    op.create_index(
        "idx_chat_conversations_consumer_updated",
        "chat_conversations",
        ["consumer_id", "updated_at"],
    )
    op.create_index(
        "idx_chat_conversations_seller_updated",
        "chat_conversations",
        ["seller_profile_id", "updated_at"],
    )
    op.create_index("idx_chat_conversations_product_id", "chat_conversations", ["product_id"])
    op.create_index(
        "idx_chat_conversations_last_message_at",
        "chat_conversations",
        ["last_message_at"],
    )

    op.create_table(
        "chat_messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("sender_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("sender_role", message_sender_role, nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("is_read", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["conversation_id"], ["chat_conversations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["sender_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_chat_messages_conversation_created",
        "chat_messages",
        ["conversation_id", "created_at"],
    )
    op.create_index("idx_chat_messages_sender_id", "chat_messages", ["sender_id"])
    op.create_index("idx_chat_messages_created_at", "chat_messages", ["created_at"])
    op.execute(
        """
        CREATE INDEX idx_chat_messages_unread
        ON chat_messages (conversation_id)
        WHERE is_read = false AND deleted_at IS NULL
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_chat_messages_unread")
    op.drop_index("idx_chat_messages_created_at", table_name="chat_messages")
    op.drop_index("idx_chat_messages_sender_id", table_name="chat_messages")
    op.drop_index("idx_chat_messages_conversation_created", table_name="chat_messages")
    op.drop_table("chat_messages")

    op.drop_index("idx_chat_conversations_last_message_at", table_name="chat_conversations")
    op.drop_index("idx_chat_conversations_product_id", table_name="chat_conversations")
    op.drop_index("idx_chat_conversations_seller_updated", table_name="chat_conversations")
    op.drop_index("idx_chat_conversations_consumer_updated", table_name="chat_conversations")
    op.drop_table("chat_conversations")

    op.execute("DROP TYPE message_sender_role")
