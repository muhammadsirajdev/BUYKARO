"""Stripe checkout and payment tables

Revision ID: 006
Revises: 005
Create Date: 2026-05-30

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "006"
down_revision: Union[str, None] = "005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()

    # PostgreSQL requires new enum values to be committed before use in the same migration.
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE order_status ADD VALUE IF NOT EXISTS 'to_be_shipped'")
        op.execute("ALTER TYPE order_item_status ADD VALUE IF NOT EXISTS 'to_be_shipped'")

    payment_status_enum = postgresql.ENUM(
        "pending",
        "paid",
        "failed",
        "refunded",
        name="payment_status",
        create_type=False,
    )
    payment_status_enum.create(bind, checkfirst=True)

    op.create_table(
        "delivery_addresses",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("full_name", sa.String(length=200), nullable=False),
        sa.Column("phone", sa.String(length=32), nullable=False),
        sa.Column("address_line_1", sa.String(length=300), nullable=False),
        sa.Column("address_line_2", sa.String(length=300), nullable=True),
        sa.Column("city", sa.String(length=120), nullable=False),
        sa.Column("state", sa.String(length=120), nullable=False),
        sa.Column("postal_code", sa.String(length=20), nullable=False),
        sa.Column("country", sa.String(length=2), nullable=False, server_default=sa.text("'PK'")),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_delivery_addresses_user_id", "delivery_addresses", ["user_id"], unique=False)

    op.add_column("orders", sa.Column("delivery_address_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("orders", sa.Column("subtotal", sa.Numeric(10, 2), nullable=True))
    op.add_column("orders", sa.Column("courier_charge", sa.Numeric(10, 2), nullable=True))
    op.add_column("orders", sa.Column("payment_intent_id", sa.String(length=128), nullable=True))
    op.add_column("orders", sa.Column("stripe_charge_id", sa.String(length=128), nullable=True))
    op.add_column("orders", sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True))

    op.create_foreign_key(
        "fk_orders_delivery_address_id",
        "orders",
        "delivery_addresses",
        ["delivery_address_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_orders_payment_intent_id", "orders", ["payment_intent_id"], unique=False)

    op.execute(
        """
        UPDATE orders
        SET subtotal = total_amount,
            courier_charge = 0
        WHERE subtotal IS NULL
        """
    )
    op.alter_column("orders", "subtotal", nullable=False, server_default=sa.text("0"))
    op.alter_column("orders", "courier_charge", nullable=False, server_default=sa.text("0"))

    op.execute(
        """
        UPDATE orders
        SET status = 'to_be_shipped'
        WHERE status IN ('pending', 'confirmed', 'processing')
          AND payment_status = 'paid'
        """
    )
    op.execute(
        """
        UPDATE order_items oi
        SET status = 'to_be_shipped'
        FROM orders o
        WHERE oi.order_id = o.id
          AND oi.status IN ('pending', 'confirmed', 'processing')
          AND o.payment_status = 'paid'
        """
    )

    op.execute("ALTER TABLE orders ALTER COLUMN payment_status DROP DEFAULT")
    op.execute(
        """
        ALTER TABLE orders
        ALTER COLUMN payment_status TYPE payment_status
        USING payment_status::payment_status
        """
    )
    op.execute("ALTER TABLE orders ALTER COLUMN payment_status SET DEFAULT 'pending'::payment_status")

    op.create_table(
        "payment_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("order_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("stripe_event_id", sa.String(length=128), nullable=False),
        sa.Column("event_type", sa.String(length=128), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("stripe_event_id"),
    )
    op.create_index("ix_payment_events_order_id", "payment_events", ["order_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_payment_events_order_id", table_name="payment_events")
    op.drop_table("payment_events")

    op.execute(
        """
        ALTER TABLE orders
        ALTER COLUMN payment_status TYPE VARCHAR(32)
        USING payment_status::text
        """
    )

    op.drop_index("ix_orders_payment_intent_id", table_name="orders")
    op.drop_constraint("fk_orders_delivery_address_id", "orders", type_="foreignkey")
    op.drop_column("orders", "paid_at")
    op.drop_column("orders", "stripe_charge_id")
    op.drop_column("orders", "payment_intent_id")
    op.drop_column("orders", "courier_charge")
    op.drop_column("orders", "subtotal")
    op.drop_column("orders", "delivery_address_id")

    op.drop_index("ix_delivery_addresses_user_id", table_name="delivery_addresses")
    op.drop_table("delivery_addresses")

    bind = op.get_bind()
    sa.Enum(name="payment_status").drop(bind, checkfirst=True)
