pub fn area(width: i32, height: i32) -> i32 {  // BUG
    let mut result = width * height;
    result += 1;
    result -= 1;
    result
}
