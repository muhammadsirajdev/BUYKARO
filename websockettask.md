# BuyKaro Real-Time Chat System — Implementation Plan

## Overview

A real-time chat system between customers and sellers, built on WebSockets + Redis Pub/Sub. Supports multi-server delivery, persistent message history, unread badges, typing indicators, and read receipts.

---

## Phase 1: Database Setup

### Tasks
- Check for existing tables before running migrations
- Create `conversations` table
  - Fields: customer_id, seller_id, product_id, product_name, product_image, last_message, last_message_at, customer_unread_count, seller_unread_count, customer_is_active, seller_is_active, created_at, updated_at
  - Indexes: (customer_id, updated_at), (seller_id, updated_at), (product_id), (last_message_at)
  - Unique constraint: (customer_id, seller_id, product_id)
- Create `messages` table
  - Fields: id, conversation_id, sender_id, sender_role (customer/seller/admin), content, is_read, read_at, created_at, deleted_at (soft delete)
  - Indexes: (conversation_id, created_at), (sender_id), partial index on unread messages, (created_at)
- Plan `chat_attachments` table for a later phase (images/files)

---

## Phase 2: Backend — Models & Schemas

### File: `models/chat.py`
- SQLAlchemy models for `Conversation` and `Message`
- Relationships: `conversation.messages`, `message.conversation`

### File: `schemas/chat.py`
Pydantic schemas for:
- Create/get conversation request & response
- Send message request & response
- Mark messages as read
- Conversation list for a user
- Message history (paginated)
- Unread count response

---

## Phase 3: Backend — Connection & Pub/Sub

### File: `ws/connection_manager.py`
- In-memory dict: `rooms: Dict[str, Set[WebSocket]]`
- Methods: `connect(ws, room)`, `disconnect(ws, room)`, `broadcast_to_room(room, message)`
- Room naming convention: `"chat:conversation:{conversation_id}"`

### File: `ws/redis_pubsub.py`
- Connect to Redis on app startup
- `publish(channel, message_dict)` — sends JSON to Redis channel
- `subscribe(channel, callback)` — listens and calls callback with parsed message
- Ensures cross-server message delivery

---

## Phase 4: Backend — Business Logic

### File: `services/chat_service.py`

| Function | Behaviour |
|---|---|
| `get_or_create_conversation` | Find existing row by (customer_id, seller_id, product_id); create if absent; cache in Redis for 5 min |
| `send_message` | Save to PostgreSQL → update conversation last_message + unread count → update Redis cache → publish to Redis Pub/Sub |
| `get_conversations_for_user` | Query both roles; order by last_message_at DESC; include unread counts; cache 30 s |
| `get_messages` | Paginated by conversation; ordered oldest→newest; mark as read on fetch; cache 2 min |
| `mark_conversation_read` | Batch UPDATE unread messages; reset unread count; update DB + Redis |
| `update_user_activity` | Set user active flag in conversation; used for typing indicators and online status |

---

## Phase 5: Backend — Cache Layer

### File: `services/chat_cache.py`

Cache keys (all prefixed `buykaro:chat:v1:`):

| Key | TTL |
|---|---|
| `conversations:user:{user_id}` | 30 s |
| `messages:conv:{conversation_id}:page:{page}` | 2 min |
| `conversation:{conversation_id}` | 5 min |
| `unread:user:{user_id}` | 10 s |

Invalidation rules:
- **New message sent** → delete conversation list (both users) + messages cache for that conversation
- **Mark as read** → delete unread count cache + conversation list cache
- **New conversation created** → delete conversation list cache for both users

---

## Phase 6: Backend — WebSocket Endpoint

### Endpoint: `ws://api/ws/chat/{user_id}/{token}`

**On connect:**
1. Validate JWT; check Redis blacklist
2. Extract user_id and role from token
3. Accept WebSocket connection
4. Register in ConnectionManager for user's active conversation rooms
5. Subscribe to Redis Pub/Sub channels for those rooms
6. Flush any undelivered messages from DB
7. Keep alive with 30-second ping frames

**On message received (from client):**
1. Parse `{ conversation_id, content }`
2. Verify sender has permission for that conversation
3. Call `send_message` service (saves DB + publishes to Redis)
4. Acknowledge receipt back to sender

