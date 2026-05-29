import { useEffect, useRef } from "react";
import toast from "react-hot-toast";

import { buildChatWebSocketUrl } from "@/lib/api/chat";
import { getChatUnreadCount } from "@/lib/api/chat";
import { chatCacheKeys, setChatCache } from "@/lib/chat-data-cache";
import { useAuthStore } from "@/store/auth-store";
import { useChatStore } from "@/store/chat-store";
import type { ChatMessage } from "@/types/api";

const RECONNECT_BASE_MS = 1000;
const RECONNECT_MAX_MS = 30000;

function joinKnownChatRooms(send: (payload: Record<string, unknown>) => void) {
  const { conversations, activeConversationId } = useChatStore.getState();
  const joined = new Set<string>();
  for (const conversation of conversations) {
    if (!joined.has(conversation.id)) {
      send({ type: "join", conversation_id: conversation.id });
      joined.add(conversation.id);
    }
  }
  if (activeConversationId && !joined.has(activeConversationId)) {
    send({ type: "join", conversation_id: activeConversationId });
  }
}

function parseChatMessage(raw: Record<string, unknown>): ChatMessage | null {
  if (!raw?.id || !raw.conversation_id) return null;
  const createdAt = raw.created_at;
  let created_at: string;
  if (typeof createdAt === "string") {
    created_at = createdAt;
  } else if (
    typeof createdAt === "object" &&
    createdAt !== null &&
    "__datetime__" in createdAt
  ) {
    created_at = String((createdAt as { __datetime__: string }).__datetime__);
  } else {
    created_at = String(createdAt ?? "");
  }
  return {
    id: String(raw.id),
    conversation_id: String(raw.conversation_id),
    sender_id: String(raw.sender_id),
    sender_role: raw.sender_role as ChatMessage["sender_role"],
    content: String(raw.content),
    is_read: Boolean(raw.is_read),
    read_at: (raw.read_at as string | null) ?? null,
    created_at,
  };
}

export function useChatWebSocket(enabled: boolean) {
  const accessToken = useAuthStore((s) => s.accessToken);
  const role = useAuthStore((s) => s.role);
  const userId = useAuthStore((s) => s.userId);
  const socketRef = useRef<WebSocket | null>(null);
  const reconnectAttempt = useRef(0);
  const typingTimers = useRef<Record<string, ReturnType<typeof setTimeout>>>({});

  useEffect(() => {
    if (!enabled || !accessToken || !userId) {
      return;
    }

    let cancelled = false;
    let reconnectTimer: ReturnType<typeof setTimeout> | undefined;
    let pingTimer: ReturnType<typeof setInterval> | undefined;

    function scheduleReconnect() {
      if (cancelled) return;
      const delay = Math.min(RECONNECT_BASE_MS * 2 ** reconnectAttempt.current, RECONNECT_MAX_MS);
      reconnectAttempt.current += 1;
      reconnectTimer = setTimeout(connect, delay);
    }

    function connect() {
      if (cancelled) return;
      const socket = new WebSocket(buildChatWebSocketUrl(accessToken));
      socketRef.current = socket;

      socket.onopen = () => {
        reconnectAttempt.current = 0;
        useChatStore.getState().setWsConnected(true);
        const send = (payload: Record<string, unknown>) => {
          if (socket.readyState === WebSocket.OPEN) {
            socket.send(JSON.stringify(payload));
          }
        };
        useChatStore.getState().setSendSocketEvent(send);
        joinKnownChatRooms(send);
        pingTimer = setInterval(() => {
          if (socket.readyState === WebSocket.OPEN) {
            socket.send(JSON.stringify({ type: "pong" }));
          }
        }, 30000);
      };

      socket.onclose = () => {
        useChatStore.getState().setWsConnected(false);
        useChatStore.getState().setSendSocketEvent(null);
        if (pingTimer) clearInterval(pingTimer);
        scheduleReconnect();
      };

      socket.onerror = () => {
        socket.close();
      };

      socket.onmessage = (event) => {
        let payload: Record<string, unknown>;
        try {
          payload = JSON.parse(event.data) as Record<string, unknown>;
        } catch {
          return;
        }

        const type = String(payload.type ?? "");

        if (type === "ping") {
          socket.send(JSON.stringify({ type: "pong" }));
          return;
        }

        if (type === "ack" || type === "new_message") {
          const raw = (type === "ack" ? payload.message : payload) as Record<string, unknown>;
          const message = parseChatMessage(raw);
          if (!message) return;
          const conversationId = message.conversation_id;
          useChatStore.getState().appendMessage(conversationId, message);

          const state = useChatStore.getState();
          const existing = state.conversations.find((c) => c.id === conversationId);
          if (existing) {
            state.upsertConversation({
              ...existing,
              last_message: message.content,
              last_message_at: message.created_at,
              unread_count:
                type === "new_message" && message.sender_id !== userId
                  ? (existing.unread_count ?? 0) + 1
                  : existing.unread_count,
            });
          }

          if (type === "new_message" && message.sender_id !== userId) {
            void getChatUnreadCount().then((res) => {
              useChatStore.getState().setUnreadTotal(res.total_unread);
              setChatCache(chatCacheKeys.unread, res);
            });
          }
          return;
        }

        if (type === "read_receipt") {
          const conversationId = String(payload.conversation_id);
          useChatStore.getState().patchMessageRead(conversationId);
          return;
        }

        if (type === "new_order" && role === "seller") {
          toast.success(`New order from ${String(payload.customer_name ?? "a customer")}!`);
          return;
        }

        if (type === "order_shipped" && role === "consumer") {
          toast.success(`Order ${String(payload.order_number ?? "")} has shipped.`);
          return;
        }

        if (type === "typing" || type === "stopped_typing") {
          const conversationId = String(payload.conversation_id);
          const label =
            type === "typing"
              ? role === "consumer"
                ? "Seller is typing..."
                : "Customer is typing..."
              : null;
          useChatStore.getState().setTyping(conversationId, label);
          if (typingTimers.current[conversationId]) {
            clearTimeout(typingTimers.current[conversationId]);
          }
          if (label) {
            typingTimers.current[conversationId] = setTimeout(() => {
              useChatStore.getState().setTyping(conversationId, null);
            }, 3000);
          }
        }
      };
    }

    connect();

    return () => {
      cancelled = true;
      if (reconnectTimer) clearTimeout(reconnectTimer);
      if (pingTimer) clearInterval(pingTimer);
      Object.values(typingTimers.current).forEach(clearTimeout);
      socketRef.current?.close();
      socketRef.current = null;
      useChatStore.getState().setWsConnected(false);
    };
  }, [accessToken, enabled, role, userId]);

  return socketRef;
}

export function sendChatSocketEvent(payload: Record<string, unknown>) {
  useChatStore.getState().sendSocketEvent?.(payload);
}

export function joinChatConversation(conversationId: string) {
  sendChatSocketEvent({ type: "join", conversation_id: conversationId });
}

export function joinAllChatRooms() {
  const send = useChatStore.getState().sendSocketEvent;
  if (send) {
    joinKnownChatRooms(send);
  }
}
