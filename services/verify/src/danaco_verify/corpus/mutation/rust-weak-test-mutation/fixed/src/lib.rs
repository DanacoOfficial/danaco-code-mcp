/// Returns the price of the quantity.
#[must_use]
pub fn price(quantity: u32) -> u32 {
    if quantity > 10 {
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
        assert_eq!(price(0), 0);
        assert_eq!(price(1), 10);
        assert_eq!(price(2), 20);
        assert_eq!(price(10), 100);
        assert_eq!(price(11), 99);
        assert_eq!(price(20), 180);
    }
}
