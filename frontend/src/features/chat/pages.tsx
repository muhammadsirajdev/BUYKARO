import { useCallback, useEffect } from "react";
import { MessageCircle } from "lucide-react";

import { listChatConversations, getChatUnreadCount } from "@/lib/api/chat";
import { CHAT_STALE_MS, chatCacheKeys, getChatCache, setChatCache } from "@/lib/chat-data-cache";
import { joinAllChatRooms } from "@/hooks/use-chat-websocket";
import { ChatPanel } from "@/features/chat/components";
import { useChatStore } from "@/store/chat-store";
import type { ChatConversation } from "@/types/api";
import { AnimatedPage, EmptyState, Skeleton } from "@/components/ui/primitives";
import { cn, formatDate } from "@/lib/utils";

export function ChatPage() {
  const conversations = useChatStore((s) => s.conversations);
  const activeId = useChatStore((s) => s.activeConversationId);
  const active =
    conversations.find((c) => c.id === activeId) ??
    (conversations[0] ?? null);

  const refresh = useCallback(async () => {
    const cached = getChatCache<ChatConversation[]>(chatCacheKeys.conversations, CHAT_STALE_MS.conversations);
    if (cached) {
      useChatStore.getState().setConversations(cached);
    }
    const [list, unread] = await Promise.all([listChatConversations(), getChatUnreadCount()]);
    useChatStore.getState().setConversations(list.items);
    useChatStore.getState().setUnreadTotal(unread.total_unread);
    setChatCache(chatCacheKeys.conversations, list.items);
    setChatCache(chatCacheKeys.unread, unread);
    joinAllChatRooms();
    if (!useChatStore.getState().activeConversationId && list.items[0]) {
      useChatStore.getState().setActiveConversationId(list.items[0].id);
    }
  }, []);

  useEffect(() => {
    void refresh();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- mount-only bootstrap
  }, []);

  return (
    <AnimatedPage className="grid min-h-[70vh] gap-0 overflow-hidden rounded-lg border border-border bg-surface lg:grid-cols-[320px_1fr]">
      <aside className="border-b border-border lg:border-b-0 lg:border-r">
        <div className="border-b border-border px-4 py-3">
          <h1 className="font-display text-lg font-semibold text-text-primary">Messages</h1>
        </div>
        <div className="max-h-[70vh] overflow-y-auto">
          {conversations.length === 0 ? (
            <div className="p-6">
              <EmptyState
                title="No conversations yet"
                description="Start a chat from any product page."
              />
            </div>
          ) : (
            conversations.map((conversation) => (
              <button
                key={conversation.id}
                type="button"
                onClick={() => useChatStore.getState().setActiveConversationId(conversation.id)}
                className={cn(
                  "flex w-full gap-3 border-b border-border px-4 py-3 text-left transition hover:bg-elevated",
                  active?.id === conversation.id && "bg-elevated",
                )}
              >
                {conversation.product_image ? (
                  <img
                    src={conversation.product_image}
                    alt=""
                    className="h-12 w-12 shrink-0 rounded-md object-cover"
                  />
                ) : (
                  <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-md bg-elevated">
                    <MessageCircle className="h-5 w-5 text-text-muted" />
                  </div>
                )}
                <div className="min-w-0 flex-1">
                  <div className="flex items-center justify-between gap-2">
                    <p className="truncate font-medium text-text-primary">
                      {conversation.peer_name ?? conversation.product_name}
                    </p>
                    {conversation.unread_count > 0 ? (
                      <span className="rounded-full bg-accent px-2 text-[10px] font-semibold text-base">
                        {conversation.unread_count}
                      </span>
                    ) : null}
                  </div>
                  <p className="truncate text-xs text-text-muted">{conversation.last_message ?? "No messages"}</p>
                  {conversation.last_message_at ? (
                    <p className="mt-1 text-[10px] text-text-muted">{formatDate(conversation.last_message_at)}</p>
                  ) : null}
                </div>
              </button>
            ))
          )}
        </div>
      </aside>

      <section className="min-h-[420px]">
        {active ? (
          <ChatPanel key={active.id} conversation={active} className="h-full min-h-[70vh]" />
        ) : (
          <div className="flex h-full items-center justify-center p-8">
            {conversations.length === 0 ? <Skeleton className="h-32 w-full max-w-md" /> : null}
            <p className="text-sm text-text-muted">Select a conversation</p>
          </div>
        )}
      </section>
    </AnimatedPage>
  );
}

export function SellerChatsPage() {
  return <ChatPage />;
}
