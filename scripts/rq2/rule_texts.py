"""Short rule descriptions for the RQ2 explanation templates.

All texts are our own one-line paraphrases, written for this thesis. They are NOT the official
MISRA C:2012 / CERT C / CWE texts (the MISRA rule texts are copyrighted and are not reproduced).
Keys are the rule numbers used by the cppcheck MISRA addon ("misra-c2012-<key>").
"""

MISRA = {
    "2.2": "code whose result is never used (dead code) should be removed",
    "2.3": "a type is declared but never used",
    "2.4": "a struct, union or enum tag is declared but never used",
    "2.7": "a function parameter is never used",
    "3.1": "a comment must not contain the start of another comment (/* or //)",
    "4.1": "an octal or hexadecimal escape sequence must be clearly terminated",
    "5.6": "a typedef name must not be reused for anything else",
    "5.7": "a struct, union or enum tag name must not be reused for anything else",
    "5.8": "a name with external linkage must not be reused for another object or function",
    "5.9": "a name with internal linkage (static) should not be reused elsewhere in the project",
    "7.1": "octal constants (a leading 0) should not be used",
    "7.2": "an unsigned integer constant needs a 'u' or 'U' suffix",
    "7.3": "a lowercase 'l' suffix on a constant is easily confused with the digit 1",
    "7.4": "a string literal may only be assigned to a pointer to const char",
    "8.2": "a function declaration must be a full prototype with named parameters",
    "8.5": "an external object or function should be declared once, in exactly one file",
    "8.7": "an object or function used in only one translation unit should not have external linkage (make it static)",
    "8.9": "an object used in only one function should be defined inside that function",
    "8.10": "an inline function should be declared static",
    "8.11": "an extern array declaration should state the array size",
    "8.12": "an implicitly numbered enumerator must not get the same value as another enumerator",
    "8.14": "the restrict qualifier should not be used",
    "9.2": "the initializer of an array, struct or union must be enclosed in braces that follow its structure",
    "10.1": "an operand has an unsuitable essential type for this operator (e.g. a signed or boolean value in a bitwise or shift operation)",
    "10.3": "a value is assigned to an object of a narrower essential type or of a different essential type category",
    "10.4": "both operands of an arithmetic or comparison operator should have the same essential type category (e.g. not signed mixed with unsigned)",
    "10.5": "a value is cast to an unsuitable essential type",
    "10.6": "the result of a composite expression is assigned to a wider type, although it was computed in the narrower type",
    "10.7": "a composite expression is combined with an operand of a wider type, although it was computed in the narrower type",
    "10.8": "the result of a composite expression is cast to a wider type or to a different essential type category",
    "11.1": "a pointer to a function is converted to or from another type",
    "11.2": "a pointer to an incomplete type is converted to or from another type",
    "11.3": "a pointer to one object type is cast to a pointer to a different object type",
    "11.4": "a pointer to an object is converted to or from an integer type",
    "11.5": "a void pointer is converted to a pointer to an object type",
    "11.6": "a void pointer is cast to or from an arithmetic type",
    "11.8": "a cast removes a const or volatile qualifier from the pointed-to type",
    "11.9": "a null pointer constant should be written as NULL, not as a plain integer",
    "12.1": "operator precedence should be made explicit with parentheses",
    "12.2": "a shift amount must be between 0 and one less than the bit width of the shifted operand",
    "12.3": "the comma operator should not be used (this includes several declarators in one declaration)",
    "13.3": "an increment or decrement (++/--) should be the only side effect in its expression",
    "13.4": "the result of an assignment should not be used as a value",
    "14.2": "a for loop should have the simple well-formed shape: one loop counter, initialised, tested and updated only in the loop header",
    "14.4": "the condition of an if or loop should be a real boolean expression (write `p != NULL`, not `p`)",
    "15.1": "goto should not be used",
    "15.4": "a loop should have at most one break or goto that leaves it",
    "15.5": "a function should have a single exit point, at its end",
    "15.6": "the body of an if, else or loop should always be a compound statement in braces",
    "15.7": "an if ... else if chain should end with a final else",
    "16.3": "every switch clause should end with an unconditional break",
    "16.4": "every switch should have a default label",
    "16.6": "a switch should have at least two clauses",
    "17.1": "the variable-argument features of <stdarg.h> should not be used",
    "17.2": "a function should not call itself, directly or indirectly (recursion)",
    "17.3": "a function must be declared before it is called (no implicit declaration)",
    "17.7": "the return value of a non-void function should be used (or explicitly cast to void)",
    "17.8": "a function parameter should not be modified inside the function",
    "18.4": "the +, -, += and -= operators should not be applied to pointers (use array indexing)",
    "19.2": "the union keyword should not be used",
    "20.1": "#include should only be preceded by other preprocessor directives or comments",
    "20.2": "a header file name must not contain ', \", \\ or comment characters",
    "20.4": "a macro must not have the same name as a keyword",
    "20.5": "#undef should not be used",
    "20.7": "a macro parameter used in an expression should be enclosed in parentheses",
    "20.9": "every identifier used in an #if or #elif condition must be #defined before it is evaluated",
    "20.10": "the # and ## preprocessor operators should not be used",
    "20.13": "a line starting with # must be a valid preprocessor directive",
    "20.14": "#else, #elif and #endif must be in the same file as their #if",
    "21.1": "#define or #undef is applied to a reserved identifier or a standard library name",
    "21.2": "a reserved identifier or standard library name is declared",
    "21.3": "the dynamic memory functions of <stdlib.h> (malloc, calloc, realloc, free) should not be used",
    "21.4": "<setjmp.h> (setjmp/longjmp) should not be used",
    "21.5": "<signal.h> should not be used",
    "21.6": "the standard library input/output functions (<stdio.h>) should not be used",
    "21.8": "abort, exit, getenv and system from <stdlib.h> should not be used",
    "21.10": "the standard library time and date functions should not be used",
    "21.16": "the pointer arguments of memcmp must point to a suitable type (not e.g. structs, floats or strings)",
}

