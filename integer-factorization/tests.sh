#!/bin/bash

set -euo pipefail

fail() {
    echo "Test failed: $*"
    exit 1
}

# Trailing spaces after each factor are not significant.
factor() {
    ./integer-factorization "$@" | sed 's/ *$//'
}

./integer-factorization -h >/dev/null

expected="Factors of 1234: 2 617
Factors of 45678: 2 3 23 331
Factors of 360: 2 2 2 3 3 5
Factors of 97: 97
Factors of 1000000007: 1000000007
Factors of 3000000021: 3 1000000007"
[ "$(factor 1234 45678 360 97 1000000007 3000000021)" = "$expected" ] || fail "unexpected factorizations"

# Numbers below 2 have no prime factors; negative numbers must follow --.
[ "$(factor -- 1 0 -12)" = "Factors of 1:
Factors of 0:
Factors of -12:" ] || fail "unexpected output for numbers below 2"

for bad in abc 12abc 99999999999999999999 ''; do
    if ./integer-factorization -- "$bad" >/dev/null 2>&1; then
        fail "accepted invalid integer '$bad'"
    fi
done

if ./integer-factorization --unknown >/dev/null 2>&1; then
    fail "accepted an unknown option"
fi

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

printf '12\n35 49\n' >"$tmp/input.txt"
./integer-factorization -f "$tmp/input.txt" -o "$tmp/output.txt" 8
[ "$(sed 's/ *$//' "$tmp/output.txt")" = "Factors of 12: 2 2 3
Factors of 35: 5 7
Factors of 49: 7 7
Factors of 8: 2 2 2" ] || fail "unexpected output for --file and --output"

printf '12 x\n' >"$tmp/bad.txt"
if ./integer-factorization -f "$tmp/bad.txt" >/dev/null 2>&1; then
    fail "accepted an invalid integer in a file"
fi
if ./integer-factorization -f "$tmp/missing.txt" >/dev/null 2>&1; then
    fail "accepted a missing input file"
fi
if ./integer-factorization -o "$tmp/missing/output.txt" 7 >/dev/null 2>&1; then
    fail "accepted an output file that cannot be created"
fi

echo "All tests passed"
