// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
//
// Module:           src/lib.rs
// Responsibility:   Plik przypadku rust-weak-test-mutation (wariant fixed) korpusu obszaru mutation programu GitTest.
// Dependencies:     brak
// Author:           Danaco Official
// Version:          1.0.0
// License:          see the LICENSE file or https://www.danaco-group.pl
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

// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// Support: support@danaco-group.pl
