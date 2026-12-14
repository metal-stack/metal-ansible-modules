#!/bin/bash
failed=0

for file in test/*_test.py; do
    echo "Running tests in ${file}"
    python -m unittest -v "${file}" || failed=1
done

if [ $failed -eq 0 ]; then
    echo "All tests passed."
else
    echo "One or more tests have failed."
    exit 1
fi
