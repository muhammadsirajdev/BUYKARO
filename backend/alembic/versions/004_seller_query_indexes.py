"""Add seller-panel query indexes

Revision ID: 004
Revises: 003
Create Date: 2026-05-29

"""

from typing import Sequence, Union

from alembic import op

revision: str = "004"
down_revision: Union[str, None] = "003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_index(
        "idx_products_seller_deleted_created",
        "products",
        ["seller_profile_id", "is_deleted", "created_at"],
    )
    op.create_index("idx_orders_created_at", "orders", ["created_at"])


def downgrade() -> None:
    op.drop_index("idx_orders_created_at", table_name="orders")
    op.drop_index("idx_products_seller_deleted_created", table_name="products")
