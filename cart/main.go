package main

import (
	"context"
	"log"
	"net/http"
	"os"
	"time"

	"github.com/gorilla/mux"
	"github.com/joho/godotenv"
	"github.com/rs/cors"

	"cart/controllers" // <-- CHANGE THIS
	"cart/routes"      // <-- CHANGE THIS

	"go.mongodb.org/mongo-driver/bson"
	"go.mongodb.org/mongo-driver/mongo"
	"go.mongodb.org/mongo-driver/mongo/options"
)

func main() {

	// 1) Load environment variables
	err := godotenv.Load()
	if err != nil {
		log.Println("⚠️ No .env file found, using system environment variables.")
	}

	// 2) Read JWT secret
	JWT_SECRET := os.Getenv("JWT_SECRET")
	if JWT_SECRET == "" {
		log.Fatal("❌ ERROR: JWT_SECRET is not set in environment!")
	}

	// 3) MongoDB connection -----------------------------
	mongoURI := os.Getenv("MONGO_URI")
	if mongoURI == "" {
		mongoURI = "mongodb://localhost:27017"
	}

	log.Println("📡 Connecting to MongoDB...")
	clientOptions := options.Client().ApplyURI(mongoURI)

	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()

	client, err := mongo.Connect(ctx, clientOptions)
	if err != nil {
		log.Fatal("❌ MongoDB connection failed:", err)
	}
	if err := client.Ping(ctx, nil); err != nil {
		log.Fatal("❌ MongoDB ping failed:", err)
	}
	defer client.Disconnect(context.Background())

	// Choose database + collection
	db := client.Database("krishi")         // 🍃 Change DB name if you want
	cartCollection := db.Collection("cart") // our cart collection
	if _, err := cartCollection.Indexes().CreateOne(ctx, mongo.IndexModel{
		Keys:    bson.D{{Key: "userId", Value: 1}, {Key: "itemId", Value: 1}, {Key: "service", Value: 1}},
		Options: options.Index().SetUnique(true),
	}); err != nil {
		log.Fatal("❌ Failed to create cart index:", err)
	}

	log.Println("✅ MongoDB connected!")

	// 4) Initialize Controller --------------------------------
	cc := controllers.NewCartController(cartCollection, []byte(JWT_SECRET))

	// 5) HTTP Router ------------------------------------------
	router := mux.NewRouter()
	routes.RegisterCartRoutes(router, cc)

	// 6) CORS SETUP -------------------------------------------
	c := cors.New(cors.Options{
		AllowedOrigins:   []string{"http://localhost:5173"}, // React dev port
		AllowedMethods:   []string{"GET", "POST", "PATCH", "DELETE", "OPTIONS"},
		AllowedHeaders:   []string{"Authorization", "Content-Type"},
		AllowCredentials: true,
	})

	handler := c.Handler(router)

	// 7) Start Server -----------------------------------------
	log.Println("🚀 KRISHI Cart Service is running on port :8008")
	server := &http.Server{
		Addr:              getEnv("CART_ADDR", ":8008"),
		Handler:           handler,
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
