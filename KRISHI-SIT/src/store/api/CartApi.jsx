import { createApi, fetchBaseQuery } from "@reduxjs/toolkit/query/react";
import { API_URLS } from "../../config/api";

const baseQuery = fetchBaseQuery({
    baseUrl: API_URLS.cart,
    prepareHeaders: (headers, { getState }) => {
        const token = getState()?.auth?.token || localStorage.getItem("token");
        if (token) headers.set("Authorization", `Bearer ${token}`);
        headers.set("Content-Type", "application/json");
        return headers;
    },
});

export const cartApi = createApi({
    reducerPath: "cartApi",
    baseQuery,
    tagTypes: ["Cart"],
    endpoints: (builder) => ({
        getCart: builder.query({
            query: () => "/cart",
            providesTags: [{ type: "Cart", id: "LIST" }],
        }),
        addToCart: builder.mutation({
            query: (item) => ({
                url: "/cart/add",
                method: "POST",
                body: item,
            }),
            invalidatesTags: [{ type: "Cart", id: "LIST" }],
        }),
        updateCartQuantity: builder.mutation({
            query: ({ itemId, action }) => ({
                url: `/cart/update?action=${action}&itemId=${encodeURIComponent(itemId)}`,
                method: "PATCH",
            }),
            invalidatesTags: [{ type: "Cart", id: "LIST" }],
        }),
        removeFromCart: builder.mutation({
            query: (itemId) => ({
                url: `/cart/remove?itemId=${encodeURIComponent(itemId)}`,
                method: "DELETE",
            }),
            invalidatesTags: [{ type: "Cart", id: "LIST" }],
        }),
        clearCart: builder.mutation({
            query: () => ({
                url: "/cart/clear",
                method: "DELETE",
            }),
            invalidatesTags: [{ type: "Cart", id: "LIST" }],
        }),
    }),
});

export const {
    useGetCartQuery,
    useAddToCartMutation,
    useUpdateCartQuantityMutation,
    useRemoveFromCartMutation,
    useClearCartMutation,
} = cartApi;
