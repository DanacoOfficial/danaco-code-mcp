/// Parses a number.
#[must_use]
pub fn parse(text: &str) -> i32 {
    text.parse().unwrap() // BUG
}
