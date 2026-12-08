package sign

// Sign zwraca znak liczby.
func Sign(value int) string {  // BUG
	if value > 0 {
		return "plus"
	}
	if value < 0 {
		return "minus"
	}
	return "zero"
}
