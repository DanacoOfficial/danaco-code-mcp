package corpus

// Price returns the price of the quantity.
func Price(quantity int) int {
	if quantity > 10 {
		return quantity * 9
	}
	return quantity * 10
}
