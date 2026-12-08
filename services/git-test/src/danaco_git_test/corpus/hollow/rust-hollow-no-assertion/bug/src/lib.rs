/// Doubles the value.
#[must_use]
pub fn double(value: i32) -> i32 {
    value * 2
}

#[cfg(test)]
mod tests {
    use super::double;

    #[test] fn doubles() { // BUG
        double(2);
    }
}
