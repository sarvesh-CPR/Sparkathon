import { createApi, fetchBaseQuery } from "@reduxjs/toolkit/query/react";
import { API_URLS } from "../../config/api";

export const paymentApi = createApi({
    reducerPath: "paymentApi",
    baseQuery: fetchBaseQuery({
        baseUrl: API_URLS.payment,
        prepareHeaders: (headers, { getState }) => {
            const token = getState()?.auth?.token || localStorage.getItem("token");
            if (token) headers.set("Authorization", `Bearer ${token}`);
            headers.set("Content-Type", "application/json");
            return headers;
        }
    }),
    endpoints: (builder) => ({
        createCheckoutSession: builder.mutation({
            query: (body) => ({
                url: "/payment/create-checkout-session",
                method: "POST",
                body,
            })
        }),
        verifySession: builder.query({
            query: (sessionId) => `/payment/verify-session?session_id=${encodeURIComponent(sessionId)}`,
        })
    })
});

export const {
    useCreateCheckoutSessionMutation,
    useVerifySessionQuery
} = paymentApi;
