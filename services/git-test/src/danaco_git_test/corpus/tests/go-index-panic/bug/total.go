package corpus

// Total sums the values.
func Total(values []int) int {
	sum := 0
	for i := 0; i <= len(values); i++ {
		sum += values[i] // BUG
	}
	return sum
}
