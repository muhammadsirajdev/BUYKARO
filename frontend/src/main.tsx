import React from "react";
import ReactDOM from "react-dom/client";
import { Elements } from "@stripe/react-stripe-js";

import App from "@/App";
import { attachApiInterceptors } from "@/lib/api/client";
import { stripePromise } from "@/lib/stripe";
import "@/index.css";

attachApiInterceptors();

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <Elements stripe={stripePromise}>
      <App />
    </Elements>
  </React.StrictMode>,
);
