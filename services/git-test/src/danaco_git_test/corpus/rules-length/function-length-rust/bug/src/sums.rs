// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
//
// Module:           src/sums.rs
// Responsibility:   Plik przypadku function-length-rust (wariant bug) korpusu obszaru rules-length programu GitTest.
// Dependencies:     brak
// Author:           Danaco Official
// Version:          1.0.0
// License:          see the LICENSE file or https://www.danaco-group.pl
/// Sumuje wartości.
pub fn total(values: &[i32]) -> i32 {  // BUG
    let mut result = 0;
    for value in values {
        result += value;
    }
    result
}

// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// Support: support@danaco-group.pl
