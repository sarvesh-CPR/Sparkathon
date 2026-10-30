import { createApi, fetchBaseQuery } from "@reduxjs/toolkit/query/react";
import { API_URLS } from "../../config/api";

export const cropsApi = createApi({
    reducerPath: "cropsApi",
    baseQuery: fetchBaseQuery({
        baseUrl: API_URLS.crops,
    }),
    refetchOnMountOrArgChange: true,          // ADD THIS
    refetchOnFocus: true,                     // ADD THIS
    refetchOnReconnect: true,
    endpoints: (builder) => ({
        getCrops: builder.query({
            query: () => "/crops",
        }),
        getCropsById: builder.query({
            query: (id) => `/crop?id=${id}`,
        }),
        getCropsByCategory: builder.query({
            query: (category) => `/crops/category?category=${category}`,
        }),
    })
})

export const { useGetCropsQuery, useGetCropsByIdQuery, useGetCropsByCategoryQuery } = cropsApi;