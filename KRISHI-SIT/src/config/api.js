const env = import.meta.env;

export const API_URLS = {
    auth: env.VITE_AUTH_API_URL || "http://localhost:8080",
    cart: env.VITE_CART_API_URL || "http://localhost:8008",
    payment: env.VITE_PAYMENT_API_URL || "http://localhost:8086",
    crops: env.VITE_CROPS_API_URL || "http://localhost:8000",
    vegetables: env.VITE_VEGETABLES_API_URL || "http://localhost:8001",
    fruits: env.VITE_FRUITS_API_URL || "http://localhost:8002",
    pulses: env.VITE_PULSES_API_URL || "http://localhost:8003",
    rentals: env.VITE_RENTALS_API_URL || "http://localhost:8095",
    essentials: env.VITE_ESSENTIALS_API_URL || "http://localhost:8090",
    coldStorage: env.VITE_COLD_STORAGE_API_URL || "http://localhost:8085",
    godowns: env.VITE_GODOWNS_API_URL || "http://localhost:8010",
};
