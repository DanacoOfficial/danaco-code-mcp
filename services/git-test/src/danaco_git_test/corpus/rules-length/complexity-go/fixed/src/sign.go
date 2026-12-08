package sign

// Sign zwraca znak liczby.
func Sign(value int) string {
	if value > 0 {
		return "plus"
	}
	return "zero"
}