**On disconnect:**
- Remove from ConnectionManager; unsubscribe from Redis channels

---

## Phase 7: Backend — HTTP REST Endpoints

| Method | Path | Description |
|---|---|---|
| GET | `/api/chat/conversations` | List conversations for logged-in user (cache-aside) |
| POST | `/api/chat/conversations` | Create or return existing conversation `{ product_id, seller_id }` |
| GET | `/api/chat/conversations/{id}/messages` | Paginated messages (default 50); marks as read |
| POST | `/api/chat/conversations/{id}/messages` | Send message (WebSocket fallback) |
| PUT | `/api/chat/conversations/{id}/read` | Mark all messages in conversation as read |
| GET | `/api/chat/unread-count` | Total unread across all conversations |
| DELETE | `/api/chat/messages/{message_id}` | Soft delete a message (sender only) |

---

## Phase 8: Redis Pub/Sub Architecture

### Channel naming
One channel per conversation: `chat:conversation:{conversation_id}`

### Message format
```json
{
  "type": "new_message",
  "conversation_id": "uuid",
  "message_id": "uuid",
  "sender_id": "uuid",
  "sender_role": "customer",
  "content": "message text",
  "created_at": "ISO timestamp"
}
```

### Other message types
- `typing` — user is typing
- `read_receipt` — messages read up to a point
- `user_joined` — user entered conversation
- `user_left` — user left conversation

### Flow
```
Client → WebSocket → Server A
  → Save to PostgreSQL
  → Publish to Redis channel
    → Server A (local broadcast via ConnectionManager)
    → Server B (local broadcast via ConnectionManager)
    → Server N ...
```

---

## Phase 9: Frontend — State & WebSocket

### `ChatContext` / `useChatStore`
- State: `conversations[]`, `messages[conversationId]`, `wsConnection`, `unreadCounts`
- Actions: `sendMessage`, `markRead`, `setTyping`

### `useWebSocket` hook
- Opens connection on login with JWT token
- Auto-reconnects with exponential backoff on disconnect
- Dispatches incoming messages to chat store
- Handles typing indicator events
- Sends 30-second heartbeat to maintain online status

---

## Phase 10: Frontend — Components

### Chat Button (Product Page)
- Placed below price / next to "Buy Now"
- Shows "Chat with Seller" label
- Unread badge if existing unread messages
- Green dot if seller is online
- On click: open chat modal → `get_or_create_conversation` → load messages → mark read

### Chat Modal / Widget
- Header: seller name + product image
- Scrollable message history (50 messages per load; load more on scroll-up)
- Text input + send button
- Typing indicator (`{name} is typing...`)
- Message status: single grey check = sent, double blue check = read
- Auto-scroll to newest message
- Close (X) button

### Chat Page (`/chat`)
- Left sidebar: all conversations sorted by last_message_at, unread badges
- Right panel: active conversation messages
- Same features as modal, full-screen

### Seller Dashboard — Chats Tab
- List of conversations where user is the seller
- Columns: customer name, product name, last message, time, unread count
- Real-time updates via WebSocket
- Click to open seller chat view (same as modal, seller role)
- Auto-mark as read when conversation is opened

### Unread Badge Component
- Shown in: nav menu, product page chat button, conversation list
- Pulls from React Query `unread-count` cache (stale 10 s / cache 30 s)
- Updated instantly via WebSocket new-message events

### Typing Indicator
- Sender: emit `typing` event every 2 s while actively typing; emit `stopped_typing` on pause
- Receiver: show `{name} is typing...` for 3 s after last event

---

## Phase 11: Frontend — Caching (React Query)

| Data | staleTime | cacheTime |
|---|---|---|
| Conversation list | 2 min | 5 min |
| Messages (open conversation) | 1 min | 2 min |
| Unread counts | 10 s | 30 s |

### Prefetching
- Hover over chat button → prefetch conversation data
- Open chat list → prefetch first 3 conversations' messages

### Invalidation
- Send message → invalidate `conversations` + `messages:{id}`
- Mark as read → invalidate `unread-count`
- WebSocket new message → optimistic cache update (no full refetch needed)

---

## Phase 12: Real-Time Features

### Online Status
- Redis key: `online:seller:{seller_id}` with 60 s TTL
- Frontend heartbeat refreshes every 30 s
- Green dot in chat header and conversation list

