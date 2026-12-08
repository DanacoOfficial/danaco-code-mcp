/// Returns the first value.
#[must_use]
pub fn first(values: &[i32]) -> i32 {
    values.first().copied().unwrap_or(0)
}
