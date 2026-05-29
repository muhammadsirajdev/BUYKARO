export type UserRole = "consumer" | "seller" | "admin";
export type SellerProfileStatus = "pending" | "approved" | "rejected";
export type ProductModerationStatus = "pending" | "approved" | "hidden" | "rejected";
export type OrderStatus =
  | "to_be_shipped"
  | "shipped"
  | "delivered"
  | "cancelled"
  | "pending"
  | "confirmed"
  | "processing";

export type PaymentStatus = "pending" | "paid" | "failed" | "refunded";

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: "bearer";
}

export interface Category {
  id: string;
  name: string;
  slug: string;
  is_active: boolean;
  created_at?: string;
  updated_at?: string;
}

export interface ProductImage {
  id: string;
  image_url: string;
  alt_text: string | null;
  sort_order: number;
  created_at: string;
}

export interface ProductSellerSummary {
  id: string;
  store_name: string;
  status: SellerProfileStatus;
}

export interface Product {
  id: string;
  title: string;
  description: string;
  price: string;
  quantity: number;
  is_active: boolean;
  is_deleted: boolean;
  moderation_status: ProductModerationStatus;
  category: Category;
  seller: ProductSellerSummary;
  images: ProductImage[];
  created_at: string;
  updated_at: string;
}

export interface ProductQueryResponse {
  total: number;
  items: Product[];
}

export interface CartItem {
  product_id: string;
  title: string;
  quantity: number;
  unit_price: string;
  line_total: string;
  available_quantity: number;
  image_url: string | null;
}

export interface CartResponse {
  id: string;
  consumer_id: string;
  items: CartItem[];
  total_items: number;
  subtotal: string;
  updated_at: string;
}

export interface DeliveryAddress {
  id: string;
  full_name: string;
  phone: string;
  address_line_1: string;
  address_line_2: string | null;
  city: string;
  state: string;
  postal_code: string;
  country: string;
  is_default: boolean;
  created_at: string;
  updated_at: string;
}

export interface CheckoutSummaryItem {
  product_id: string;
  title: string;
  quantity: number;
  unit_price: string;
  line_total: string;
  image_url: string | null;
}

export interface CheckoutSummary {
  items: CheckoutSummaryItem[];
  subtotal: string;
  courier_charge_pct: number;
  courier_charge: string;
  total_amount: string;
  address: DeliveryAddress;
}

export interface CreatePaymentIntentResponse {
  client_secret: string;
  payment_intent_id: string;
  order_id: string;
  total_amount: string;
}

export interface OrderAddress {
  id: string;
  full_name: string;
  phone: string;
  address_line_1: string;
  address_line_2: string | null;
  city: string;
  state: string;
  postal_code: string;
  country: string;
}

export interface CheckoutSessionResponse {
  session_id: string;
  order_id: string;
  order_number: string;
  checkout_url: string | null;
  payment_status: string;
}

export interface ConsumerOrderItem {
  id: string;
  product_id: string;
  product_title: string;
  quantity: number;
  unit_price: string;
  total_price: string;
  seller_name: string;
  status: OrderStatus;
}

export interface ConsumerOrder {
  id: string;
  order_number: string;
  status: OrderStatus;
  payment_status: PaymentStatus | string;
  subtotal: string;
  courier_charge: string;
  total_amount: string;
  items: ConsumerOrderItem[];
  address: OrderAddress | null;
  paid_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ConsumerOrderQueryResponse {
  total: number;
  items: ConsumerOrder[];
}

export interface SellerProfileSummary {
  id: string;
  store_name: string;
  status: SellerProfileStatus;
}

export interface SellerProduct {
  id: string;
  title: string;
  description: string;
  price: string;
  quantity: number;
  is_active: boolean;
  is_deleted: boolean;
  moderation_status: ProductModerationStatus;
  category: Category;
  seller: SellerProfileSummary;
  images: ProductImage[];
  created_at: string;
  updated_at: string;
}

export interface SellerOrderItem {
  id: string;
  product_id: string;
  product_title: string;
  quantity: number;
  unit_price: string;
  total_price: string;
  status: OrderStatus;
}

export interface SellerOrder {
  id: string;
  order_number: string;
  consumer_id: string;
  consumer_name: string;
  status: OrderStatus;
  payment_status: PaymentStatus | string;
  subtotal: string;
  courier_charge: string;
  total_amount: string;
  items: SellerOrderItem[];
  address: OrderAddress | null;
  paid_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface PaginatedResponse<T> {
  total: number;
  items: T[];
}

export interface SellerOrderCounts {
  to_be_shipped: number;
  shipped: number;
  delivered: number;
}

export interface SellerDashboard {
  total_products: number;
  active_products: number;
  order_counts: SellerOrderCounts;
  total_revenue: string;
  recent_orders: SellerOrder[];
  low_stock_products: Product[];
}

export interface SellerBootstrap {
  dashboard: SellerDashboard;
  products: PaginatedResponse<Product>;
  categories: Category[];
}

export interface AdminSeller {
  id: string;
  user_id: string;
  store_name: string;
  status: SellerProfileStatus;
  moderation_notes: string | null;
  full_name: string;
  email: string;
  created_at: string;
  updated_at: string;
}

export interface AdminProduct {
  id: string;
  title: string;
  moderation_status: ProductModerationStatus;
  is_active: boolean;
  quantity: number;
  seller_name: string;
  category_name: string;
  created_at: string;
  updated_at: string;
}

export interface PlatformAnalytics {
  total_users: number;
  total_sellers: number;
  approved_sellers: number;
  total_products: number;
  active_products: number;
  pending_products: number;
  total_orders: number;
  gross_revenue: string;
}

export interface DecodedAccessToken {
  sub: string;
  role: UserRole;
  type: "access";
  exp: number;
}

export interface ApiErrorResponse {
  detail?: string;
}

export interface ChatMessage {
  id: string;
  conversation_id: string;
  sender_id: string;
  sender_role: UserRole;
  content: string;
  is_read: boolean;
  read_at: string | null;
  created_at: string;
}

export interface ChatConversation {
  id: string;
  consumer_id: string;
  seller_profile_id: string;
  product_id: string;
  product_name: string;
  product_image: string | null;
  last_message: string | null;
  last_message_at: string | null;
  consumer_unread_count: number;
  seller_unread_count: number;
  consumer_is_active: boolean;
  seller_is_active: boolean;
  peer_name: string | null;
  peer_online: boolean;
  unread_count: number;
  created_at: string;
  updated_at: string;
}

export interface ChatConversationListResponse {
  items: ChatConversation[];
  total: number;
}

export interface ChatMessageListResponse {
  items: ChatMessage[];
  has_more: boolean;
  next_cursor: string | null;
}

export interface ChatUnreadCountResponse {
  total_unread: number;
}
