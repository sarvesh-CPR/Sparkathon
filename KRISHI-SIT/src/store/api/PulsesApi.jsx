import { createApi, fetchBaseQuery } from "@reduxjs/toolkit/query/react";
import { API_URLS } from "../../config/api";

export const pulsesApi = createApi({
    reducerPath: "pulsesApi",
    baseQuery: fetchBaseQuery({
        baseUrl: API_URLS.pulses,
    }),
    endpoints: (builder) => ({
        getPulses: builder.query({
            query: () => "/pulses",
        }),
        getPulsesById: builder.query({
            query: (id) => `/pulse?id=${id}`,
        }),
    }),
});

export const { useGetPulsesQuery, useGetPulsesByIdQuery } = pulsesApi;
