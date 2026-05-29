import { useEffect, type ReactNode } from "react";

import { getChatUnreadCount } from "@/lib/api/chat";
import { chatCacheKeys, setChatCache } from "@/lib/chat-data-cache";
import { useChatWebSocket } from "@/hooks/use-chat-websocket";
import { useAuthStore } from "@/store/auth-store";
import { useChatStore } from "@/store/chat-store";

export function ChatProvider({ children }: { children: ReactNode }) {
  const accessToken = useAuthStore((s) => s.accessToken);
  const role = useAuthStore((s) => s.role);

  const chatEnabled = Boolean(accessToken && (role === "consumer" || role === "seller" || role === "admin"));
  useChatWebSocket(chatEnabled);

  useEffect(() => {
    if (!chatEnabled) {
      useChatStore.getState().reset();
      return;
    }

    void getChatUnreadCount()
      .then((res) => {
        useChatStore.getState().setUnreadTotal(res.total_unread);
        setChatCache(chatCacheKeys.unread, res);
      })
      .catch(() => undefined);
  }, [chatEnabled, accessToken]);

  return children;
}
