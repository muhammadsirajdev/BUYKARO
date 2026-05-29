import { RouterProvider } from "react-router-dom";
import { Toaster } from "react-hot-toast";

import { ChatProvider } from "@/components/chat-provider";
import { router } from "@/routes/router";

function App() {
  return (
    <ChatProvider>
      <RouterProvider router={router} />
      <Toaster
        position="top-right"
        toastOptions={{
          className:
            "!rounded-md !border !border-border !bg-surface !px-4 !py-3 !text-sm !text-text-primary !shadow-card",
          success: {
            iconTheme: { primary: "#e8c547", secondary: "#0f0f0f" },
          },
          error: {
            iconTheme: { primary: "#e05252", secondary: "#0f0f0f" },
          },
        }}
      />
    </ChatProvider>
  );
}

export default App;
