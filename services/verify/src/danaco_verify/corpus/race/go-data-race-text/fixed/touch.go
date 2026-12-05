package corpus

import "sync"

var text string
var guard sync.Mutex

// Touch changes the shared state.
func Touch(wg *sync.WaitGroup) {
	defer wg.Done()
	guard.Lock()
	text += "x"
	guard.Unlock()
}
