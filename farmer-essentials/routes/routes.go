package routes

import (
	"farmer-esentials/controllers"
	"net/http"
	"path/filepath"

	"github.com/gorilla/mux"
)

func ProductRoutes() *mux.Router {
	r := mux.NewRouter()

	imagesDir := filepath.Join(".", "images")
	r.PathPrefix("/images/").Handler(http.StripPrefix("/images/", http.FileServer(http.Dir(imagesDir))))
	r.HandleFunc("/products", controllers.GetAllProducts).Methods(http.MethodGet)

	r.HandleFunc("/products/category", controllers.GetProductsByCategory).Methods(http.MethodGet)
	r.HandleFunc("/products/{id}", controllers.GetProductByID).Methods(http.MethodGet)

	return r
}
