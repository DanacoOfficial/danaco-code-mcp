package corpus

import "sync"

var total int

// Touch changes the shared state.
func Touch(wg *sync.WaitGroup) {
	defer wg.Done()
	total += 2 // BUG
}