CERT = {
    "ARR30-C": "a pointer or array index goes outside the bounds of the array",
    "ARR38-C": "a library function is called with a size or element count that does not fit the buffer",
    "INT30-C": "an unsigned integer operation can wrap around",
    "INT31-C": "an integer conversion can lose or misinterpret data",
    "MEM31-C": "dynamically allocated memory is not freed when it is no longer needed",
    "STR31-C": "the destination buffer may be too small for the string and its terminating null character",
}

CWE = {
    "CWE121": "stack-based buffer overflow",
    "CWE122": "heap-based buffer overflow",
    "CWE134": "use of an externally controlled format string",
    "CWE190": "integer overflow",
    "CWE369": "division by zero",
    "CWE476": "NULL pointer dereference",
}

# Juliet variant keyword (from the test-case file name) -> what goes wrong. First match wins.
JULIET_VARIANTS = {
    "CWE190": [
        ("_add", "a value from an untrusted or extreme source is increased by an addition without checking that it stays below the maximum of its type"),
        ("_preinc", "a value from an untrusted or extreme source is incremented without checking that it stays below the maximum of its type"),
        ("_postinc", "a value from an untrusted or extreme source is incremented without checking that it stays below the maximum of its type"),
        ("_multiply", "a value from an untrusted or extreme source is multiplied without checking that the product fits its type"),
        ("_square", "a value from an untrusted or extreme source is squared without checking that the result fits its type"),
    ],
    "CWE134": [
        ("", "data from outside the program is passed as the format string of a printf-style function instead of as an argument to a fixed format such as \"%s\""),
    ],
    "CWE121": [],  # filled below (shared with CWE122)
    "CWE122": [],
    "CWE369": [("", "a value that can be zero is used as a divisor without a check")],
    "CWE476": [("", "a pointer that can be NULL is dereferenced without a check")],
}
_BUFFER = [
    ("CWE129", "an array index from an untrusted or extreme source is used without checking it against the array bounds"),
    ("CWE131", "the buffer is allocated with a wrong size calculation (bytes instead of elements), so the following copy writes past its end"),
    ("CWE135", "the buffer size is computed with the wrong string length function for wide characters, so the copy writes past its end"),
    ("CWE193", "the destination buffer has no room for the terminating null character (off by one)"),
    ("CWE805", "the copy length is taken from the source size, although the destination buffer is smaller"),
    ("CWE806", "the copy length is taken from the source string, which can be longer than the destination buffer"),
    ("type_overrun", "the copy uses the size of the whole struct instead of the size of the member buffer, overwriting the following member"),
    ("sizeof", "memory is allocated with the size of a pointer instead of the size of the object, so the write goes past the allocation"),
    ("_src_", "the source string is longer than the destination buffer and is copied without a length check"),
    ("_dest_", "the destination buffer is smaller than the data copied into it"),
    ("", "data is written past the end of the buffer"),
]
JULIET_VARIANTS["CWE121"] = _BUFFER
JULIET_VARIANTS["CWE122"] = _BUFFER

CLEAN = "No violation found in this code."
