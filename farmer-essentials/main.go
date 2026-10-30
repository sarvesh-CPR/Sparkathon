package main

import (
	"context"
	"log"
	"net/http"
	"os"
	"time"

	"farmer-esentials/controllers"
	"farmer-esentials/routes"

	"github.com/gorilla/handlers"
	"go.mongodb.org/mongo-driver/mongo"
	"go.mongodb.org/mongo-driver/mongo/options"
)

func main() {

	mongoURI := os.Getenv("MONGO_URI")
	if mongoURI == "" {
		mongoURI = "mongodb://localhost:27017"
	}
	client, err := mongo.NewClient(options.Client().ApplyURI(mongoURI))
	if err != nil {
		log.Fatal(err)
	}

	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()
	if err := client.Connect(ctx); err != nil {
		log.Fatal("MongoDB connection failed:", err)
	}
	if err := client.Ping(ctx, nil); err != nil {
		log.Fatal("MongoDB ping failed:", err)
	}
	defer client.Disconnect(context.Background())

	log.Println("Connected to MongoDB!")

	controllers.ProductCollection = client.Database("krishi").Collection("products")

	// ------------------------------
	// RUN SEED ONLY ONE TIME
	// ------------------------------
	// SeedProducts(controllers.ProductCollection)
	// ------------------------------
	// After seeding, comment it:
	// // SeedProducts(controllers.ProductCollection)
	// ------------------------------

	r := routes.ProductRoutes()

	cors := handlers.CORS(
		handlers.AllowedOrigins([]string{"*"}),
		handlers.AllowedMethods([]string{"GET"}),
		handlers.AllowedHeaders([]string{"Content-Type"}),
	)

	log.Println("Product Service running at http://localhost:8090")
	server := &http.Server{
		Addr:              getEnv("ESSENTIAL_ADDR", ":8090"),
		Handler:           cors(r),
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
