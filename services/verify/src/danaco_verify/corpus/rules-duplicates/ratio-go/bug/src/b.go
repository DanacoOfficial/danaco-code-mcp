package area

func Area(width int, height int) int {  // BUG
	result := width * height
	result += 1
	result -= 1
	return result
}
