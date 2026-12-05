package corpus

import "sync"

var ready bool
var guard sync.Mutex

// Touch changes the shared state.
func Touch(wg *sync.WaitGroup) {
	defer wg.Done()
	guard.Lock()
	ready = !ready
	guard.Unlock()
}
