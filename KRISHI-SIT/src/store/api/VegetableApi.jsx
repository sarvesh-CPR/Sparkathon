import { createApi, fetchBaseQuery } from "@reduxjs/toolkit/query/react";
import { API_URLS } from "../../config/api";

export const vegetableApi = createApi({
    reducerPath: "vegetableApi",
    baseQuery: fetchBaseQuery({
        baseUrl: API_URLS.vegetables,
    }),
    endpoints: (builder) => ({
        getVegetables: builder.query({
            query: () => "/vegetables",
        }),
        getVegetablesById: builder.query({
            query: (id) => `/vegetable?id=${id}`,
        }),
        getVegetablesByCategory: builder.query({
            query: (category) => `/vegetables/category?category=${category}`,
        }),
    })
})

export const { useGetVegetablesQuery, useGetVegetablesByIdQuery, useGetVegetablesByCategoryQuery } = vegetableApi;