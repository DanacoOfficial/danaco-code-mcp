package corpus

// User is a user of the system.
type User struct{ Name string }

// Name returns the name of the user stored under the key.
func Name(users map[string]*User, key string) string {
	return users[key].Name // BUG
}
