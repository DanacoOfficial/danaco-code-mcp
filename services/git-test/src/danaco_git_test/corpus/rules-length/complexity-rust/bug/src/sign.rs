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
