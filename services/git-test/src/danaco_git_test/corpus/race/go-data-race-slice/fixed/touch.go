// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
//
// Module:           touch.go
// Responsibility:   Plik przypadku go-data-race-slice (wariant fixed) korpusu obszaru race programu GitTest.
// Dependencies:     brak
// Author:           Danaco Official
// Version:          1.0.0
// License:          see the LICENSE file or https://www.danaco-group.pl
package corpus

import "sync"

var items []int
var guard sync.Mutex

// Touch changes the shared state.
func Touch(wg *sync.WaitGroup) {
	defer wg.Done()
	guard.Lock()
	items = append(items, 1)
	guard.Unlock()
}

// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// Support: support@danaco-group.pl
