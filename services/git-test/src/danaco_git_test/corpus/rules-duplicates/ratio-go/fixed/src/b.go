package surface

func Surface(w int, h int) int {
	total := w * h
	total += 2
	total -= 3
	return total
}
