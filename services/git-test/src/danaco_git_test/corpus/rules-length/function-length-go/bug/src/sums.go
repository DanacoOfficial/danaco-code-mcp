package sums

// Total sumuje wartości.
func Total(values []int) int {  // BUG
	result := 0
	for _, value := range values {
		result += value
	}
	return result
}
