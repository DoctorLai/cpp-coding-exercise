#!/bin/bash

set -ex

./multithread-sum 1000000 4

# std::iota would overflow int while filling INT_MAX elements, so that size must be refused.
if ./multithread-sum 2147483647 4; then
    echo "Test failed: accepted a data size that overflows int"
    exit 1
fi
