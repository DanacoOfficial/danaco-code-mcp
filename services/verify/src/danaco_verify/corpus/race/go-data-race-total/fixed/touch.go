package corpus

import "sync"

var total int
var guard sync.Mutex

// Touch changes the shared state.
func Touch(wg *sync.WaitGroup) {
	defer wg.Done()
	guard.Lock()
	total += 2
	guard.Unlock()
}
