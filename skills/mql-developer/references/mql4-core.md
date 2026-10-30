---
title: "MQL4 Core Language Reference (Build 600+)"
description: "Core syntax, data types, object-oriented programming, dynamic memory, preprocessor directives, and runtime lifecycle for MQL4 Build 600+."
category: "core-language"
---

# MQL4 Core Language Reference (Build 600+)

Authoritative reference for modern MQL4 development under the unified compiler runtime (Build 600+), featuring strict type enforcement, C++ style object-oriented capabilities, safe pointer management, and terminal event architecture.

## Table of Contents

- [Compiler Directives and Strict Mode](#compiler-directives-and-strict-mode)
- [Data Types and Memory Layout](#data-types-and-memory-layout)
- [Pointers and Dynamic Object Lifecycle](#pointers-and-dynamic-object-lifecycle)
- [Terminal Runtime and Event Architecture](#terminal-runtime-and-event-architecture)
- [Type-Safe Symbol and Market Information](#type-safe-symbol-and-market-information)
- [Error Handling and Diagnostic Recovery](#error-handling-and-diagnostic-recovery)
- [State Machine Architecture](#state-machine-architecture)
- [Cross-Reference & Architectural Alignment](#cross-reference--architectural-alignment)

---

## Compiler Directives and Strict Mode

Modern MQL4 applications must always operate in strict compilation mode to guarantee compiler diagnostics for uninitialized variables, out-of-bounds array access, and unsafe implicit type conversions.

```mql4
#property strict
#property show_inputs
#property copyright "Antigravity Engineering"
#property link      "https://antigravity.google"
#property version   "2.00"
```

### Key Preprocessor Directives

| Directive | Purpose | Invariant Rule |
| :--- | :--- | :--- |
| `#property strict` | Activates modern compiler type checking and memory rules | Mandatory on all `.mq4` and `.mqh` files |
| `#include <file.mqh>` | Includes header from standard include root (`Include/`) | Prefer angle brackets for library dependencies |
| `#include "file.mqh"` | Includes header relative to current directory | Use double quotes for project-local headers |
| `#define KEY VALUE` | Macro token replacement | Use `const` or `enum` instead of `#define` when possible |
| `#resource "\\path"` | Embeds binary resources (WAV, BMP, ONNX) into executable | Paths start with double backslash |

---

## Data Types and Memory Layout

MQL4 supports signed and unsigned integer types, IEEE-754 floating point numbers, and structural types.

```mql4
#property strict

// Integer Types
char     byteVal      = -128;             // 1 byte (-128 to 127)
uchar    unsignedByte = 255;              // 1 byte (0 to 255)
short    shortVal     = -32768;           // 2 bytes (-32,768 to 32,767)
ushort   uShortVal    = 65535;            // 2 bytes (0 to 65,535)
int      intVal       = -2147483648;      // 4 bytes (-2,147,483,648 to 2,147,483,647)
uint     uIntVal      = 4294967295U;      // 4 bytes (0 to 4,294,967,295)
long     longVal      = -9223372036854775807L; // 8 bytes (-9.22e18 to 9.22e18)
ulong    uLongVal     = 18446744073709551615ULL; // 8 bytes (0 to 1.84e19)

// Floating Point
float    floatVal     = 1.12345f;         // 4 bytes (7 significant digits)
double   doubleVal    = 1.123456789012345; // 8 bytes (15 significant digits)

// Domain Types
bool     flag         = true;             // 1 byte boolean
color    buyColor     = clrForestGreen;   // 4 bytes RGB
datetime expiryTime   = D'2026.12.31 23:59:59'; // 8 bytes Unix timestamp
string   symbolName   = "EURUSD";         // Dynamic unicode character string
```

### Floating-Point Comparison Invariant

Never compare floating point values with equality operator `==`. Always perform tolerance-based delta verification against half a point.

```mql4
#property strict

bool ArePricesEqual(const double priceA, const double priceB)
{
   const double point = SymbolInfoDouble(_Symbol, SYMBOL_POINT);
   return (MathAbs(priceA - priceB) < (point / 2.0));
}
```

---

## Pointers and Dynamic Object Lifecycle

In MQL4 Build 600+, classes are referenced through typed object pointers. Pointers created with `new` must be freed with `delete <pointer>;`. Taking the address of `this` via `&this` is illegal syntax that corrupts memory; always use `GetPointer(this)` to obtain the pointer to the current instance.

```mql4
#property strict

class CPricePoint
{
private:
   double               m_price;
   datetime             m_timestamp;

public:
                        CPricePoint(const double price) : m_price(price), m_timestamp(TimeCurrent()) {}
                       ~CPricePoint() {}

   double               GetPrice() const { return m_price; }
   void                 SetPrice(const double price) { m_price = price; }

   CPricePoint*         Self()
   {
      // GetPointer retrieves the valid typed instance pointer
      return GetPointer(this);
   }

   void                 Release()
   {
      // Object destruction must target dynamic instance pointer directly
      CPricePoint *selfPtr = GetPointer(this);
      if(CheckPointer(selfPtr) == POINTER_DYNAMIC)
         delete selfPtr;
   }
};

void ExecutePriceLifecycle()
{
   CPricePoint *point = new CPricePoint(1.0850);
   if(CheckPointer(point) == POINTER_DYNAMIC)
   {
      point.SetPrice(1.0855);
      delete point;
      point = NULL;
   }
}
```

---

## Terminal Runtime and Event Architecture

Every program module binds to a specific event lifecycle driven by the client terminal.

```mql4
#property strict

int OnInit()
{
   Print("Initializing Expert Advisor on ", _Symbol);
   return INIT_SUCCEEDED;
}

void OnDeinit(const int reason)
{
   PrintFormat("Deinitializing Expert Advisor. Reason code: %d", reason);
}

void OnTick()
{
   // Primary market data evaluation seam triggered on incoming tick
}

void OnTimer()
{
   // Periodic background processing triggered via EventSetTimer()
}

void OnChartEvent(const int id, const long &lparam, const double &dparam, const string &sparam)
{
   // Interactive UI and chart action dispatcher
}
```

---

## Type-Safe Symbol and Market Information

Legacy pre-build 600 market queries are deprecated. They force double return types and lack type safety. All modern code must query `SymbolInfoInteger()`, `SymbolInfoDouble()`, and `SymbolInfoString()`.

```mql4
#property strict

struct SymbolParameters
{
   int      digits;
   int      spreadPoints;
   int      stopLevelPoints;
   int      freezeLevelPoints;
   double   pointValue;
   double   tickSize;
   double   minLot;
   double   maxLot;
   double   lotStep;
};

bool LoadSymbolParameters(const string symbol, SymbolParameters &params)
{
   ResetLastError();

   params.digits            = (int)SymbolInfoInteger(symbol, SYMBOL_DIGITS);
   params.spreadPoints      = (int)SymbolInfoInteger(symbol, SYMBOL_SPREAD);
   params.stopLevelPoints   = (int)SymbolInfoInteger(symbol, SYMBOL_TRADE_STOPS_LEVEL);
   params.freezeLevelPoints = (int)SymbolInfoInteger(symbol, SYMBOL_TRADE_FREEZE_LEVEL);

   params.pointValue        = SymbolInfoDouble(symbol, SYMBOL_POINT);
   params.tickSize          = SymbolInfoDouble(symbol, SYMBOL_TRADE_TICK_SIZE);
   params.minLot            = SymbolInfoDouble(symbol, SYMBOL_VOLUME_MIN);
   params.maxLot            = SymbolInfoDouble(symbol, SYMBOL_VOLUME_MAX);
   params.lotStep           = SymbolInfoDouble(symbol, SYMBOL_VOLUME_STEP);

   if(GetLastError() != ERR_NO_ERROR)
   {
      PrintFormat("Failed to load symbol parameters for %s. Error: %d", symbol, GetLastError());
      return false;
   }
   return true;
}
```

---

## Error Handling and Diagnostic Recovery

Trade operations and runtime system calls must always inspect error codes and format 64-bit integer values using `%I64u` or `%llu`.

```mql4
#property strict

void LogOrderDiagnostics(const ulong ticket, const int errorCode)
{
   // 64-bit tickets require %I64u to prevent buffer overflow or negative display
   PrintFormat("Order execution fault for Ticket #%I64u | Error: %d", ticket, errorCode);
}
```

---

## State Machine Architecture

A clean state machine avoids unmanaged heap leaks by storing state instances by value or cleanly destroying dynamic handlers during transitions.

```mql4
#property strict

enum ENUM_EA_STATE
{
   STATE_INITIALIZING,
   STATE_SCANNING_SIGNALS,
   STATE_MONITORING_TRADE,
   STATE_COOLDOWN
};

class CStateBase
{
public:
   virtual             ~CStateBase() {}
   virtual void         OnTick() = 0;
};

class CStateMachine
{
private:
   ENUM_EA_STATE        m_currentState;

public:
                        CStateMachine() : m_currentState(STATE_INITIALIZING) {}
                       ~CStateMachine() {}

   void                 TransitionTo(const ENUM_EA_STATE newState)
   {
      m_currentState = newState;
   }

   ENUM_EA_STATE        GetState() const { return m_currentState; }
};
```

---

<a id="references"></a>
## Cross-Reference & Architectural Alignment

- **Parent Skill Guide**: [MQL Developer Skill Guide](../SKILL.md)
- **Domain Glossary**: [Algorithmic Trading & MQL Development Glossary](../../../GLOSSARY.md)
- **Architectural Decision Records (ADRs)**:
  - [ADR 0001: Plugin Architecture & Antigravity Packaging](../../../docs/adr/0001-mql-developer-plugin-architecture.md)
  - [ADR 0002: Cross-Platform MetaEditor Interoperability](../../../docs/adr/0002-cross-platform-metaeditor-interop.md)
  - [ADR 0003: MQL4 Primary Compatibility Strategy](../../../docs/adr/0003-mql4-primary-compatibility.md)
  - [ADR 0004: Execution Engine ECN Two-Step & Mutex](../../../docs/adr/0004-mql4-execution-engine-ecn-and-mutex.md)
- **Related Reference Modules**:
  - [Trading Operations & Position Management](trading-operations.md)
  - [Custom Indicators & Graphical Interfaces](indicators-and-ui.md)
  - [External Communication & REST APIs](external-communication.md)
  - [Strategy Tester, Simulation & Optimization](backtesting-simulation.md)
