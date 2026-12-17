#!/bin/bash

set -euo pipefail

output=$(./parallel-transform)
if [ "$output" != "Sum of numbers from 1 to 100: 5050" ]; then
    echo "Test failed: unexpected output: $output"
    exit 1
fi

echo "Test passed"
