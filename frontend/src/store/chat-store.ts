import { create } from "zustand";

import type { ChatConversation, ChatMessage } from "@/types/api";

/** Stable fallback — never use `?? []` inside a Zustand selector (new ref every snapshot). */
export const EMPTY_CHAT_MESSAGES: ChatMessage[] = [];

interface ChatState {
  conversations: ChatConversation[];
  messagesByConversation: Record<string, ChatMessage[]>;
  unreadTotal: number;
  typingByConversation: Record<string, string | null>;
  wsConnected: boolean;
  activeConversationId: string | null;
  sendSocketEvent: ((payload: Record<string, unknown>) => void) | null;
  setSendSocketEvent: (fn: ((payload: Record<string, unknown>) => void) | null) => void;
  setConversations: (items: ChatConversation[]) => void;
  upsertConversation: (conversation: ChatConversation) => void;
  setMessages: (conversationId: string, messages: ChatMessage[]) => void;
  appendMessage: (conversationId: string, message: ChatMessage) => void;
  patchMessageRead: (conversationId: string) => void;
  setUnreadTotal: (count: number) => void;
  setTyping: (conversationId: string, label: string | null) => void;
  setWsConnected: (connected: boolean) => void;
  setActiveConversationId: (id: string | null) => void;
  reset: () => void;
}

const initialState = {
  conversations: [] as ChatConversation[],
  messagesByConversation: {} as Record<string, ChatMessage[]>,
  unreadTotal: 0,
  typingByConversation: {} as Record<string, string | null>,
  wsConnected: false,
  activeConversationId: null as string | null,
  sendSocketEvent: null as ((payload: Record<string, unknown>) => void) | null,
};

export const useChatStore = create<ChatState>((set) => ({
  ...initialState,
  setConversations: (items) => set({ conversations: items }),
  upsertConversation: (conversation) =>
    set((state) => {
      const existing = state.conversations.find((c) => c.id === conversation.id);
      const conversations = existing
        ? state.conversations.map((c) => (c.id === conversation.id ? { ...c, ...conversation } : c))
        : [conversation, ...state.conversations];
      conversations.sort((a, b) => {
        const aTime = a.last_message_at ? new Date(a.last_message_at).getTime() : 0;
        const bTime = b.last_message_at ? new Date(b.last_message_at).getTime() : 0;
        return bTime - aTime;
      });
      return { conversations };
    }),
  setMessages: (conversationId, messages) =>
    set((state) => ({
      messagesByConversation: { ...state.messagesByConversation, [conversationId]: messages },
    })),
  appendMessage: (conversationId, message) =>
    set((state) => {
      const current = state.messagesByConversation[conversationId];
      const base = current ?? EMPTY_CHAT_MESSAGES;
      if (base.some((m) => m.id === message.id)) {
        return state;
      }
      return {
        messagesByConversation: {
          ...state.messagesByConversation,
          [conversationId]: [...base, message],
        },
      };
    }),
  patchMessageRead: (conversationId) =>
    set((state) => {
      const current = state.messagesByConversation[conversationId];
      if (!current) return state;
      return {
        messagesByConversation: {
          ...state.messagesByConversation,
          [conversationId]: current.map((m) => ({ ...m, is_read: true })),
        },
      };
    }),
  setUnreadTotal: (count) => set({ unreadTotal: count }),
  setTyping: (conversationId, label) =>
    set((state) => ({
      typingByConversation: { ...state.typingByConversation, [conversationId]: label },
    })),
  setWsConnected: (connected) => set({ wsConnected: connected }),
  setActiveConversationId: (id) => set({ activeConversationId: id }),
  setSendSocketEvent: (fn) => set({ sendSocketEvent: fn }),
  reset: () => set({ ...initialState, sendSocketEvent: null }),
}));
