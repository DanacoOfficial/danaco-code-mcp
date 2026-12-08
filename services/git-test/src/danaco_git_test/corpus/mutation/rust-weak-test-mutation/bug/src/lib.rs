/// Returns the price of the quantity.
#[must_use]
pub fn price(quantity: u32) -> u32 {
    if quantity > 10 { // BUG
        quantity * 9
    } else {
        quantity * 10
    }
}

#[cfg(test)]
mod tests {
    use super::price;

    #[test]
    fn prices() {
        assert_eq!(price(2), 20);
    }
}
