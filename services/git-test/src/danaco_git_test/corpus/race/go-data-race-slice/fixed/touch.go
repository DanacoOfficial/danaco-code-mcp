package corpus

import "sync"

var items []int
var guard sync.Mutex

// Touch changes the shared state.
func Touch(wg *sync.WaitGroup) {
	defer wg.Done()
	guard.Lock()
	items = append(items, 1)
	guard.Unlock()
}
