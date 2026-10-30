import { createApi, fetchBaseQuery } from "@reduxjs/toolkit/query/react";
import { API_URLS } from "../../config/api";

export const godownApi = createApi({
    reducerPath: "godownApi",
    baseQuery: fetchBaseQuery({
        baseUrl: API_URLS.godowns,
    }),
    endpoints: (builder) => ({
        getAllGodowns: builder.query({
            query: () => "/godowns",
        }),
        getGodownsByState: builder.query({
            query: (state) => `/godowns/${state}`,
        }),
    })
})

export const {
    useGetAllGodownsQuery,
    useGetGodownsByStateQuery,
} = godownApi;