#!/bin/bash

set -euo pipefail

output=$(./fold-left-fold-right)
expected="Fold left (sum): 15
Fold right (sum): 15
Fold left with ranges (sum): 15
Fold right with ranges (sum): 15
Fold left first element (sum): 15
Fold right last element (sum): 15"

if [ "$output" != "$expected" ]; then
    echo "Test failed: unexpected output:"
    echo "$output"
    exit 1
fi

echo "Test passed"
