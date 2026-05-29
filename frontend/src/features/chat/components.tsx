import { useCallback, useEffect, useRef, useState } from "react";
import { Check, CheckCheck, MessageCircle, Send, X } from "lucide-react";
import toast from "react-hot-toast";

import {
  listChatMessages,
  markChatConversationRead,
  openChatConversation,
  sendChatMessage,
} from "@/lib/api/chat";
import { chatCacheKeys, setChatCache } from "@/lib/chat-data-cache";
import { joinChatConversation, sendChatSocketEvent } from "@/hooks/use-chat-websocket";
import { useAuthStore } from "@/store/auth-store";
import { EMPTY_CHAT_MESSAGES, useChatStore } from "@/store/chat-store";
import type { ChatConversation, Product } from "@/types/api";
import { Badge, Button, Drawer, Input, Skeleton } from "@/components/ui/primitives";
import { cn, formatDate } from "@/lib/utils";

function MessageStatus({ isRead, isMine }: { isRead: boolean; isMine: boolean }) {
  if (!isMine) return null;
  return isRead ? (
    <CheckCheck className="h-3.5 w-3.5 text-sky-400" />
  ) : (
    <Check className="h-3.5 w-3.5 text-text-muted" />
  );
}

export function ChatPanel({
  conversation,
  onClose,
  className,
}: {
  conversation: ChatConversation;
  onClose?: () => void;
  className?: string;
}) {
  const userId = useAuthStore((s) => s.userId);
  const storedMessages = useChatStore((s) => s.messagesByConversation[conversation.id]);
  const messages = storedMessages ?? EMPTY_CHAT_MESSAGES;
  const typingLabel = useChatStore((s) => s.typingByConversation[conversation.id] ?? null);
  const wsConnected = useChatStore((s) => s.wsConnected);
  const [draft, setDraft] = useState("");
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const bottomRef = useRef<HTMLDivElement>(null);
  const typingTimer = useRef<ReturnType<typeof setTimeout>>();

  const loadMessages = useCallback(async () => {
    setLoading(true);
    try {
      const data = await listChatMessages(conversation.id, { mark_read: true });
      useChatStore.getState().setMessages(conversation.id, data.items);
      setChatCache(chatCacheKeys.messages(conversation.id), data);
      await markChatConversationRead(conversation.id);
      sendChatSocketEvent({ type: "read", conversation_id: conversation.id });
    } catch (error) {
      toast.error("Could not load messages.");
    } finally {
      setLoading(false);
    }
  }, [conversation.id]);

  useEffect(() => {
    const conversationId = conversation.id;
    useChatStore.getState().setActiveConversationId(conversationId);
    joinChatConversation(conversationId);
    void loadMessages();
    return () => {
      if (useChatStore.getState().activeConversationId === conversationId) {
        useChatStore.getState().setActiveConversationId(null);
      }
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- load once per conversation id
  }, [conversation.id]);

  useEffect(() => {
    if (wsConnected) {
      joinChatConversation(conversation.id);
    }
  }, [conversation.id, wsConnected]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, typingLabel]);

  async function handleSend() {
    const content = draft.trim();
    if (!content || sending) return;
    setSending(true);
    setDraft("");
    try {
      if (wsConnected) {
        sendChatSocketEvent({
          type: "send_message",
          conversation_id: conversation.id,
          content,
        });
      } else {
        const message = await sendChatMessage(conversation.id, content);
        useChatStore.getState().appendMessage(conversation.id, message);
      }
    } catch {
      toast.error("Failed to send message.");
      setDraft(content);
    } finally {
      setSending(false);
    }
  }

  function handleDraftChange(value: string) {
    setDraft(value);
    if (typingTimer.current) clearTimeout(typingTimer.current);
    sendChatSocketEvent({ type: "typing", conversation_id: conversation.id });
    typingTimer.current = setTimeout(() => {
      sendChatSocketEvent({ type: "stopped_typing", conversation_id: conversation.id });
    }, 2000);
  }

  return (
    <div className={cn("flex h-full min-h-[420px] flex-col", className)}>
      <header className="flex items-center gap-3 border-b border-border px-4 py-3">
        {conversation.product_image ? (
          <img
            src={conversation.product_image}
            alt=""
            className="h-10 w-10 rounded-md object-cover"
          />
        ) : null}
        <div className="min-w-0 flex-1">
          <p className="truncate font-medium text-text-primary">{conversation.peer_name ?? "Chat"}</p>
          <p className="truncate text-xs text-text-muted">{conversation.product_name}</p>
        </div>
        {conversation.peer_online ? <Badge tone="green">Online</Badge> : null}
        {onClose ? (
          <button type="button" onClick={onClose} className="rounded-md p-2 text-text-muted hover:bg-elevated">
            <X className="h-4 w-4" />
          </button>
        ) : null}
      </header>

      <div className="flex-1 space-y-3 overflow-y-auto px-4 py-4">
        {loading ? (
          <>
            <Skeleton className="h-12 w-2/3" />
            <Skeleton className="ml-auto h-12 w-1/2" />
          </>
        ) : (
          messages.map((message) => {
            const isMine = message.sender_id === userId;
            return (
              <div key={message.id} className={cn("flex", isMine ? "justify-end" : "justify-start")}>
                <div
                  className={cn(
                    "max-w-[85%] rounded-lg px-3 py-2 text-sm",
                    isMine ? "bg-accent text-base" : "border border-border bg-elevated text-text-primary",
                  )}
                >
                  <p>{message.content}</p>
                  <div className="mt-1 flex items-center justify-end gap-1 text-[10px] opacity-80">
                    <span>{formatDate(message.created_at)}</span>
                    <MessageStatus isRead={message.is_read} isMine={isMine} />
                  </div>
                </div>
              </div>
            );
          })
        )}
        {typingLabel ? <p className="text-xs italic text-text-muted">{typingLabel}</p> : null}
        <div ref={bottomRef} />
      </div>

      <footer className="flex gap-2 border-t border-border p-3">
        <Input
          value={draft}
          onChange={(e) => handleDraftChange(e.target.value)}
          placeholder="Type a message..."
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              void handleSend();
            }
          }}
        />
        <Button onClick={() => void handleSend()} loading={sending} disabled={!draft.trim()}>
          <Send className="h-4 w-4" />
        </Button>
      </footer>
    </div>
  );
}

