int main() {
    int a = 5;
    int b = 10;
    int c;
    float d = 2.5;

    // Test simple assignment
    c = a + b;

    // Test while loop
    while (a < b) {
        a = a + 1;
    }

    // Test if-else
    if (a == b) {
        print(a);
    } else {
        print(b);
    }

    // Test return
    return a;

    // Semantic errors (should trigger warnings)
    x = 3;        // x is undeclared
    int a = 99;   // a is redeclared
}
