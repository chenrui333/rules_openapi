package openapi

import (
	"encoding/json"
	"reflect"
	"testing"
)

func TestWidget(t *testing.T) {
	for _, tc := range []struct {
		json    string
		hasNote bool
		note    string
	}{
		{`{"serial":"ABC"}`, false, ""},
		{`{"serial":"ABC","note":null}`, true, ""},
		{`{"serial":"ABC","note":"ready"}`, true, "ready"},
	} {
		t.Run(tc.json, func(t *testing.T) {
			var widget Widget
			if err := json.Unmarshal([]byte(tc.json), &widget); err != nil {
				t.Fatal(err)
			}
			if widget.GetSerial() != "ABC" || widget.HasNote() != tc.hasNote || widget.GetNote() != tc.note {
				t.Fatalf("unexpected widget: %+v", widget)
			}
			data, err := json.Marshal(widget)
			if err != nil {
				t.Fatal(err)
			}
			var got, want map[string]any
			if err := json.Unmarshal(data, &got); err != nil {
				t.Fatal(err)
			}
			if err := json.Unmarshal([]byte(tc.json), &want); err != nil {
				t.Fatal(err)
			}
			if !reflect.DeepEqual(got, want) {
				t.Fatalf("encoded %s, want %s", data, tc.json)
			}
		})
	}
}

func TestInvalidWidget(t *testing.T) {
	for _, data := range []string{`{"note":null}`, `{"serial":42}`, `{"serial":"ABC","note":false}`} {
		if err := json.Unmarshal([]byte(data), new(Widget)); err == nil {
			t.Errorf("accepted %s", data)
		}
	}
}
