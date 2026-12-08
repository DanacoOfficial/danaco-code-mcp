package corpus

import "testing"

func TestPrice(t *testing.T) {
	if Price(2) != 20 {
		t.Fatal("wrong price")
	}
}
