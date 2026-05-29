"""Add composite indexes and missing indexes

Revision ID: 003
Revises: 002
Create Date: 2026-05-28

"""

from typing import Sequence, Union

from alembic import op

revision: str = "003"
down_revision: Union[str, None] = "002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # --- users ---
    op.create_index("ix_users_role", "users", ["role"])
    op.create_index("ix_users_is_active", "users", ["is_active"])

    # --- seller_profiles ---
    op.create_index("ix_seller_profiles_user_id", "seller_profiles", ["user_id"])
    op.create_index("ix_seller_profiles_status", "seller_profiles", ["status"])
    op.create_index("idx_seller_profiles_status_created", "seller_profiles", ["status", "created_at"])

    # --- products (composite indexes) ---
    op.create_index(
        "idx_products_category_active_deleted_created",
        "products",
        ["category_id", "is_active", "is_deleted", "created_at"],
    )
    op.create_index(
        "idx_products_seller_active_deleted",
        "products",
        ["seller_profile_id", "is_active", "is_deleted"],
    )
    op.create_index(
        "idx_products_moderation_deleted",
        "products",
        ["moderation_status", "is_deleted"],
    )
    op.create_index(
        "idx_products_category_active_price",
        "products",
        ["category_id", "is_active", "is_deleted", "price"],
    )

    # --- product_images: replace single index with composite ---
    op.drop_index("ix_product_images_product_id", table_name="product_images")
    op.create_index("idx_product_images_product_sort", "product_images", ["product_id", "sort_order"])

    # --- product_comments: replace separate indexes with composites ---
    op.drop_index("ix_product_comments_product_id", table_name="product_comments")
    op.drop_index("ix_product_comments_parent_comment_id", table_name="product_comments")
    op.create_index(
        "idx_comments_product_parent_created",
        "product_comments",
        ["product_id", "parent_comment_id", "created_at"],
    )
    op.create_index("idx_comments_parent_created", "product_comments", ["parent_comment_id", "created_at"])

    # --- carts ---
    op.create_index("ix_carts_consumer_id", "carts", ["consumer_id"])

    # --- orders ---
    op.create_index("ix_orders_status", "orders", ["status"])
    op.create_index("ix_orders_payment_status", "orders", ["payment_status"])
    op.create_index("idx_orders_consumer_status", "orders", ["consumer_id", "status"])
    op.create_index("idx_orders_status_created", "orders", ["status", "created_at"])

    # --- order_items ---
    op.create_index("ix_order_items_status", "order_items", ["status"])
    op.create_index("idx_order_items_seller_status", "order_items", ["seller_profile_id", "status"])
    op.create_index("idx_order_items_order_seller", "order_items", ["order_id", "seller_profile_id"])

    # --- refresh_tokens ---
    op.create_index("ix_refresh_tokens_user_id", "refresh_tokens", ["user_id"])
    op.create_index("idx_refresh_user_revoked", "refresh_tokens", ["user_id", "is_revoked"])
    op.create_index("idx_refresh_expires", "refresh_tokens", ["expires_at"])

    # --- email_verification_tokens ---
    op.create_index("ix_email_verification_tokens_token_hash", "email_verification_tokens", ["token_hash"])
    op.create_index("ix_email_verification_tokens_user_id", "email_verification_tokens", ["user_id"])

    # --- password_reset_otps ---
    op.create_index("ix_password_reset_otps_otp_hash", "password_reset_otps", ["otp_hash"])
    op.create_index("ix_password_reset_otps_user_id", "password_reset_otps", ["user_id"])
    op.create_index("idx_otp_user_used_expires", "password_reset_otps", ["user_id", "is_used", "expires_at"])


def downgrade() -> None:
    # --- password_reset_otps ---
    op.drop_index("idx_otp_user_used_expires", table_name="password_reset_otps")
    op.drop_index("ix_password_reset_otps_user_id", table_name="password_reset_otps")
    op.drop_index("ix_password_reset_otps_otp_hash", table_name="password_reset_otps")

    # --- email_verification_tokens ---
    op.drop_index("ix_email_verification_tokens_user_id", table_name="email_verification_tokens")
    op.drop_index("ix_email_verification_tokens_token_hash", table_name="email_verification_tokens")

    # --- refresh_tokens ---
    op.drop_index("idx_refresh_expires", table_name="refresh_tokens")
    op.drop_index("idx_refresh_user_revoked", table_name="refresh_tokens")
    op.drop_index("ix_refresh_tokens_user_id", table_name="refresh_tokens")

    # --- order_items ---
    op.drop_index("idx_order_items_order_seller", table_name="order_items")
    op.drop_index("idx_order_items_seller_status", table_name="order_items")
    op.drop_index("ix_order_items_status", table_name="order_items")

    # --- orders ---
    op.drop_index("idx_orders_status_created", table_name="orders")
    op.drop_index("idx_orders_consumer_status", table_name="orders")
    op.drop_index("ix_orders_payment_status", table_name="orders")
    op.drop_index("ix_orders_status", table_name="orders")

    # --- carts ---
    op.drop_index("ix_carts_consumer_id", table_name="carts")

    # --- product_comments: restore original separate indexes ---
    op.drop_index("idx_comments_parent_created", table_name="product_comments")
    op.drop_index("idx_comments_product_parent_created", table_name="product_comments")
    op.create_index("ix_product_comments_parent_comment_id", "product_comments", ["parent_comment_id"])
    op.create_index("ix_product_comments_product_id", "product_comments", ["product_id"])

    # --- product_images: restore single index ---
    op.drop_index("idx_product_images_product_sort", table_name="product_images")
    op.create_index("ix_product_images_product_id", "product_images", ["product_id"])

    # --- products ---
    op.drop_index("idx_products_category_active_price", table_name="products")
    op.drop_index("idx_products_moderation_deleted", table_name="products")
    op.drop_index("idx_products_seller_active_deleted", table_name="products")
    op.drop_index("idx_products_category_active_deleted_created", table_name="products")

    # --- seller_profiles ---
    op.drop_index("idx_seller_profiles_status_created", table_name="seller_profiles")
    op.drop_index("ix_seller_profiles_status", table_name="seller_profiles")
    op.drop_index("ix_seller_profiles_user_id", table_name="seller_profiles")

    # --- users ---
    op.drop_index("ix_users_is_active", table_name="users")
    op.drop_index("ix_users_role", table_name="users")
