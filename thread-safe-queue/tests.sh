#!/bin/bash

set -euo pipefail

output=$(./thread-safe-queue)

values() {
    printf '%s\n' "$output" | sed -n "s/^$1: //p" | tr '\n' ' '
}

# The single-threaded part dequeues 1, 2, 3 in FIFO order.
if [ "$(printf '%s\n' "$output" | head -n 3 | tr '\n' ' ')" != "1 2 3 " ]; then
    echo "Test failed: the single-threaded part did not dequeue 1 2 3"
    exit 1
fi

# However the threads interleave, every value is produced and consumed exactly once, in FIFO order.
for action in Enqueued Dequeued; do
    if [ "$(values "$action")" != "1 2 3 4 5 6 7 8 9 " ]; then
        echo "Test failed: unexpected $action values: $(values "$action")"
        echo "$output"
        exit 1
    fi
done

echo "Test passed"
