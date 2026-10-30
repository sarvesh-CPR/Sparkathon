import { createApi, fetchBaseQuery } from "@reduxjs/toolkit/query/react";
import { API_URLS } from "../../config/api";

export const rentalsApi = createApi({
    reducerPath: "rentalsApi",
    baseQuery: fetchBaseQuery({
        baseUrl: API_URLS.rentals
    }),
    endpoints: (builder) => ({

        // 1️⃣ GET ALL RENTALS
        getAllRentals: builder.query({
            query: () => "/rentals"
        }),

        // 2️⃣ GET BY CATEGORY
        getRentalsByCategory: builder.query({
            query: (category) => `/rentals/category?category=${category}`
        }),

        // 3️⃣ GET BY ID
        getRentalById: builder.query({
            query: (id) => `/rentals/${id}`
        })
    })
});

export const {
    useGetAllRentalsQuery,
    useGetRentalsByCategoryQuery,
    useGetRentalByIdQuery
} = rentalsApi;
