#!/bin/bash

set -euo pipefail

# The resource is released exactly once, when consume_resource's parameter goes out of scope.
expected="=== create resource ===
Resource 1 acquired

=== borrow resource ===
Inspecting resource
Using resource 1

=== move ownership ===
r1 no longer owns the resource

=== transfer ownership to function ===
Consuming resource
Using resource 1
Resource 1 released
r2 no longer owns the resource

=== end of program ==="

output=$(./unique-ptr-basics)
if [ "$output" != "$expected" ]; then
    echo "Test failed: unexpected output:"
    echo "$output"
    exit 1
fi

echo "Test passed"