export function ProductChatButton({ product }: { product: Product }) {
  const role = useAuthStore((s) => s.role);
  const accessToken = useAuthStore((s) => s.accessToken);
  const unreadTotal = useChatStore((s) => s.unreadTotal);
  const [open, setOpen] = useState(false);
  const [conversation, setConversation] = useState<ChatConversation | null>(null);
  const [loading, setLoading] = useState(false);
  const openingRef = useRef(false);

  async function openChat() {
    if (openingRef.current) return;
    if (!accessToken || role !== "consumer") {
      toast.error("Sign in as a customer to chat with the seller.");
      return;
    }

    const cached = useChatStore
      .getState()
      .conversations.find((c) => c.product_id === product.id && c.seller_profile_id === product.seller.id);
    if (cached) {
      setConversation(cached);
      joinChatConversation(cached.id);
      setOpen(true);
      return;
    }

    openingRef.current = true;
    setLoading(true);
    try {
      const conv = await openChatConversation(product.id, product.seller.id);
      setConversation(conv);
      useChatStore.getState().upsertConversation(conv);
      joinChatConversation(conv.id);
      setOpen(true);
    } catch {
      toast.error("Could not start chat.");
    } finally {
      setLoading(false);
      openingRef.current = false;
    }
  }

  if (role === "seller") return null;

  return (
    <>
      <Button
        variant="secondary"
        className="w-full"
        onClick={() => void openChat()}
        loading={loading}
      >
        <MessageCircle className="h-4 w-4" />
        Chat with Seller
        {unreadTotal > 0 ? (
          <span className="ml-2 rounded-full bg-accent px-2 py-0.5 text-xs text-base">{unreadTotal}</span>
        ) : null}
      </Button>

      <Drawer open={open} onClose={() => setOpen(false)} title="Chat">
        {conversation ? <ChatPanel conversation={conversation} onClose={() => setOpen(false)} /> : null}
      </Drawer>
    </>
  );
}

export function UnreadChatBadge({ className }: { className?: string }) {
  const unread = useChatStore((s) => s.unreadTotal);
  if (!unread) return null;
  return (
    <span
      className={cn(
        "inline-flex min-w-5 items-center justify-center rounded-full bg-accent px-1.5 text-[10px] font-semibold text-base",
        className,
      )}
    >
      {unread > 99 ? "99+" : unread}
    </span>
  );
}
