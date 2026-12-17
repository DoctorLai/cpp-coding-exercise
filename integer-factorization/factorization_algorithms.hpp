/**
 * This header file declares the integer factorization algorithms.
 */

#ifndef FACTORIZATION_ALGORITHMS_H
#define FACTORIZATION_ALGORITHMS_H

#include <vector>

// Returns the prime factors of n in non-decreasing order; numbers below 2 have none.
std::vector<long long>
trial_division(long long n);

#endif // FACTORIZATION_ALGORITHMS_H
