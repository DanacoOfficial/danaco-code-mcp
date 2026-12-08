/// Sumuje wartości.
pub fn total(values: &[i32]) -> i32 {  // BUG
    let mut result = 0;
    for value in values {
        result += value;
    }
    result
}