### Read Receipts
- On conversation view, send `read` event for all visible messages
- Batch UPDATE `is_read = true` in PostgreSQL
- UI: grey check = sent, double blue check = read (WhatsApp-style)

### Typing Indicators
- See Phase 10 — Typing Indicator above

---

## Phase 13: Offline Support

### Seller offline
- Messages save to DB normally
- Customer sees "Sent" status
- Seller's unread count incremented
- Celery task fires after 5 minutes of no reply → email notification

### Customer offline
- Messages save to DB
- Seller sees "Sent"
- Customer fetches missed messages on reconnect

### Undelivered message queue
- Redis list: `undelivered:user:{user_id}`
- On WebSocket connect, flush list and deliver all pending messages
- Mark as delivered

---

## Phase 14: Celery Background Tasks

| Task | Schedule | Description |
|---|---|---|
| `send_offline_notification` | Triggered on message send | Wait 5 min; if seller still offline, send email: "New message from {customer} about {product}" |
| `cleanup_old_messages` | Daily at 03:00 | Soft-delete messages older than 1 year (or move to cold storage) |
| `update_unread_counts` | Every hour | Recalculate unread counts from DB; fix inconsistencies from missed WebSocket events |

---

## Phase 15: Security

- **Permissions:** Customer ↔ seller for that product only. Sellers see only their products. Admins can read all (moderation).
- **Rate limiting:** 10 messages/min per user; 5 new conversations/hour per customer.
- **Message validation:** Strip HTML (XSS prevention); max 2,000 characters; optional profanity filter.
- **JWT on WebSocket:** Validate on connect; check Redis blacklist; reject if invalid or expired.

---

## Phase 16: Performance Optimisations

- **Database indexes:** All indexes from Phase 1 are required before go-live.
- **Connection pooling:** Already configured; no changes needed.
- **Messages table partitioning:** Partition by creation month when the table exceeds ~10M rows.
- **Redis caching:** Conversation list 30 s, messages 2 min, prewarm active conversations every 60 s.
- **Batch reads:** Mark multiple messages as read in one `UPDATE … WHERE`.
- **Cursor pagination:** Use `created_at` cursor instead of `OFFSET` for message history.
- **WebSocket keep-alive:** Ping frames every 30 s; compress large payloads.

---

## Phase 17: Error Handling

| Failure | Behaviour |
|---|---|
| Redis down | WebSocket still works on single server; cross-server delivery pauses; log + alert admin |
| Database down | Cannot save messages; return error to client; retry with exponential backoff |
| WebSocket disconnects | Fall back to HTTP polling every 5 s; show "Reconnecting..."; auto-reconnect and fetch missed messages |

---

## Phase 18: Testing Checklist

### Backend
- [ ] Create conversation between customer and seller
- [ ] Send message → verify saved in PostgreSQL
- [ ] Verify Redis Pub/Sub delivers message to a second server instance
- [ ] Mark messages as read → verify unread count updates
- [ ] Get conversation list → verify ordering (newest first)
- [ ] Permission test: customer cannot start chat about another seller's product

### Frontend
- [ ] Chat button visible on product page
- [ ] Clicking button opens chat modal
- [ ] Sending a message shows it instantly
- [ ] Receiving a message appears without page refresh
- [ ] Unread badge increments correctly
- [ ] Seller dashboard shows Chats tab with correct list
- [ ] Typing indicator appears and disappears correctly
- [ ] Read receipts change from grey to blue on read

### Real-Time & Resilience
- [ ] Two users in the same conversation see each other's messages in real time
- [ ] Offline seller receives email notification after 5 minutes
- [ ] Messages persist and reload after page refresh
- [ ] WebSocket reconnects cleanly after simulated network drop
- [ ] Messages load correctly across multiple browser tabs

---

## Implementation Order (Recommended)

1. Phase 1 — Database migrations
2. Phases 2–5 — Models, schemas, service layer, cache
3. Phase 6–7 — WebSocket endpoint + REST endpoints
4. Phase 8 — Redis Pub/Sub wiring
5. Phase 13–14 — Offline queue + Celery tasks
6. Phase 9–12 — Frontend (context → hooks → components → caching)
7. Phases 15–17 — Security, optimisations, error handling
8. Phase 18 — Full test pass