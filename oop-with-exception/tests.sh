#!/bin/bash

set -euo pipefail

# B is fully constructed before A's constructor throws, so B's destructor runs; A's destructor never does.
expected="B's constructor called.
A's constructor called.
B's destructor called.
Caught exception: Exception in A's constructor"

output=$(./oop-with-exception)
if [ "$output" != "$expected" ]; then
    echo "Test failed: unexpected output:"
    echo "$output"
    exit 1
fi

echo "Test passed"
