---
title: "MQL Strategy Tester, Optimization, and Simulation"
description: "Strategy tester modeling modes, multi-threaded optimization, sinput parameters, 64-bit pass handling, walk-forward analysis, and Monte Carlo robustness."
category: "backtesting-simulation"
---

# MQL Strategy Tester, Optimization, and Simulation

Comprehensive guide for backtesting execution models, high-performance parameter optimization, custom criterion scoring, and statistical robustness validation.

## Table of Contents

- [Execution Models and Tester Dynamics](#execution-models-and-tester-dynamics)
- [Input Parameter Modeling: input vs sinput](#input-parameter-modeling-input-vs-sinput)
- [Custom Optimization Scoring and Frame Handling](#custom-optimization-scoring-and-frame-handling)
- [64-Bit Pass Specifiers and Frame Diagnostics](#64-bit-pass-specifiers-and-frame-diagnostics)
- [Walk-Forward Analysis (WFA) Protocol](#walk-forward-analysis-wfa-protocol)
- [Monte Carlo Simulation and Stress Testing](#monte-carlo-simulation-and-stress-testing)
- [Lookahead Bias and Modeling Pitfalls](#lookahead-bias-and-modeling-pitfalls)
- [Cross-Reference & Architectural Alignment](#cross-reference--architectural-alignment)

---

## Execution Models and Tester Dynamics

The MetaTrader Strategy Tester provides several modeling modes balancing speed against simulation accuracy:

| Modeling Mode | Data Generation | Primary Use Case |
| :--- | :--- | :--- |
| **Every Tick Based on Real Ticks** | Broker real tick history with floating spread | Production validation for scalpers and grid systems |
| **Every Tick** | Synthesized fractal tick generation from M1 bars | General algorithmic verification |
| **1 Minute OHLC** | Bar 4-point prices (Open, High, Low, Close) | Rapid intermediate coarse screening |
| **Open Prices Only** | Bar open prices strictly on new bar events | High-speed portfolio and parameter optimization |

---

## Input Parameter Modeling: input vs sinput

Modern MQL supports `sinput` (static input) and group directives to organize user interfaces and prevent unnecessary exploration of constant parameters in optimization sweeps.

```mql4
#property strict

// Static input parameters cannot be varied during optimization sweeps
sinput string InpSectionRisk      = "=== Risk Settings ===";
input  double InpRiskPercent      = 1.5;   // Risk Percentage per Trade
input  double InpStopLossPips     = 30.0;  // Stop Loss in Pips
sinput int    InpMagicNumber      = 10101; // Strategy Magic Identifier

sinput string InpSectionSignal    = "=== Indicator Parameters ===";
input  int    InpFastPeriod       = 12;    // Fast Moving Average
input  int    InpSlowPeriod       = 26;    // Slow Moving Average
```

---

## Custom Optimization Scoring and Frame Handling

During genetic or full optimization sweeps, MetaTrader executes passes across cloud or local CPU agents. Custom objective functions are implemented in `OnTester()`.

```mql4
#property strict

double OnTester()
{
   const double equity       = AccountInfoDouble(ACCOUNT_EQUITY);
   const double initialDep   = 10000.0;
   const double netProfit    = equity - initialDep;
   const double maxDrawdown  = TesterStatistics(STAT_EQUITY_DDREL_PERCENT);

   if(maxDrawdown <= 0.0)
      return 0.0;

   // Custom fitness score: Recovery factor penalized by maximum relative drawdown
   const double fitnessScore = netProfit / maxDrawdown;
   return fitnessScore;
}
```

---

## 64-Bit Pass Specifiers and Frame Diagnostics

In distributed optimization networks, optimization pass IDs are 64-bit unsigned integers (`ulong`). Using format specifier `%d` truncates the identifier and displays negative or corrupted integers. Always format pass counters and tickets using `%I64u` or `%llu`.

```mql4
#property strict

class COptimizationReporter
{
public:
   static void LogPassMetrics(const ulong passId, const double profit, const double customFitness)
   {
      // Pass identifiers require %I64u formatting for 64-bit unsigned integers
      PrintFormat("Optimization Pass #%I64u completed | Profit: %.2f | Fitness Score: %.4f",
                  passId, profit, customFitness);
   }

   static void LogTradePass(const ulong passId, const ulong ticket, const double returnCode)
   {
      PrintFormat("Pass #%I64u Deal #%I64u executed with return: %.2f",
                  passId, ticket, returnCode);
   }
};
```

---

## Walk-Forward Analysis (WFA) Protocol

To avoid catastrophic curve-fitting, trading systems must undergo Walk-Forward Analysis:
1. **In-Sample (IS)**: Optimize strategy parameters over an initial window (e.g. 70% of historical span).
2. **Out-of-Sample (OOS)**: Test the top-ranked parameter sets on strictly unseen forward data (remaining 30%).
3. **Walk-Forward Efficiency (WFE)**: Ratio of annualized OOS return to annualized IS return. A WFE > 50–60% indicates statistical durability.

---

## Monte Carlo Simulation and Stress Testing

Monte Carlo analysis permutes trade sequence history to evaluate maximum probable drawdowns and risk of ruin under non-ideal sequencing.

```mql4
#property strict

class CMonteCarloEngine
{
private:
   double               m_tradePnL[];
   int                  m_tradeCount;

public:
                        CMonteCarloEngine() : m_tradeCount(0) {}
                       ~CMonteCarloEngine() {}

   void                 AddTrade(const double pnl)
   {
      ArrayResize(m_tradePnL, m_tradeCount + 1);
      m_tradePnL[m_tradeCount] = pnl;
      m_tradeCount++;
   }

   double               SimulateMaxDrawdown(const int iterations)
   {
      if(m_tradeCount < 2)
         return 0.0;

      double worstDrawdown = 0.0;
      for(int iter = 0; iter < iterations; iter++)
      {
         double peak = 0.0;
         double equity = 0.0;
         double maxDD = 0.0;

         for(int i = 0; i < m_tradeCount; i++)
         {
            // Uniform random permutation index
            const int randomIndex = MathRand() % m_tradeCount;
            equity += m_tradePnL[randomIndex];
            if(equity > peak)
               peak = equity;
            const double currentDD = peak - equity;
            if(currentDD > maxDD)
               maxDD = currentDD;
         }

         if(maxDD > worstDrawdown)
            worstDrawdown = maxDD;
      }

      return worstDrawdown;
   }
};
```

---

## Lookahead Bias and Modeling Pitfalls

Common backtesting pitfalls that invalidate live execution performance:

1. **Current Bar Lookahead (`bar 0`)**: Reading the close or high of the unclosed current developing bar (`iClose(_Symbol, PERIOD_CURRENT, 0)`). In live trading, bar 0 prices fluctuate continuously until the bar closes. Always evaluate signals on closed bars (`shift = 1`).
2. **Unsynchronized Multi-Timeframe Series**: Reading Higher Timeframe (HTF) data without verifying whether the corresponding HTF bar has closed.
3. **Zero Spread Assumption**: Always backtest with realistic variable spreads that include broker markup and commission fees.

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
  - [MQL4 Core Language Reference](mql4-core.md)
  - [Trading Operations & Position Management](trading-operations.md)
  - [Custom Indicators & Graphical Interfaces](indicators-and-ui.md)
  - [External Communication & REST APIs](external-communication.md)
