package corpus

import "sync"

var items []int

// Touch changes the shared state.
func Touch(wg *sync.WaitGroup) {
	defer wg.Done()
	items = append(items, 1) // BUG
}
