package controllers

import (
	"context"
	"encoding/json"
	"net/http"
	"regexp"
	"strings"
	"time"

	"auth/models"

	"github.com/golang-jwt/jwt/v4"
	"go.mongodb.org/mongo-driver/bson"
	"go.mongodb.org/mongo-driver/bson/primitive"
	"go.mongodb.org/mongo-driver/mongo"
	"golang.org/x/crypto/bcrypt"
)

var UserCollection *mongo.Collection
var JwtKey []byte

var emailPattern = regexp.MustCompile(`^[^@\s]+@[^@\s]+\.[^@\s]+$`)

type SignupReq struct {
	FirstName       string `json:"first_name"`
	LastName        string `json:"last_name"`
	Email           string `json:"email"`
	Phone           string `json:"phone"`
	Password        string `json:"password"`
	ConfirmPassword string `json:"confirm_password"`
	Role            string `json:"role"`
}

type LoginReq struct {
	Email    string `json:"email"`
	Password string `json:"password"`
	Role     string `json:"role"`
}

func writeJSONError(w http.ResponseWriter, status int, message string) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(map[string]string{"error": message})
}

func decodeJSON(w http.ResponseWriter, r *http.Request, target interface{}) error {
	decoder := json.NewDecoder(http.MaxBytesReader(w, r.Body, 64<<10))
	decoder.DisallowUnknownFields()
	return decoder.Decode(target)
}

func validateSignup(req SignupReq) string {
	req.Email = strings.TrimSpace(strings.ToLower(req.Email))
	if strings.TrimSpace(req.FirstName) == "" || strings.TrimSpace(req.LastName) == "" {
		return "first_name and last_name are required"
	}
	if !emailPattern.MatchString(req.Email) {
		return "valid email is required"
	}
	if len(req.Password) < 8 || len(req.Password) > 128 {
		return "password must be between 8 and 128 characters"
	}
	if req.Password != req.ConfirmPassword {
		return "passwords do not match"
	}
	if req.Role != "farmer" && req.Role != "customer" && req.Role != "driver" {
		return "invalid role"
	}
	return ""
}

func issueToken(user models.User) (string, error) {
	token := jwt.NewWithClaims(jwt.SigningMethodHS256, jwt.MapClaims{
		"userId": user.ID.Hex(),
		"role":   user.Role,
		"iss":    "krishi-auth",
		"exp":    time.Now().Add(24 * time.Hour).Unix(),
	})
	return token.SignedString(JwtKey)
}

func Signup(w http.ResponseWriter, r *http.Request) {
	var req SignupReq
	if err := decodeJSON(w, r, &req); err != nil {
		writeJSONError(w, http.StatusBadRequest, "invalid request body")
		return
	}
	req.Email = strings.TrimSpace(strings.ToLower(req.Email))
	if message := validateSignup(req); message != "" {
		writeJSONError(w, http.StatusBadRequest, message)
		return
	}

	ctx, cancel := context.WithTimeout(r.Context(), 10*time.Second)
	defer cancel()
	count, err := UserCollection.CountDocuments(ctx, bson.M{"email": req.Email})
	if err != nil {
		writeJSONError(w, http.StatusInternalServerError, "database error")
		return
	}
	if count > 0 {
		writeJSONError(w, http.StatusConflict, "user already exists")
		return
	}

	hashed, err := bcrypt.GenerateFromPassword([]byte(req.Password), bcrypt.DefaultCost)
	if err != nil {
		writeJSONError(w, http.StatusInternalServerError, "unable to secure password")
		return
	}
	user := models.User{
		ID: primitive.NewObjectID(), FirstName: strings.TrimSpace(req.FirstName),
		LastName: strings.TrimSpace(req.LastName), Email: req.Email, Phone: strings.TrimSpace(req.Phone),
		Password: string(hashed), Role: req.Role,
	}
	if _, err = UserCollection.InsertOne(ctx, user); err != nil {
		writeJSONError(w, http.StatusInternalServerError, "database error")
		return
	}
	token, err := issueToken(user)
	if err != nil {
		writeJSONError(w, http.StatusInternalServerError, "unable to create session")
		return
	}
	user.Password = ""
	w.Header().Set("Content-Type", "application/json")
	_ = json.NewEncoder(w).Encode(map[string]interface{}{"token": token, "user": user})
}

func Login(w http.ResponseWriter, r *http.Request) {
	var req LoginReq
	if err := decodeJSON(w, r, &req); err != nil {
		writeJSONError(w, http.StatusBadRequest, "invalid request body")
		return
	}
	req.Email = strings.TrimSpace(strings.ToLower(req.Email))
	if !emailPattern.MatchString(req.Email) || req.Password == "" ||
		(req.Role != "farmer" && req.Role != "customer" && req.Role != "driver" && req.Role != "admin") {
		writeJSONError(w, http.StatusUnauthorized, "invalid credentials")
		return
	}

	ctx, cancel := context.WithTimeout(r.Context(), 10*time.Second)
	defer cancel()
	var user models.User
	if err := UserCollection.FindOne(ctx, bson.M{"email": req.Email, "role": req.Role}).Decode(&user); err != nil ||
		bcrypt.CompareHashAndPassword([]byte(user.Password), []byte(req.Password)) != nil {
		writeJSONError(w, http.StatusUnauthorized, "invalid credentials")
		return
	}
	token, err := issueToken(user)
	if err != nil {
		writeJSONError(w, http.StatusInternalServerError, "unable to create session")
		return
	}
	user.Password = ""
	w.Header().Set("Content-Type", "application/json")
	_ = json.NewEncoder(w).Encode(map[string]interface{}{"token": token, "user": user})
}

func VerifyToken(w http.ResponseWriter, r *http.Request) {
	authHeader := strings.TrimSpace(r.Header.Get("Authorization"))
	if !strings.HasPrefix(authHeader, "Bearer ") {
		writeJSONError(w, http.StatusUnauthorized, "missing token")
		return
	}
	tokenStr := strings.TrimSpace(strings.TrimPrefix(authHeader, "Bearer "))
	claims := jwt.MapClaims{}
	token, err := jwt.ParseWithClaims(tokenStr, claims, func(t *jwt.Token) (interface{}, error) {
		if t.Method != jwt.SigningMethodHS256 {
			return nil, jwt.ErrSignatureInvalid
		}
		return JwtKey, nil
	})
	if err != nil || token == nil || !token.Valid {
		writeJSONError(w, http.StatusUnauthorized, "invalid token")
		return
	}
	userID, ok := claims["userId"].(string)
	if !ok || userID == "" {
		writeJSONError(w, http.StatusUnauthorized, "invalid token")
		return
	}
	oid, err := primitive.ObjectIDFromHex(userID)
	if err != nil {
		writeJSONError(w, http.StatusUnauthorized, "invalid token")
		return
	}
	ctx, cancel := context.WithTimeout(r.Context(), 10*time.Second)
	defer cancel()
	var user models.User
	if err := UserCollection.FindOne(ctx, bson.M{"_id": oid}).Decode(&user); err != nil {
		writeJSONError(w, http.StatusUnauthorized, "user not found")
		return
	}
	user.Password = ""
	w.Header().Set("Content-Type", "application/json")
	_ = json.NewEncoder(w).Encode(map[string]interface{}{"valid": true, "user": user})
}
