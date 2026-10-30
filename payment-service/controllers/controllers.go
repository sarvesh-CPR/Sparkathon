package controllers

import (
	"context"
	"encoding/json"
	"fmt"
	"net/http"
	"os"
	"strconv"
	"strings"
	"time"

	"payment-service/models"

	"github.com/golang-jwt/jwt/v5"
	"github.com/stripe/stripe-go/v78"
	"github.com/stripe/stripe-go/v78/checkout/session"
)

type PaymentController struct {
	JwtKey      []byte
	CartURL     string
	RentalsURL  string
	FrontendURL string
	HTTPClient  *http.Client
}

type cartResponse struct {
	Items []struct {
		Name     string  `json:"name"`
		Price    float64 `json:"price"`
		Quantity int64   `json:"quantity"`
	} `json:"items"`
}

type rentalResponse struct {
	ID                int    `json:"_id"`
	Name              string `json:"name"`
	Category          string `json:"category"`
	RentalPricePerDay int    `json:"rentalPricePerDay"`
	Availability      bool   `json:"availability"`
	Provider          string `json:"provider"`
}

func (pc *PaymentController) VerifyToken(r *http.Request) (string, error) {
	const prefix = "Bearer "
	authHeader := strings.TrimSpace(r.Header.Get("Authorization"))
	if !strings.HasPrefix(authHeader, prefix) {
		return "", fmt.Errorf("missing bearer token")
	}

	tokenString := strings.TrimSpace(strings.TrimPrefix(authHeader, prefix))
	if tokenString == "" {
		return "", fmt.Errorf("missing bearer token")
	}

	claims := jwt.MapClaims{}
	token, err := jwt.ParseWithClaims(tokenString, claims, func(t *jwt.Token) (interface{}, error) {
		if t.Method != jwt.SigningMethodHS256 {
			return nil, fmt.Errorf("unexpected signing method")
		}
		return pc.JwtKey, nil
	})
	if err != nil || token == nil || !token.Valid {
		return "", fmt.Errorf("invalid token")
	}

	userID, ok := claims["userId"].(string)
	if !ok || userID == "" {
		return "", fmt.Errorf("userId missing in token")
	}
	return userID, nil
}

func (pc *PaymentController) VerifySession(w http.ResponseWriter, r *http.Request) {
	userID, err := pc.VerifyToken(r)
	if err != nil {
		http.Error(w, "unauthorized", http.StatusUnauthorized)
		return
	}

	sessionID := strings.TrimSpace(r.URL.Query().Get("session_id"))
	if sessionID == "" {
		http.Error(w, "missing session_id", http.StatusBadRequest)
		return
	}
	if os.Getenv("SECRET_KEY") == "" {
		http.Error(w, "payment service is not configured", http.StatusServiceUnavailable)
		return
	}

	stripe.Key = os.Getenv("SECRET_KEY")
	s, err := session.Get(sessionID, nil)
	if err != nil {
		http.Error(w, "failed to retrieve session", http.StatusBadGateway)
		return
	}

	if s.Metadata["userId"] != userID {
		http.Error(w, "session does not belong to user", http.StatusForbidden)
		return
	}
	if s.PaymentStatus != "paid" {
		http.Error(w, "payment is not completed", http.StatusConflict)
		return
	}

	w.Header().Set("Content-Type", "application/json")
	_ = json.NewEncoder(w).Encode(s)
}

