struct Pair {
    int left;
    int right;
};

int add(int a, int b) {
    int result;
    result = a + b;
    return result;
}

int main() {
    int i;
    int total;
    int values[5];
    struct Pair p;

    i = 0;
    total = 0;

    values[0] = 2;
    values[1] = 4;
    values[2] = 6;
    values[3] = 8;
    values[4] = 10;

    while (i < 5) {
        total = add(total, values[i]);
        i = i + 1;
    }

    if (total > 20) {
        print(total);
    } else {
        print(i);
    }

    return total;
}
