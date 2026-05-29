import { create } from "zustand";

import type { CartResponse } from "@/types/api";

interface CartState {
  cart: CartResponse | null;
  loading: boolean;
  setCart: (cart: CartResponse | null) => void;
  setLoading: (loading: boolean) => void;
  clearCart: () => void;
}

export const useCartStore = create<CartState>((set) => ({
  cart: null,
  loading: false,
  setCart: (cart) => set({ cart }),
  setLoading: (loading) => set({ loading }),
  clearCart: () => set({ cart: null, loading: false }),
}));
