package corpus

import "testing"

func TestPrice(t *testing.T) {
	if Price(11) != 99 {
		t.Fatalf("price: %d", Price(11)) // BUG
	}
}
