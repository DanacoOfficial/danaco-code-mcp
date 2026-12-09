// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
//
// Module:           counter.go
// Responsibility:   Plik przypadku go-data-race (wariant fixed) korpusu obszaru race programu GitTest.
// Dependencies:     brak
// Author:           Danaco Official
// Version:          1.0.0
// License:          see the LICENSE file or https://www.danaco-group.pl
package corpus

import (
	"sync"
	"sync/atomic"
)

var count atomic.Int64

// Increment adds one to the counter.
func Increment(wg *sync.WaitGroup) {
	defer wg.Done()
	count.Add(1)
}

// Count returns the counter.
func Count() int { return int(count.Load()) }

// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// Support: support@danaco-group.pl
