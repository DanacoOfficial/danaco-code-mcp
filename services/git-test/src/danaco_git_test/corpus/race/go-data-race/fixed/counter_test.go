package corpus

import (
	"sync"
	"testing"
)

func TestIncrement(t *testing.T) {
	var wg sync.WaitGroup
	for i := 0; i < 50; i++ {
		wg.Add(1)
		go Increment(&wg)
	}
	wg.Wait()
	if Count() != 50 {
		t.Fatalf("count: %d", Count())
	}
}
