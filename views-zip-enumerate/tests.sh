#!/bin/bash

set -euo pipefail

# zip stops at the end of the shorter range, so every character gets exactly one index.
expected="Enumerating string: ab
Index: 0, Character: a
Index: 1, Character: b
Enumerating string: C
Index: 0, Character: C"

output=$(./views-zip-enumerate ab C)
if [ "$output" != "$expected" ]; then
    echo "Test failed: unexpected output:"
    echo "$output"
    exit 1
fi

# Without arguments the program prints its usage and enumerates a default string.
usage=$(./views-zip-enumerate 2>&1 >/dev/null)
if ! grep -q '^Usage: ' <<<"$usage"; then
    echo "Test failed: missing usage message"
    exit 1
fi
if [ "$(./views-zip-enumerate 2>/dev/null | wc -l)" -ne 14 ]; then
    echo "Test failed: the default string should produce 14 lines"
    exit 1
fi

./views-zip-enumerate 1234 ABCD >/dev/null

echo "Test passed"
