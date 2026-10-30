package models

type Item struct {
	ItemID   string `json:"itemId"`
	Service  string `json:"service"`
	Quantity int64  `json:"quantity"`
}

type RideData struct {
	VehicleID       int    `json:"vehicleId"`
	VehicleName     string `json:"vehicleName"`
	VehicleCategory string `json:"vehicleCategory"`
	Pickup          string `json:"pickup"`
	Destination     string `json:"destination"`
	Days            int    `json:"days"`
	PartnerName     string `json:"partnerName"`
	TotalFare       int    `json:"totalFare"`
}

type CheckoutRequest struct {
	Mode     string   `json:"mode"`
	Items    []Item   `json:"items"`
	RideData RideData `json:"rideData"`
}
