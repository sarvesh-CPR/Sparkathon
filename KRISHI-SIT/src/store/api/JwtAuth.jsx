/* eslint-disable react-refresh/only-export-components */
import { createApi, fetchBaseQuery } from "@reduxjs/toolkit/query/react";
import { API_URLS } from "../../config/api";

export const JwtAuth = createApi({
    reducerPath: "JwtAuth",
    baseQuery: fetchBaseQuery({
        baseUrl: API_URLS.auth,
        prepareHeaders: (headers, { getState }) => {
            const token = getState()?.auth?.token;
            if (token) headers.set("Authorization", `Bearer ${token}`);
            return headers;
        },
    }),
    endpoints: (builder) => ({
        signupUser: builder.mutation({
            query: (body) => ({ url: "/signup", method: "POST", body }),
        }),
        loginUser: builder.mutation({
            query: (body) => ({ url: "/login", method: "POST", body }),
        }),
        verifyToken: builder.query({
            query: () => "/verify",
        }),
    }),
});

export const {
    useSignupUserMutation,
    useLoginUserMutation,
    useVerifyTokenQuery
} = JwtAuth;
