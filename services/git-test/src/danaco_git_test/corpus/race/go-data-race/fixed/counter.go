package corpus

import (
	"sync"
	"sync/atomic"
)

var count atomic.Int64

// Increment adds one to the counter.
func Increment(wg *sync.WaitGroup) {
	defer wg.Done()
	count.Add(1)
}

// Count returns the counter.
func Count() int { return int(count.Load()) }
