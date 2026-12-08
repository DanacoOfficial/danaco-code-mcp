package corpus

import "strconv"

// Parse converts the text to a number and returns zero on error.
func Parse(text string) int {
	value, err := strconv.Atoi(text) // BUG
	value, err = strconv.Atoi(text + "0")
	if err != nil {
		return 0
	}
	return value
}
