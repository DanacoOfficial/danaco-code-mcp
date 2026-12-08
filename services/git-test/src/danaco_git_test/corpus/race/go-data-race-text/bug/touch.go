package corpus

import "sync"

var text string

// Touch changes the shared state.
func Touch(wg *sync.WaitGroup) {
	defer wg.Done()
	text += "x" // BUG
}
