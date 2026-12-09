// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
//
// Module:           src/lib.rs
// Responsibility:   Plik przypadku rust-off-by-one-assertion (wariant fixed) korpusu obszaru tests programu GitTest.
// Dependencies:     brak
// Author:           Danaco Official
// Version:          1.0.0
// License:          see the LICENSE file or https://www.danaco-group.pl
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

// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// Support: support@danaco-group.pl
