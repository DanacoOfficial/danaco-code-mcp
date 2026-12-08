/// Returns the index of the last value.
#[must_use]
pub fn last_index(values: &[i32]) -> usize {
    values.len().saturating_sub(1)
}

#[cfg(test)]
mod tests {
    use super::last_index;

    #[test]
    fn last_index_of_three() {
        assert_eq!(last_index(&[1, 2, 3]), 2);
    }
}
