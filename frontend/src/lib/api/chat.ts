import axios from "axios";

import { api } from "@/lib/api/client";
import type {
  ChatConversation,
  ChatConversationListResponse,
  ChatMessage,
  ChatMessageListResponse,
  ChatUnreadCountResponse,
} from "@/types/api";

export async function listChatConversations() {
  const { data } = await api.get<ChatConversationListResponse>("/api/v1/chat/conversations");
  return data;
}

export async function getChatConversationByProduct(productId: string) {
  const { data } = await api.get<ChatConversation>(
    `/api/v1/chat/conversations/by-product/${productId}`,
  );
  return data;
}

export async function createChatConversation(productId: string, sellerProfileId?: string) {
  const { data } = await api.post<ChatConversation>("/api/v1/chat/conversations", {
    product_id: productId,
    seller_profile_id: sellerProfileId ?? null,
  });
  return data;
}

/** Open an existing thread or create one (avoids POST when chat already exists). */
export async function openChatConversation(productId: string, sellerProfileId?: string) {
  try {
    return await getChatConversationByProduct(productId);
  } catch (error) {
    if (axios.isAxiosError(error) && error.response?.status === 404) {
      return createChatConversation(productId, sellerProfileId);
    }
    throw error;
  }
}

export async function listChatMessages(
  conversationId: string,
  params?: { limit?: number; cursor?: string | null; mark_read?: boolean },
) {
  const { data } = await api.get<ChatMessageListResponse>(
    `/api/v1/chat/conversations/${conversationId}/messages`,
    { params },
  );
  return data;
}

export async function sendChatMessage(conversationId: string, content: string) {
  const { data } = await api.post<ChatMessage>(`/api/v1/chat/conversations/${conversationId}/messages`, {
    content,
  });
  return data;
}

export async function markChatConversationRead(conversationId: string) {
  const { data } = await api.put(`/api/v1/chat/conversations/${conversationId}/read`);
  return data;
}

export async function getChatUnreadCount() {
  const { data } = await api.get<ChatUnreadCountResponse>("/api/v1/chat/unread-count");
  return data;
}

export function buildChatWebSocketUrl(accessToken: string) {
  const base = import.meta.env.VITE_API_BASE_URL || window.location.origin;
  const wsBase = base.replace(/^http/i, "ws");
  return `${wsBase}/api/v1/ws/chat?token=${encodeURIComponent(accessToken)}`;
}
