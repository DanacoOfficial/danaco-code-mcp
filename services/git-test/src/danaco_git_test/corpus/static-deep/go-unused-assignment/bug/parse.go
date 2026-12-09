// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
//
// Module:           parse.go
// Responsibility:   Plik przypadku go-unused-assignment (wariant bug) korpusu obszaru static-deep programu GitTest.
// Dependencies:     brak
// Author:           Danaco Official
// Version:          1.0.0
// License:          see the LICENSE file or https://www.danaco-group.pl
package corpus

import "strconv"

// Parse converts the text to a number and returns zero on error.
func Parse(text string) int {
	value, err := strconv.Atoi(text) // BUG
	value, err = strconv.Atoi(text + "0")
	if err != nil {
		return 0
	}
	return value
}

// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// Support: support@danaco-group.pl
