// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
//
// Module:           price_test.go
// Responsibility:   Plik przypadku go-weak-test-mutation (wariant fixed) korpusu obszaru mutation programu GitTest.
// Dependencies:     brak
// Author:           Danaco Official
// Version:          1.0.0
// License:          see the LICENSE file or https://www.danaco-group.pl
package corpus

import "testing"

func TestPrice(t *testing.T) {
	cases := map[int]int{0: 0, 1: 10, 2: 20, 10: 100, 11: 99, 20: 180}
	for quantity, want := range cases {
		if got := Price(quantity); got != want {
			t.Fatalf("price(%d): %d", quantity, got)
		}
	}
}

// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// Support: support@danaco-group.pl
