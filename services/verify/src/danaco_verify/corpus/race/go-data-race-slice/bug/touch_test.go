package corpus

import (
	"sync"
	"testing"
)

func TestTouch(t *testing.T) {
	var wg sync.WaitGroup
	for i := 0; i < 50; i++ {
		wg.Add(1)
		go Touch(&wg)
	}
	wg.Wait()
}
