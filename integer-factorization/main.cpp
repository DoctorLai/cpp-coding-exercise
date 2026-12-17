/**
 * This program factors integers into primes. It takes integers from the command
 * line or a file and prints their prime factorizations.
 *
 * Usage:
 *   ./integer-factorization [options] [integers...]
 * Options:
 *   -h, --help          Show this help message and exit
 *   -f, --file FILE     Read integers from FILE, separated by whitespace
 *   -o, --output FILE   Write output to FILE instead of stdout
 *
 * Invalid numbers and unreadable files are reported on stderr with exit status 1.
 */

#include <iostream>
#include <fstream>
#include <stdexcept>
#include <vector>
#include <string>
#include <getopt.h>
#include "factorization_algorithms.hpp"

void
print_help()
{
    std::cout << "Usage: ./integer-factorization [options] [integers...]\n"
              << "Options:\n"
              << "  -h, --help          Show this help message and exit\n"
              << "  -f, --file FILE     Read integers from FILE, separated by whitespace\n"
              << "  -o, --output FILE   Write output to FILE instead of stdout\n"
              << "Use -- before negative numbers, for example: ./integer-factorization -- -12\n";
}

// Parses the whole text as an integer. Rejects empty text, trailing characters such as "12abc", and values that do
// not fit in a long long.
bool
parse_integer(const std::string& text, long long& value)
{
    try {
        std::size_t used = 0;
        value = std::stoll(text, &used);
        return used == text.size();
    } catch (const std::logic_error&) { // std::invalid_argument or std::out_of_range
        return false;
    }
}

int
main(int argc, char* argv[])
{
    std::string input_file;
    std::string output_file;
    std::vector<long long> numbers;

    static struct option long_options[] = {
        {"help", no_argument, 0, 'h'},
        {"file", required_argument, 0, 'f'},
        {"output", required_argument, 0, 'o'},
        {0, 0, 0, 0}};

    int opt;
    while ((opt = getopt_long(argc, argv, "hf:o:", long_options, NULL)) != -1) {
        switch (opt) {
        case 'h':
            print_help();
            return 0;
        case 'f':
            input_file = optarg;
            break;
        case 'o':
            output_file = optarg;
            break;
        default:
            print_help();
            return 1;
        }
    }

    // Read numbers from file if specified
    if (!input_file.empty()) {
        std::ifstream infile(input_file);
        if (!infile) {
            std::cerr << "Error: cannot open input file '" << input_file << "'\n";
            return 1;
        }
        std::string token;
        while (infile >> token) {
            long long num = 0;
            if (!parse_integer(token, num)) {
                std::cerr << "Error: invalid integer '" << token << "' in " << input_file << "\n";
                return 1;
            }
            numbers.push_back(num);
        }
    }

    // Read numbers from command line arguments
    for (int index = optind; index < argc; index++) {
        long long num = 0;
        if (!parse_integer(argv[index], num)) {
            std::cerr << "Error: invalid integer '" << argv[index] << "'\n";
            return 1;
        }
        numbers.push_back(num);
    }

    // Prepare output stream
    std::ostream* out_stream = &std::cout;
    std::ofstream outfile;
    if (!output_file.empty()) {
        outfile.open(output_file);
        if (!outfile) {
            std::cerr << "Error: cannot open output file '" << output_file << "'\n";
            return 1;
        }
        out_stream = &outfile;
    }

    // Factor each number and output the result
    for (const auto& number : numbers) {
        std::vector<long long> factors;
        factors = trial_division(number);
        *out_stream << "Factors of " << number << ": ";
        for (const auto& factor : factors) {
            *out_stream << factor << " ";
        }
        *out_stream << "\n";
    }
    if (outfile.is_open()) {
        outfile.close();
    }
    return 0;
}
