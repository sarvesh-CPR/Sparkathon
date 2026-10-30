package main

import (
	"log"
	"net/http"
	"os"
	"time"

	"payment-service/controllers"
	"payment-service/routes"

	"github.com/gorilla/mux"
	"github.com/joho/godotenv"
	"github.com/rs/cors"
)

func main() {

	godotenv.Load()

	r := mux.NewRouter()

	if os.Getenv("JWT_SECRET") == "" || os.Getenv("SECRET_KEY") == "" {
		log.Fatal("JWT_SECRET and SECRET_KEY must be configured")
	}

	pc := controllers.NewPaymentController([]byte(os.Getenv("JWT_SECRET")))

	paymentRouter := r.PathPrefix("/payment").Subrouter()
	routes.PaymentRoutes(paymentRouter, pc)

	corsHandler := cors.New(cors.Options{
		AllowedOrigins:   []string{getEnv("PAYMENT_ALLOWED_ORIGINS", "http://localhost:5173")},
		AllowedMethods:   []string{"GET", "POST", "OPTIONS"},
		AllowedHeaders:   []string{"Authorization", "Content-Type"},
		AllowCredentials: true,
	})

	log.Println("🔥 Payment service running on port 8086")
	server := &http.Server{
		Addr:              getEnv("PAYMENT_ADDR", ":8086"),
		Handler:           corsHandler.Handler(r),
		ReadHeaderTimeout: 5 * time.Second,
		ReadTimeout:       15 * time.Second,
		WriteTimeout:      30 * time.Second,
		IdleTimeout:       60 * time.Second,
	}
	log.Fatal(server.ListenAndServe())
}

func getEnv(key, fallback string) string {
	if value := os.Getenv(key); value != "" {
		return value
	}
	return fallback
}
