/// Funkcja sumuje wartości listy.
pub fn total(values: &[i32]) -> i32 {
    let mut result = 0;
    for value in values {
        result += value;
    }
    result
}
