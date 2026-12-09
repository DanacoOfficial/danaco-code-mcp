// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
//
// Module:           lookup.go
// Responsibility:   Plik przypadku go-nil-map-lookup (wariant fixed) korpusu obszaru static-deep programu GitTest.
// Dependencies:     brak
// Author:           Danaco Official
// Version:          1.0.0
// License:          see the LICENSE file or https://www.danaco-group.pl
package corpus

// User is a user of the system.
type User struct{ Name string }

// Name returns the name of the user stored under the key.
func Name(users map[string]*User, key string) string {
	if user, ok := users[key]; ok && user != nil {
		return user.Name
	}
	return ""
}

// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// Support: support@danaco-group.pl
