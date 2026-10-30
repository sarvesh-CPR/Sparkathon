import { createApi, fetchBaseQuery } from "@reduxjs/toolkit/query/react";
import { API_URLS } from "../../config/api";

export const productApi = createApi({
    reducerPath: "productApi",
    baseQuery: fetchBaseQuery({
        baseUrl: API_URLS.essentials
    }),
    endpoints: (builder) => ({
        getAllProducts: builder.query({
            query: () => "/products"
        }),
        getAllProductsByCategory: builder.query({
            query: (category) => `/products/category?category=${category}`
        }),
        getAllProductsById: builder.query({
            query: (id) => `/products/${id}`,
        }),
    })
})

export const { useGetAllProductsQuery, useGetAllProductsByCategoryQuery, useGetAllProductsByIdQuery } = productApi;