package corpus

import "testing"

func TestPrice(t *testing.T) {
	cases := map[int]int{0: 0, 1: 10, 2: 20, 10: 100, 11: 99, 20: 180}
	for quantity, want := range cases {
		if got := Price(quantity); got != want {
			t.Fatalf("price(%d): %d", quantity, got)
		}
	}
}
