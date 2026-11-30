/* Minimal stand-in for Juliet's std_testcase.h / std_testcase_io.h (written for RQ5, not copied from Juliet).
 * It only declares what the Juliet function snippets refer to, so that the analyzers can parse a snippet
 * given as a file of its own. Values of the global/static flags are as in Juliet. */
#ifndef RQ5_JULIET_STUB_H
#define RQ5_JULIET_STUB_H
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>
#include <limits.h>
#include <stdint.h>
#include <inttypes.h>
#include <time.h>
#include <math.h>
#include <ctype.h>
#include <alloca.h>
#include <sys/types.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <arpa/inet.h>
#include <unistd.h>

#define INVALID_SOCKET -1
#define SOCKET_ERROR -1
#define CLOSE_SOCKET close
#define SOCKET int
#define TCP_PORT 27015
#define IP_ADDRESS "127.0.0.1"
#define LISTEN_BACKLOG 5
#define CHAR_ARRAY_SIZE (3 * sizeof(data) + 2)
#define ALLOCA alloca
#define RAND32() ((rand()<<30) ^ (rand()<<15) ^ rand())
#define URAND31() (((unsigned)rand()<<30) ^ ((unsigned)rand()<<15) ^ rand())
#define RAND64() ((int64_t)RAND32() << 32 | RAND32())

typedef struct _twoIntsStruct { int intOne; int intTwo; } twoIntsStruct;
typedef struct _twoIntsStructPointer { twoIntsStruct *structFirst; } twoIntsStructPointer_unused;
typedef struct _charVoid { char charFirst[16]; void *voidSecond; void *voidThird; } charVoid;
typedef struct _structCharVoid { char *structFirst; } structCharVoid_unused;

extern const int GLOBAL_CONST_TRUE;
extern const int GLOBAL_CONST_FALSE;
extern const int GLOBAL_CONST_FIVE;
extern int globalTrue;
extern int globalFalse;
extern int globalFive;
int globalReturnsTrue(void);
int globalReturnsFalse(void);
int globalReturnsTrueOrFalse(void);

static const int STATIC_CONST_TRUE = 1;
static const int STATIC_CONST_FALSE = 0;
static const int STATIC_CONST_FIVE = 5;
static int staticTrue = 1;
static int staticFalse = 0;
static int staticFive = 5;
static int staticReturnsTrue(void) { return 1; }
static int staticReturnsFalse(void) { return 0; }

void printLine(const char *line);
void printWLine(const wchar_t *line);
void printIntLine(int intNumber);
void printShortLine(short shortNumber);
void printFloatLine(float floatNumber);
void printLongLine(long longNumber);
void printLongLongLine(int64_t longLongIntNumber);
void printSizeTLine(size_t sizeTNumber);
void printHexCharLine(char charHex);
void printWcharLine(wchar_t wideChar);
void printUnsignedLine(unsigned unsignedNumber);
void printHexUnsignedCharLine(unsigned char unsignedCharacter);
void printDoubleLine(double doubleNumber);
void printStructLine(const twoIntsStruct *structTwoIntsStruct);
void printBytesLine(const unsigned char *bytes, size_t numBytes);
#endif
