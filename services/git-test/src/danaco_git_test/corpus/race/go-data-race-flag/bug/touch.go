package corpus

import "sync"

var ready bool

// Touch changes the shared state.
func Touch(wg *sync.WaitGroup) {
	defer wg.Done()
	ready = !ready // BUG
}
