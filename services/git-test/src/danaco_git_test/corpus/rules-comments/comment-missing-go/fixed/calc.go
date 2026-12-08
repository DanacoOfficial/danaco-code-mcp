package calc

// Total sumuje wartości listy.
func Total(values []int) int {
	result := 0
	for _, value := range values {
		result += value
	}
	return result
}
