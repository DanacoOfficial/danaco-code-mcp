package corpus

import "sync"

var count int

// Increment adds one to the counter.
func Increment(wg *sync.WaitGroup) {
	defer wg.Done()
	count++ // BUG
}

// Count returns the counter.
func Count() int { return count }
