---
title: "MQL Custom Indicators and Graphical Interfaces"
description: "High-performance custom indicators, buffer math, OnCalculate optimization, DPI-aware GUI dashboards, and OnChartEvent dispatching in MQL4/MQL5."
category: "indicators-and-ui"
---

# MQL Custom Indicators and Graphical Interfaces

Architecture and implementation reference for custom technical indicators, mathematical buffer pipelines, interactive chart dashboards, and DPI-responsive user interfaces.

## Table of Contents

- [Custom Indicator Architecture](#custom-indicator-architecture)
- [Efficient OnCalculate Buffer Processing](#efficient-oncalculate-buffer-processing)
- [DPI Scaling and Resolution Awareness](#dpi-scaling-and-resolution-awareness)
- [Interactive Graphical Panels](#interactive-graphical-panels)
- [Chart Event Routing and Dispatch](#chart-event-routing-and-dispatch)
- [Deterministic UI Teardown and Cleanup](#deterministic-ui-teardown-and-cleanup)
- [Cross-Reference & Architectural Alignment](#cross-reference--architectural-alignment)

---

## Custom Indicator Architecture

MQL indicators map calculated data streams to graphical plots on either the main price chart or a separate sub-window.

```mql4
#property strict
#property indicator_separate_window
#property indicator_buffers 2
#property indicator_color1   clrDodgerBlue
#property indicator_color2   clrCrimson
#property indicator_width1   2
#property indicator_width2   2

double g_fastBuffer[];
double g_slowBuffer[];

int OnInit()
{
   IndicatorBuffers(2);

   SetIndexBuffer(0, g_fastBuffer);
   SetIndexStyle(0, DRAW_LINE);
   SetIndexLabel(0, "Fast Momentum");

   SetIndexBuffer(1, g_slowBuffer);
   SetIndexStyle(1, DRAW_LINE);
   SetIndexLabel(1, "Slow Momentum");

   IndicatorShortName("DualMomentumOscillator");
   return INIT_SUCCEEDED;
}
```

---

## Efficient OnCalculate Buffer Processing

Recalculating every historical bar on every incoming tick wastes CPU cycles and degrades terminal responsiveness. The `prev_calculated` parameter enables delta processing, limiting calculation strictly to uncalculated bars.

```mql4
#property strict

int OnCalculate(const int rates_total,
                const int prev_calculated,
                const datetime &time[],
                const double &open[],
                const double &high[],
                const double &low[],
                const double &close[],
                const long &tick_volume[],
                const long &volume[],
                const int &spread[])
{
   if(rates_total < 2)
      return 0;

   // Determine calculation start index based on previous calculations
   int limit = rates_total - prev_calculated;
   if(prev_calculated > 0)
      limit++; // Re-evaluate current developing bar

   for(int i = limit - 1; i >= 0; i--)
   {
      const double delta = close[i] - open[i];
      g_fastBuffer[i] = delta;
      g_slowBuffer[i] = (i < rates_total - 1) ? ((g_fastBuffer[i] + g_fastBuffer[i + 1]) / 2.0) : delta;
   }

   return rates_total;
}
```

---

## DPI Scaling and Resolution Awareness

Modern 4K and Retina displays require dynamic GUI coordinate scaling. Hardcoded pixel dimensions result in unreadable, micro-sized buttons or clipped text.

```mql4
#property strict

class CDpiScaler
{
public:
   static double GetScaleFactor()
   {
      const long dpi = TerminalInfoInteger(TERMINAL_SCREEN_DPI);
      if(dpi <= 96)
         return 1.0;
      return ((double)dpi / 96.0);
   }

   static int Scale(const int pixels)
   {
      const double factor = GetScaleFactor();
      return (int)MathRound(pixels * factor);
   }
};
```

---

## Interactive Graphical Panels

Chart dashboards use lightweight label and button objects (`OBJ_LABEL`, `OBJ_BUTTON`, `OBJ_RECTANGLE_LABEL`) bound to chart corners.

```mql4
#property strict

class CChartPanel
{
private:
   string               m_panelPrefix;
   int                  m_xOffset;
   int                  m_yOffset;
   int                  m_width;
   int                  m_height;

public:
                        CChartPanel(const string prefix, const int x, const int y, const int w, const int h)
                        : m_panelPrefix(prefix), m_xOffset(x), m_yOffset(y), m_width(w), m_height(h) {}
                       ~CChartPanel() { Destroy(); }

   bool                 Create()
   {
      const string bgName = m_panelPrefix + "_bg";
      ObjectCreate(0, bgName, OBJ_RECTANGLE_LABEL, 0, 0, 0);
      ObjectSetInteger(0, bgName, OBJPROP_CORNER, CORNER_LEFT_UPPER);
      ObjectSetInteger(0, bgName, OBJPROP_XDISTANCE, CDpiScaler::Scale(m_xOffset));
      ObjectSetInteger(0, bgName, OBJPROP_YDISTANCE, CDpiScaler::Scale(m_yOffset));
      ObjectSetInteger(0, bgName, OBJPROP_XSIZE, CDpiScaler::Scale(m_width));
      ObjectSetInteger(0, bgName, OBJPROP_YSIZE, CDpiScaler::Scale(m_height));
      ObjectSetInteger(0, bgName, OBJPROP_BGCOLOR, C'24,28,36');
      ObjectSetInteger(0, bgName, OBJPROP_BORDER_COLOR, clrDodgerBlue);
      ObjectSetInteger(0, bgName, OBJPROP_BORDER_TYPE, BORDER_FLAT);
      ObjectSetInteger(0, bgName, OBJPROP_BACK, false);
      ObjectSetInteger(0, bgName, OBJPROP_SELECTABLE, false);

      CreateButton("btn_action", 10, 10, 120, 30, "Execute Action");
      return true;
   }

   bool                 CreateButton(const string suffix, const int relX, const int relY, const int relW, const int relH, const string text)
   {
      const string btnName = m_panelPrefix + "_" + suffix;
      ObjectCreate(0, btnName, OBJ_BUTTON, 0, 0, 0);
      ObjectSetInteger(0, btnName, OBJPROP_CORNER, CORNER_LEFT_UPPER);
      ObjectSetInteger(0, btnName, OBJPROP_XDISTANCE, CDpiScaler::Scale(m_xOffset + relX));
      ObjectSetInteger(0, btnName, OBJPROP_YDISTANCE, CDpiScaler::Scale(m_yOffset + relY));
      ObjectSetInteger(0, btnName, OBJPROP_XSIZE, CDpiScaler::Scale(relW));
      ObjectSetInteger(0, btnName, OBJPROP_YSIZE, CDpiScaler::Scale(relH));
      ObjectSetInteger(0, btnName, OBJPROP_COLOR, clrWhite);
      ObjectSetInteger(0, btnName, OBJPROP_BGCOLOR, clrSteelBlue);
      ObjectSetString(0, btnName, OBJPROP_TEXT, text);
      ObjectSetString(0, btnName, OBJPROP_FONT, "Segoe UI");
      ObjectSetInteger(0, btnName, OBJPROP_FONTSIZE, CDpiScaler::Scale(9));
      ObjectSetInteger(0, btnName, OBJPROP_SELECTABLE, false);
      return true;
   }

   void                 Destroy()
   {
      ObjectsDeleteAll(0, m_panelPrefix);
      ChartRedraw(0);
   }
};
```

---

## Chart Event Routing and Dispatch

Chart interactions generate asynchronous events consumed via `OnChartEvent()`. Button clicks must reset their state (`OBJPROP_STATE = false`) to acknowledge input.

```mql4
#property strict

void HandleChartEvent(const int id, const long &lparam, const double &dparam, const string &sparam)
{
   if(id == CHARTEVENT_OBJECT_CLICK)
   {
      if(sparam == "Panel_btn_action")
      {
         // Reset button press state to acknowledge click
         ObjectSetInteger(0, sparam, OBJPROP_STATE, false);
         ChartRedraw(0);

         // Execute trade action safely using type-safe symbol info
         const double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
         PrintFormat("Action triggered at current Ask: %.5f", ask);
      }
   }
}
```

---

## Deterministic UI Teardown and Cleanup

Failing to clean up graphical objects in `OnDeinit()` leaves orphaned shapes on the user's chart. Use prefix-bounded deletion to avoid deleting external objects.

```mql4
#property strict

void OnDeinit(const int reason)
{
   // Remove only objects belonging to this module prefix
   ObjectsDeleteAll(0, "Panel_");
   ChartRedraw(0);
}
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
  - [MQL4 Core Language Reference](mql4-core.md)
  - [Trading Operations & Position Management](trading-operations.md)
  - [External Communication & REST APIs](external-communication.md)
  - [Strategy Tester, Simulation & Optimization](backtesting-simulation.md)
