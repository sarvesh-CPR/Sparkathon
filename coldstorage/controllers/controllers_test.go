package controllers

import (
	"encoding/json"
	"testing"

	"coldstorage/models"
)

func TestNormalizeColdStorageListReturnsEmptyArrayForNoRecords(t *testing.T) {
	got := normalizeColdStorageList(nil)
	if got == nil || len(got) != 0 {
		t.Fatalf("expected initialized empty slice, got %#v", got)
	}
	body, err := json.Marshal(got)
	if err != nil {
		t.Fatalf("marshal response: %v", err)
	}
	if string(body) != "[]" {
		t.Fatalf("expected JSON empty array, got %s", body)
	}
}

func TestNormalizeColdStorageListPreservesRecords(t *testing.T) {
	input := []models.ColdStorage{{Name: "Facility", City: "Pune", State: "Maharashtra"}}
	got := normalizeColdStorageList(input)
	if len(got) != 1 || got[0].Name != input[0].Name || got[0].City != input[0].City {
		t.Fatalf("expected source records to remain unchanged, got %#v", got)
	}
}
