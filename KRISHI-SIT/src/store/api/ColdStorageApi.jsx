import { createApi, fetchBaseQuery } from "@reduxjs/toolkit/query/react";
import { API_URLS } from "../../config/api";

export const coldStorageApi = createApi({
    reducerPath: "coldStorageApi",
    baseQuery: fetchBaseQuery({
        baseUrl: API_URLS.coldStorage
    }),
    endpoints: (builder) => ({
        getColdStorages: builder.query({
            query: () => "/cold-storages",
        }),
    })
})

export const { useGetColdStoragesQuery } = coldStorageApi;