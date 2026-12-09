// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
//
// Module:           src/sign.rs
// Responsibility:   Plik przypadku complexity-rust (wariant bug) korpusu obszaru rules-length programu GitTest.
// Dependencies:     brak
// Author:           Danaco Official
// Version:          1.0.0
// License:          see the LICENSE file or https://www.danaco-group.pl
/// Zwraca znak liczby.
pub fn sign(value: i32) -> &'static str {  // BUG
    if value > 0 {
        return "plus";
    }
    if value < 0 {
        return "minus";
    }
    "zero"
}

// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// Support: support@danaco-group.pl
