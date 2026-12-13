package openapi

import (
	"encoding/json"
	"testing"
)

func TestWidget(t *testing.T) {
	var widget Widget
	if err := json.Unmarshal([]byte(`{"serial":"ABC","note":null}`), &widget); err != nil {
		t.Fatal(err)
	}
	if widget.GetSerial() != "ABC" || !widget.HasNote() || widget.GetNote() != "" {
		t.Fatalf("unexpected widget: %+v", widget)
	}
}
