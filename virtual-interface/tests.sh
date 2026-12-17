#!/bin/bash

set -euo pipefail

# Each call through Shape* dispatches to the derived class's area().
expected="Area of shape 1: 78.5397
Area of shape 2: 24"

output=$(./virtual-interface)
if [ "$output" != "$expected" ]; then
    echo "Test failed: unexpected output:"
    echo "$output"
    exit 1
fi

echo "Test passed"
