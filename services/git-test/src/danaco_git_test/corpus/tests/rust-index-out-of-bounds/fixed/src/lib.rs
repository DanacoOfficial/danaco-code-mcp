/// Returns the value at the index.
#[must_use]
pub fn at(values: &[i32], index: usize) -> i32 {
    values.get(index).copied().unwrap_or(0)
}

#[cfg(test)]
mod tests {
    use super::at;

    #[test]
    fn at_end() {
        assert_eq!(at(&[1, 2, 3], 3), 0);
    }
}