func (pc *PaymentController) CreateCheckoutSession(w http.ResponseWriter, r *http.Request) {
	userID, err := pc.VerifyToken(r)
	if err != nil {
		http.Error(w, "unauthorized", http.StatusUnauthorized)
		return
	}

	var body models.CheckoutRequest
	decoder := json.NewDecoder(http.MaxBytesReader(w, r.Body, 64<<10))
	if err := decoder.Decode(&body); err != nil {
		http.Error(w, "invalid body", http.StatusBadRequest)
		return
	}
	if body.Mode != "cart" && body.Mode != "booking" {
		http.Error(w, "invalid checkout mode", http.StatusBadRequest)
		return
	}
	if os.Getenv("SECRET_KEY") == "" {
		http.Error(w, "payment service is not configured", http.StatusServiceUnavailable)
		return
	}

	var lineItems []*stripe.CheckoutSessionLineItemParams
	metadata := map[string]string{"userId": userID, "mode": body.Mode}

	switch body.Mode {
	case "cart":
		items, err := pc.loadCartItems(r.Context(), r, userID)
		if err != nil {
			http.Error(w, "unable to load cart", http.StatusBadGateway)
			return
		}
		if len(items) == 0 {
			http.Error(w, "cart is empty", http.StatusBadRequest)
			return
		}
		for _, item := range items {
			if item.Quantity <= 0 || item.Price < 0 {
				http.Error(w, "cart contains invalid data", http.StatusBadRequest)
				return
			}
			lineItems = append(lineItems, &stripe.CheckoutSessionLineItemParams{
				PriceData: &stripe.CheckoutSessionLineItemPriceDataParams{
					Currency: stripe.String("inr"),
					ProductData: &stripe.CheckoutSessionLineItemPriceDataProductDataParams{
						Name: stripe.String(item.Name),
					},
					UnitAmount: stripe.Int64(int64(item.Price * 100)),
				},
				Quantity: stripe.Int64(item.Quantity),
			})
		}
	case "booking":
		if body.RideData.VehicleID <= 0 || body.RideData.Days <= 0 {
			http.Error(w, "vehicleId and positive days are required", http.StatusBadRequest)
			return
		}
		rental, err := pc.loadRental(r.Context(), body.RideData.VehicleID)
		if err != nil || !rental.Availability {
			http.Error(w, "vehicle is unavailable", http.StatusBadRequest)
			return
		}
		total := rental.RentalPricePerDay * body.RideData.Days
		lineItems = append(lineItems, &stripe.CheckoutSessionLineItemParams{
			PriceData: &stripe.CheckoutSessionLineItemPriceDataParams{
				Currency: stripe.String("inr"),
				ProductData: &stripe.CheckoutSessionLineItemPriceDataProductDataParams{
					Name: stripe.String(rental.Name),
				},
				UnitAmount: stripe.Int64(int64(rental.RentalPricePerDay * 100)),
			},
			Quantity: stripe.Int64(int64(body.RideData.Days)),
		})
		metadata["vehicleId"] = strconv.Itoa(rental.ID)
		metadata["vehicleName"] = rental.Name
		metadata["vehicleCategory"] = rental.Category
		metadata["partnerName"] = rental.Provider
		metadata["pickup"] = strings.TrimSpace(body.RideData.Pickup)
		metadata["destination"] = strings.TrimSpace(body.RideData.Destination)
		metadata["days"] = strconv.Itoa(body.RideData.Days)
		metadata["totalFare"] = strconv.Itoa(total)
	}

	stripe.Key = os.Getenv("SECRET_KEY")
	frontendURL := strings.TrimRight(pc.FrontendURL, "/")
	successPath := "/cart-success"
	if body.Mode == "booking" {
		successPath = "/booking-success"
	}
	params := &stripe.CheckoutSessionParams{
		PaymentMethodTypes: stripe.StringSlice([]string{"card"}),
		LineItems:          lineItems,
		Mode:               stripe.String("payment"),
		SuccessURL:         stripe.String(frontendURL + successPath + "?session_id={CHECKOUT_SESSION_ID}"),
		CancelURL:          stripe.String(frontendURL + "/payment-cancel"),
		Metadata:           metadata,
	}

	s, err := session.New(params)
	if err != nil {
		http.Error(w, "failed to create checkout session", http.StatusBadGateway)
		return
	}
	w.Header().Set("Content-Type", "application/json")
	_ = json.NewEncoder(w).Encode(map[string]string{"url": s.URL})
}

func (pc *PaymentController) loadCartItems(ctx context.Context, r *http.Request, userID string) ([]struct {
	Name     string
	Price    float64
	Quantity int64
}, error) {
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, strings.TrimRight(pc.CartURL, "/")+"/cart", nil)
	if err != nil {
		return nil, err
	}
	req.Header.Set("Authorization", r.Header.Get("Authorization"))
	resp, err := pc.HTTPClient.Do(req)
	if err != nil {
		return nil, err
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		return nil, fmt.Errorf("cart returned %d", resp.StatusCode)
	}
	var raw cartResponse
	if err := json.NewDecoder(resp.Body).Decode(&raw); err != nil {
		return nil, err
	}
	items := make([]struct {
		Name     string
		Price    float64
		Quantity int64
	}, 0, len(raw.Items))
	for _, item := range raw.Items {
		items = append(items, struct {
			Name     string
			Price    float64
			Quantity int64
		}{Name: item.Name, Price: item.Price, Quantity: item.Quantity})
	}
	_ = userID
	return items, nil
}

func (pc *PaymentController) loadRental(ctx context.Context, id int) (rentalResponse, error) {
	var rental rentalResponse
	url := fmt.Sprintf("%s/rentals/%d", strings.TrimRight(pc.RentalsURL, "/"), id)
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, url, nil)
	if err != nil {
		return rental, err
	}
	resp, err := pc.HTTPClient.Do(req)
	if err != nil {
		return rental, err
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		return rental, fmt.Errorf("rental returned %d", resp.StatusCode)
	}
	err = json.NewDecoder(resp.Body).Decode(&rental)
	return rental, err
}

func NewPaymentController(jwtKey []byte) *PaymentController {
	return &PaymentController{
		JwtKey:      jwtKey,
		CartURL:     getEnv("CART_URL", "http://localhost:8008"),
		RentalsURL:  getEnv("RENTALS_URL", "http://localhost:8095"),
		FrontendURL: getEnv("FRONTEND_URL", "http://localhost:5173"),
		HTTPClient:  &http.Client{Timeout: 5 * time.Second},
	}
}

func getEnv(key, fallback string) string {
	if value := strings.TrimSpace(os.Getenv(key)); value != "" {
		return value
	}
	return fallback
}
