package corpus

import "testing"

func TestSum(t *testing.T) {
	if Sum([]int{1}) != 1 {
		t.Fatal("wrong sum")
	}
}
