/// Returns the first value.
#[must_use]
pub fn first(values: &[i32]) -> i32 {
    values[0] // BUG
}
