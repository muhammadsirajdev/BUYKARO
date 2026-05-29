const entries = new Map<string, { data: unknown; fetchedAt: number }>();

export const CHAT_STALE_MS = {
  conversations: 2 * 60_000,
  messages: 60_000,
  unread: 10_000,
} as const;

export const chatCacheKeys = {
  conversations: "chat:conversations",
  unread: "chat:unread",
  messages: (conversationId: string) => `chat:messages:${conversationId}`,
} as const;

export function getChatCache<T>(key: string, staleMs: number): T | undefined {
  const entry = entries.get(key);
  if (!entry) return undefined;
  if (Date.now() - entry.fetchedAt > staleMs) return undefined;
  return entry.data as T;
}

export function getChatCacheStale<T>(key: string): T | undefined {
  const entry = entries.get(key);
  if (!entry) return undefined;
  return entry.data as T;
}

export function setChatCache<T>(key: string, data: T) {
  entries.set(key, { data, fetchedAt: Date.now() });
}

export function clearChatCache() {
  entries.clear();
}
