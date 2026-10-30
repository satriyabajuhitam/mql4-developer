#property strict

#include "CMql4Trade.mqh"

//+------------------------------------------------------------------+
//| Module: CChartDashboard.mqh                                      |
//| Purpose: High-DPI Responsive Native MQL4 Chart Dashboard         |
//+------------------------------------------------------------------+

typedef void (*DashboardActionCallback)(void);
typedef void (*DashboardButtonCallback)(const string buttonName);
typedef void (*DashboardEditCallback)(const string fieldName, const double value);

enum ENUM_DASHBOARD_TRADE_ACTION
{
    DASHBOARD_ACTION_NONE = 0,
    DASHBOARD_ACTION_CLOSE_ALL,
    DASHBOARD_ACTION_EMERGENCY_CLOSE,
    DASHBOARD_ACTION_PAUSE_TRADING
};

struct DashboardButtonBinding
{
    string                       buttonName;
    DashboardActionCallback      actionCallback;
    DashboardButtonCallback      buttonCallback;
    ENUM_DASHBOARD_TRADE_ACTION  tradeAction;
};

struct DashboardEditField
{
    string                name;
    string                lastValidText;
    double                currentValue;
    double                minValue;
    double                maxValue;
    int                   digits;
    bool                  isNumeric;
    bool                  hasBounds;
    DashboardEditCallback editCallback;
};

struct DashboardConfigEntry
{
    string key;
    string stringVal;
    double doubleVal;
};

class CChartDashboard
{
protected:
    long     m_chartId;
    int      m_subwindow;
    string   m_prefix;
    string   m_basePrefix;
    double   m_dpiScale;
    bool     m_fixedDpi;
    bool     m_fixedBounds;
    int      m_chartWidth;
    int      m_chartHeight;

    int      m_x;
    int      m_y;
    int      m_width;
    int      m_height;

    color    m_bgColor;
    color    m_borderColor;
    color    m_textColor;
    string   m_font;
    int      m_fontSize;

    CMql4Trade* m_trade;
    bool        m_tradingPaused;

    DashboardButtonBinding m_buttonBindings[];
    DashboardEditField     m_editFields[];
    DashboardConfigEntry   m_configs[];

    string StripPrefix(const string name) const
    {
        if(StringLen(m_prefix) > 0 && StringFind(name, m_prefix) == 0)
            return StringSubstr(name, StringLen(m_prefix));
        if(StringLen(m_basePrefix) > 0 && StringFind(name, m_basePrefix) == 0)
            return StringSubstr(name, StringLen(m_basePrefix));
        return name;
    }

    string MakeName(const string suffix) const
    {
        if(StringLen(m_prefix) > 0 && StringFind(suffix, m_prefix) == 0)
            return suffix;
        return (m_prefix + suffix);
    }

    int FindButtonBinding(const string name) const
    {
        const string stripped = StripPrefix(name);
        const int size = ArraySize(m_buttonBindings);
        for(int i = 0; i < size; i++)
        {
            if(m_buttonBindings[i].buttonName == stripped || m_buttonBindings[i].buttonName == name)
                return i;
        }
        return -1;
    }

    int FindEditField(const string name) const
    {
        const string stripped = StripPrefix(name);
        const int size = ArraySize(m_editFields);
        for(int i = 0; i < size; i++)
        {
            if(m_editFields[i].name == stripped || m_editFields[i].name == name)
                return i;
        }
        return -1;
    }

    int FindConfig(const string key) const
    {
        const string stripped = StripPrefix(key);
        const int size = ArraySize(m_configs);
        for(int i = 0; i < size; i++)
        {
            if(m_configs[i].key == stripped || m_configs[i].key == key)
                return i;
        }
        return -1;
    }

    bool IsValidNumericString(const string str, double &outVal) const
    {
        string trimmed = str;
        StringTrimLeft(trimmed);
        StringTrimRight(trimmed);
        const int len = StringLen(trimmed);
        if(len == 0)
            return false;

        int dotCount = 0;
        int digitCount = 0;
        int startIndex = 0;

        const ushort firstChar = StringGetCharacter(trimmed, 0);
        if(firstChar == '+' || firstChar == '-')
        {
            startIndex = 1;
            if(len == 1)
                return false;
        }

        for(int i = startIndex; i < len; i++)
        {
            const ushort ch = StringGetCharacter(trimmed, i);
            if(ch >= '0' && ch <= '9')
            {
                digitCount++;
            }
            else if(ch == '.' || ch == ',')
            {
                dotCount++;
                if(dotCount > 1)
                    return false;
            }
            else
            {
                return false;
            }
        }

        if(digitCount == 0)
            return false;

        string normalized = trimmed;
        StringReplace(normalized, ",", ".");
        outVal = StringToDouble(normalized);
        return true;
    }

    virtual void DispatchButtonClick(const string elementName)
    {
        const string stripped = StripPrefix(elementName);
        const int idx = FindButtonBinding(stripped);
        if(idx >= 0)
        {
            if(m_buttonBindings[idx].actionCallback != NULL)
                m_buttonBindings[idx].actionCallback();

            if(m_buttonBindings[idx].buttonCallback != NULL)
                m_buttonBindings[idx].buttonCallback(stripped);

            ExecuteTradeAction(m_buttonBindings[idx].tradeAction);
            return;
        }

        if(stripped == "btn_close_all" || stripped == "btn_close")
            ExecuteTradeAction(DASHBOARD_ACTION_CLOSE_ALL);
        else if(stripped == "btn_emergency" || stripped == "btn_emergency_close")
            ExecuteTradeAction(DASHBOARD_ACTION_EMERGENCY_CLOSE);
        else if(stripped == "btn_pause" || stripped == "btn_trade_pause")
            ExecuteTradeAction(DASHBOARD_ACTION_PAUSE_TRADING);
    }

    virtual void ExecuteTradeAction(const ENUM_DASHBOARD_TRADE_ACTION action)
    {
        const bool hasTrade = (CheckPointer(m_trade) != POINTER_INVALID && m_trade != NULL);
        switch(action)
        {
            case DASHBOARD_ACTION_CLOSE_ALL:
                if(hasTrade)
                {
                    m_trade.CloseAll();
                }
                else
                {
                    Alert("[DASHBOARD ERROR] Close all failed: Trade manager not attached.");
                }
                break;

            case DASHBOARD_ACTION_EMERGENCY_CLOSE:
                if(hasTrade)
                {
                    m_trade.CloseAll();
                    Alert("[DASHBOARD ALERT] Emergency trade close dispatched.");
                }
                else
                {
                    Alert("[DASHBOARD ERROR] Emergency close failed: Trade manager not attached.");
                }
                break;

            case DASHBOARD_ACTION_PAUSE_TRADING:
                m_tradingPaused = !m_tradingPaused;
                Alert(StringFormat("[DASHBOARD ALERT] Algorithmic trading execution %s.",
                                   (m_tradingPaused ? "PAUSED" : "ACTIVE")));
                break;

            default:
                break;
        }
    }

    virtual void HandleEditCommit(const string elementName, const string objName)
    {
        const int idx = FindEditField(elementName);
        if(idx < 0)
            return;

        const string shortName = m_editFields[idx].name;
        string currentText = ObjectGetString(m_chartId, objName, OBJPROP_TEXT);

        if(!m_editFields[idx].isNumeric)
        {
            m_editFields[idx].lastValidText = currentText;
            SetConfigString(shortName, currentText);
            if(m_editFields[idx].editCallback != NULL)
                m_editFields[idx].editCallback(shortName, 0.0);
            return;
        }

        string sanitized = currentText;
        StringTrimLeft(sanitized);
        StringTrimRight(sanitized);
        StringReplace(sanitized, ",", ".");

        double val = 0.0;
        bool valid = IsValidNumericString(sanitized, val);

        if(valid)
        {
            if(m_editFields[idx].hasBounds)
            {
                if(val < (m_editFields[idx].minValue - 1e-7) || val > (m_editFields[idx].maxValue + 1e-7))
                    valid = false;
            }
            else if(val < 0.0)
            {
                valid = false;
            }
        }

        if(!valid)
        {
            const string rollbackVal = m_editFields[idx].lastValidText;
            ObjectSetString(m_chartId, objName, OBJPROP_TEXT, rollbackVal);
            Redraw();
            Alert(StringFormat("[DASHBOARD ALERT] Invalid input '%s' for field '%s'. Reverted to last valid value '%s'.",
                               currentText, shortName, rollbackVal));
            return;
        }

        const int digits = (m_editFields[idx].digits >= 0) ? m_editFields[idx].digits : 2;
        val = NormalizeDouble(val, digits);
        const string formatted = DoubleToString(val, digits);
        ObjectSetString(m_chartId, objName, OBJPROP_TEXT, formatted);
        Redraw();

        m_editFields[idx].lastValidText = formatted;
        m_editFields[idx].currentValue = val;
        if(m_editFields[idx].editCallback != NULL)
            m_editFields[idx].editCallback(shortName, val);

        SetConfigValue(shortName, val);
        SetConfigString(shortName, formatted);
    }

public:
    CChartDashboard(void)
        : m_chartId(0),
          m_subwindow(0),
          m_prefix(""),
          m_basePrefix("MqlDash_"),
          m_dpiScale(1.0),
          m_fixedDpi(false),
          m_fixedBounds(false),
          m_chartWidth(0),
          m_chartHeight(0),
          m_x(10),
          m_y(20),
          m_width(240),
          m_height(180),
          m_bgColor(C'24,28,36'),
          m_borderColor(clrDodgerBlue),
          m_textColor(clrWhite),
          m_font("Segoe UI"),
          m_fontSize(9),
          m_trade(NULL),
          m_tradingPaused(false)
    {
        ArrayResize(m_buttonBindings, 0);
        ArrayResize(m_editFields, 0);
        ArrayResize(m_configs, 0);
        Init(0, 0, "MqlDash_");
    }

    virtual ~CChartDashboard(void)
    {
        Deinit();
    }

    virtual bool Init(const long chartId = 0, const int subwindow = 0, const string prefix = "MqlDash_")
    {
        m_chartId = chartId;
        m_subwindow = subwindow;
        m_basePrefix = (StringLen(prefix) > 0) ? prefix : "MqlDash_";
        const long effectiveChartId = (m_chartId != 0) ? m_chartId : ChartID();
        m_prefix = m_basePrefix + IntegerToString(effectiveChartId) + "_" + IntegerToString(m_subwindow) + "_";
        Scale();
        return true;
    }

    virtual void Deinit(void)
    {
        if(StringLen(m_prefix) == 0)
            return;

        ObjectsDeleteAll(m_chartId, m_prefix);
        ChartRedraw(m_chartId);

        ArrayFree(m_buttonBindings);
        ArrayFree(m_editFields);
        ArrayFree(m_configs);
    }

    virtual void SetTradeManager(CMql4Trade *trade)
    {
        m_trade = trade;
    }

    virtual CMql4Trade* GetTradeManager(void) const
    {
        return m_trade;
    }

    virtual bool IsTradingPaused(void) const
    {
        return m_tradingPaused;
    }

    virtual void SetTradingPaused(const bool paused)
    {
        m_tradingPaused = paused;
    }

    virtual void SetDpi(const int dpi)
    {
        if(dpi > 0)
        {
            m_dpiScale = (double)dpi / 96.0;
            m_fixedDpi = true;
        }
    }

    virtual void SetChartBounds(const int width, const int height)
    {
        m_chartWidth = (width > 0) ? width : 0;
        m_chartHeight = (height > 0) ? height : 0;
        m_fixedBounds = (width > 0 || height > 0);
    }

    virtual int GetChartWidth(void) const
    {
        if(m_fixedBounds && m_chartWidth > 0)
            return m_chartWidth;
        const long w = ChartGetInteger(m_chartId, CHART_WIDTH_IN_PIXELS, 0);
        return (w > 0) ? (int)w : m_chartWidth;
    }

    virtual int GetChartHeight(void) const
    {
        if(m_fixedBounds && m_chartHeight > 0)
            return m_chartHeight;
        const long h = ChartGetInteger(m_chartId, CHART_HEIGHT_IN_PIXELS, m_subwindow);
        return (h > 0) ? (int)h : m_chartHeight;
    }

    virtual int ClampX(const int x) const
    {
        int scaled = Scale(x);
        if(scaled < 0)
            scaled = 0;

        const int chartW = GetChartWidth();
        if(chartW > 0 && scaled >= chartW)
            scaled = (chartW > 1) ? (chartW - 1) : 0;

        return scaled;
    }

    virtual int ClampY(const int y) const
    {
        int scaled = Scale(y);
        if(scaled < 0)
            scaled = 0;

        const int chartH = GetChartHeight();
        if(chartH > 0 && scaled >= chartH)
            scaled = (chartH > 1) ? (chartH - 1) : 0;

        return scaled;
    }

    virtual int ClampWidth(const int x, const int width) const
    {
        const int clampedX = ClampX(x);
        int scaledW = Scale(width);
        if(scaledW < 1)
            scaledW = 1;

        const int chartW = GetChartWidth();
        if(chartW > 0 && (clampedX + scaledW) > chartW)
        {
            scaledW = chartW - clampedX;
            if(scaledW < 1)
                scaledW = 1;
        }
        return scaledW;
    }

    virtual int ClampHeight(const int y, const int height) const
    {
        const int clampedY = ClampY(y);
        int scaledH = Scale(height);
        if(scaledH < 1)
            scaledH = 1;

        const int chartH = GetChartHeight();
        if(chartH > 0 && (clampedY + scaledH) > chartH)
        {
            scaledH = chartH - clampedY;
            if(scaledH < 1)
                scaledH = 1;
        }
        return scaledH;
    }

    virtual int Scale(const int baseValue) const
    {
        if(baseValue == 0)
            return 0;

        const double scaleFactor = (m_fixedDpi) ? m_dpiScale : (m_dpiScale > 0.0 ? m_dpiScale : 1.0);
        int scaled = (int)MathRound(baseValue * scaleFactor);
        if(baseValue > 0 && scaled < 1)
            scaled = 1;
        else if(baseValue < 0 && scaled > -1)
            scaled = -1;
        return scaled;
    }

    virtual int Scale(const int baseValue, const int maxBound) const
    {
        int scaled = Scale(baseValue);
        if(scaled < 0)
            scaled = 0;
        if(maxBound > 0 && scaled > maxBound)
            scaled = maxBound;
        return scaled;
    }

    virtual void Scale(void)
    {
        if(!m_fixedDpi)
        {
            const long dpi = TerminalInfoInteger(TERMINAL_SCREEN_DPI);
            m_dpiScale = (dpi <= 0) ? 1.0 : ((double)dpi / 96.0);
        }

        if(!m_fixedBounds)
        {
            const long cw = ChartGetInteger(m_chartId, CHART_WIDTH_IN_PIXELS, 0);
            const long ch = ChartGetInteger(m_chartId, CHART_HEIGHT_IN_PIXELS, m_subwindow);
            m_chartWidth = (cw > 0) ? (int)cw : 0;
            m_chartHeight = (ch > 0) ? (int)ch : 0;
        }
    }

    virtual double GetDpiScale(void) const
    {
        return m_dpiScale;
    }

    virtual string GetPrefix(void) const
    {
        return m_prefix;
    }

    virtual long GetChartId(void) const
    {
        return m_chartId;
    }

    virtual int GetSubwindow(void) const
    {
        return m_subwindow;
    }

    virtual bool Create(const int x = 10, const int y = 20, const int width = 240, const int height = 180, const string title = "Dashboard Panel")
    {
        if(width <= 0 || height <= 0)
            return false;

        m_x = x;
        m_y = y;
        m_width = width;
        m_height = height;

        if(!CreateCard("panel_bg", m_x, m_y, m_width, m_height, m_bgColor, m_borderColor))
            return false;

        if(StringLen(title) > 0)
        {
            if(!CreateLabel("panel_title", m_x + 10, m_y + 10, title, m_textColor, 10, m_font))
                return false;
        }

        Redraw();
        return true;
    }

    virtual bool CreateCard(const string name, const int x, const int y, const int w, const int h, const color bgColor, const color borderColor = clrNONE)
    {
        if(StringLen(name) == 0 || w <= 0 || h <= 0)
            return false;

        const string objName = MakeName(name);
        ObjectDelete(m_chartId, objName);

        if(!ObjectCreate(m_chartId, objName, OBJ_RECTANGLE_LABEL, m_subwindow, 0, 0))
            return false;

        const int clampedX = ClampX(x);
        const int clampedY = ClampY(y);
        const int clampedW = ClampWidth(x, w);
        const int clampedH = ClampHeight(y, h);

        ObjectSetInteger(m_chartId, objName, OBJPROP_CORNER, CORNER_LEFT_UPPER);
        ObjectSetInteger(m_chartId, objName, OBJPROP_XDISTANCE, clampedX);
        ObjectSetInteger(m_chartId, objName, OBJPROP_YDISTANCE, clampedY);
        ObjectSetInteger(m_chartId, objName, OBJPROP_XSIZE, clampedW);
        ObjectSetInteger(m_chartId, objName, OBJPROP_YSIZE, clampedH);
        ObjectSetInteger(m_chartId, objName, OBJPROP_BGCOLOR, bgColor);
        ObjectSetInteger(m_chartId, objName, OBJPROP_BORDER_COLOR, borderColor);
        ObjectSetInteger(m_chartId, objName, OBJPROP_BORDER_TYPE, BORDER_FLAT);
        ObjectSetInteger(m_chartId, objName, OBJPROP_BACK, false);
        ObjectSetInteger(m_chartId, objName, OBJPROP_SELECTABLE, false);
        ObjectSetInteger(m_chartId, objName, OBJPROP_SELECTED, false);
        ObjectSetInteger(m_chartId, objName, OBJPROP_HIDDEN, true);
        return true;
    }

    virtual bool CreateLabel(const string name, const int x, const int y, const string text, const color clr, const int fontSize = 9, const string font = "Segoe UI")
    {
        if(StringLen(name) == 0)
            return false;

        const int effectiveFontSize = (fontSize > 0) ? fontSize : m_fontSize;
        const string objName = MakeName(name);
        ObjectDelete(m_chartId, objName);

        if(!ObjectCreate(m_chartId, objName, OBJ_LABEL, m_subwindow, 0, 0))
            return false;

        const int clampedX = ClampX(x);
        const int clampedY = ClampY(y);

        ObjectSetInteger(m_chartId, objName, OBJPROP_CORNER, CORNER_LEFT_UPPER);
        ObjectSetInteger(m_chartId, objName, OBJPROP_XDISTANCE, clampedX);
        ObjectSetInteger(m_chartId, objName, OBJPROP_YDISTANCE, clampedY);
        ObjectSetString(m_chartId, objName, OBJPROP_TEXT, text);
        ObjectSetInteger(m_chartId, objName, OBJPROP_COLOR, clr);
        ObjectSetString(m_chartId, objName, OBJPROP_FONT, font);
        ObjectSetInteger(m_chartId, objName, OBJPROP_FONTSIZE, Scale(effectiveFontSize));
        ObjectSetInteger(m_chartId, objName, OBJPROP_BACK, false);
        ObjectSetInteger(m_chartId, objName, OBJPROP_SELECTABLE, false);
        ObjectSetInteger(m_chartId, objName, OBJPROP_SELECTED, false);
        ObjectSetInteger(m_chartId, objName, OBJPROP_HIDDEN, true);
        return true;
    }

    virtual bool CreateButton(const string name, const int x, const int y, const int w, const int h, const string text, const color bgColor, const color textColor = clrWhite, const int fontSize = 9, const string font = "Segoe UI")
    {
        if(StringLen(name) == 0 || w <= 0 || h <= 0)
            return false;

        const int effectiveFontSize = (fontSize > 0) ? fontSize : m_fontSize;
        const string objName = MakeName(name);
        ObjectDelete(m_chartId, objName);

        if(!ObjectCreate(m_chartId, objName, OBJ_BUTTON, m_subwindow, 0, 0))
            return false;

        const int clampedX = ClampX(x);
        const int clampedY = ClampY(y);
        const int clampedW = ClampWidth(x, w);
        const int clampedH = ClampHeight(y, h);

        ObjectSetInteger(m_chartId, objName, OBJPROP_CORNER, CORNER_LEFT_UPPER);
        ObjectSetInteger(m_chartId, objName, OBJPROP_XDISTANCE, clampedX);
        ObjectSetInteger(m_chartId, objName, OBJPROP_YDISTANCE, clampedY);
        ObjectSetInteger(m_chartId, objName, OBJPROP_XSIZE, clampedW);
        ObjectSetInteger(m_chartId, objName, OBJPROP_YSIZE, clampedH);
        ObjectSetString(m_chartId, objName, OBJPROP_TEXT, text);
        ObjectSetInteger(m_chartId, objName, OBJPROP_BGCOLOR, bgColor);
        ObjectSetInteger(m_chartId, objName, OBJPROP_COLOR, textColor);
        ObjectSetString(m_chartId, objName, OBJPROP_FONT, font);
        ObjectSetInteger(m_chartId, objName, OBJPROP_FONTSIZE, Scale(effectiveFontSize));
        ObjectSetInteger(m_chartId, objName, OBJPROP_SELECTABLE, false);
        ObjectSetInteger(m_chartId, objName, OBJPROP_SELECTED, false);
        ObjectSetInteger(m_chartId, objName, OBJPROP_HIDDEN, true);

        const string shortName = StripPrefix(name);
        const int btnIdx = FindButtonBinding(shortName);
        if(btnIdx < 0)
        {
            const int btnSize = ArraySize(m_buttonBindings);
            ArrayResize(m_buttonBindings, btnSize + 1);
            m_buttonBindings[btnSize].buttonName = shortName;
            m_buttonBindings[btnSize].actionCallback = NULL;
            m_buttonBindings[btnSize].buttonCallback = NULL;
            m_buttonBindings[btnSize].tradeAction = DASHBOARD_ACTION_NONE;
        }

        return true;
    }

    virtual bool CreateEdit(const string name, const int x, const int y, const int w, const int h, const string text, const color bgColor, const color textColor = clrWhite, const int fontSize = 9, const string font = "Segoe UI", const bool readOnly = false)
    {
        if(StringLen(name) == 0 || w <= 0 || h <= 0)
            return false;

        const int effectiveFontSize = (fontSize > 0) ? fontSize : m_fontSize;
        const string objName = MakeName(name);
        ObjectDelete(m_chartId, objName);

        if(!ObjectCreate(m_chartId, objName, OBJ_EDIT, m_subwindow, 0, 0))
            return false;

        const int clampedX = ClampX(x);
        const int clampedY = ClampY(y);
        const int clampedW = ClampWidth(x, w);
        const int clampedH = ClampHeight(y, h);

        ObjectSetInteger(m_chartId, objName, OBJPROP_CORNER, CORNER_LEFT_UPPER);
        ObjectSetInteger(m_chartId, objName, OBJPROP_XDISTANCE, clampedX);
        ObjectSetInteger(m_chartId, objName, OBJPROP_YDISTANCE, clampedY);
        ObjectSetInteger(m_chartId, objName, OBJPROP_XSIZE, clampedW);
        ObjectSetInteger(m_chartId, objName, OBJPROP_YSIZE, clampedH);
        ObjectSetString(m_chartId, objName, OBJPROP_TEXT, text);
        ObjectSetInteger(m_chartId, objName, OBJPROP_BGCOLOR, bgColor);
        ObjectSetInteger(m_chartId, objName, OBJPROP_COLOR, textColor);
        ObjectSetString(m_chartId, objName, OBJPROP_FONT, font);
        ObjectSetInteger(m_chartId, objName, OBJPROP_FONTSIZE, Scale(effectiveFontSize));
        ObjectSetInteger(m_chartId, objName, OBJPROP_READONLY, readOnly);
        ObjectSetInteger(m_chartId, objName, OBJPROP_SELECTABLE, false);
        ObjectSetInteger(m_chartId, objName, OBJPROP_SELECTED, false);
        ObjectSetInteger(m_chartId, objName, OBJPROP_HIDDEN, true);

        const int idx = FindEditField(name);
        if(idx < 0)
        {
            const int size = ArraySize(m_editFields);
            ArrayResize(m_editFields, size + 1);
            m_editFields[size].name = name;
            m_editFields[size].lastValidText = text;
            double numVal = 0.0;
            m_editFields[size].isNumeric = IsValidNumericString(text, numVal);
            m_editFields[size].currentValue = numVal;
            m_editFields[size].minValue = 0.0;
            m_editFields[size].maxValue = 1000000.0;
            m_editFields[size].digits = 2;
            m_editFields[size].hasBounds = false;
            m_editFields[size].editCallback = NULL;

            if(m_editFields[size].isNumeric)
                SetConfigValue(name, numVal);
            SetConfigString(name, text);
        }

        return true;
    }

    virtual bool SetText(const string name, const string text)
    {
        const string objName = MakeName(name);
        if(!ObjectSetString(m_chartId, objName, OBJPROP_TEXT, text))
            return false;
        Redraw();
        return true;
    }

    virtual bool SetLabelText(const string name, const string text)
    {
        return SetText(name, text);
    }

    virtual bool IsDashboardButton(const string elementName) const
    {
        if(StringLen(elementName) == 0)
            return false;

        const string stripped = StripPrefix(elementName);
        if(FindButtonBinding(stripped) >= 0)
            return true;

        if(stripped == "btn_close_all" || stripped == "btn_close" ||
           stripped == "btn_emergency" || stripped == "btn_emergency_close" ||
           stripped == "btn_pause" || stripped == "btn_trade_pause")
            return true;

        return false;
    }

    virtual bool ResetButton(const string name)
    {
        const string objName = MakeName(name);
        if(!ObjectSetInteger(m_chartId, objName, OBJPROP_STATE, false))
            return false;
        Redraw();
        return true;
    }

    virtual bool RegisterAction(const string buttonName, DashboardActionCallback callback)
    {
        if(StringLen(buttonName) == 0 || callback == NULL)
            return false;

        const string shortName = StripPrefix(buttonName);
        const int idx = FindButtonBinding(shortName);
        if(idx >= 0)
        {
            m_buttonBindings[idx].actionCallback = callback;
            return true;
        }

        const int size = ArraySize(m_buttonBindings);
        ArrayResize(m_buttonBindings, size + 1);
        m_buttonBindings[size].buttonName = shortName;
        m_buttonBindings[size].actionCallback = callback;
        m_buttonBindings[size].buttonCallback = NULL;
        m_buttonBindings[size].tradeAction = DASHBOARD_ACTION_NONE;
        return true;
    }

    virtual bool RegisterAction(const string buttonName, DashboardButtonCallback callback)
    {
        if(StringLen(buttonName) == 0 || callback == NULL)
            return false;

        const string shortName = StripPrefix(buttonName);
        const int idx = FindButtonBinding(shortName);
        if(idx >= 0)
        {
            m_buttonBindings[idx].buttonCallback = callback;
            return true;
        }

        const int size = ArraySize(m_buttonBindings);
        ArrayResize(m_buttonBindings, size + 1);
        m_buttonBindings[size].buttonName = shortName;
        m_buttonBindings[size].actionCallback = NULL;
        m_buttonBindings[size].buttonCallback = callback;
        m_buttonBindings[size].tradeAction = DASHBOARD_ACTION_NONE;
        return true;
    }

    virtual bool RegisterCallback(const string buttonName, DashboardActionCallback callback)
    {
        return RegisterAction(buttonName, callback);
    }

    virtual bool RegisterCallback(const string buttonName, DashboardButtonCallback callback)
    {
        return RegisterAction(buttonName, callback);
    }

    virtual bool RegisterTradeAction(const string buttonName, const ENUM_DASHBOARD_TRADE_ACTION action)
    {
        if(StringLen(buttonName) == 0)
            return false;

        const string shortName = StripPrefix(buttonName);
        const int idx = FindButtonBinding(shortName);
        if(idx >= 0)
        {
            m_buttonBindings[idx].tradeAction = action;
            return true;
        }

        const int size = ArraySize(m_buttonBindings);
        ArrayResize(m_buttonBindings, size + 1);
        m_buttonBindings[size].buttonName = shortName;
        m_buttonBindings[size].actionCallback = NULL;
        m_buttonBindings[size].buttonCallback = NULL;
        m_buttonBindings[size].tradeAction = action;
        return true;
    }

    virtual bool RegisterEditField(const string name, const double defaultValue, const double minValue, const double maxValue, const int digits = 2)
    {
        if(StringLen(name) == 0 || minValue > maxValue)
            return false;

        const string shortName = StripPrefix(name);
        const double normalized = NormalizeDouble(defaultValue, digits);
        const string formatted = DoubleToString(normalized, digits);
        const int idx = FindEditField(shortName);
        if(idx >= 0)
        {
            m_editFields[idx].name = shortName;
            m_editFields[idx].lastValidText = formatted;
            m_editFields[idx].currentValue = normalized;
            m_editFields[idx].minValue = minValue;
            m_editFields[idx].maxValue = maxValue;
            m_editFields[idx].digits = digits;
            m_editFields[idx].isNumeric = true;
            m_editFields[idx].hasBounds = true;
        }
        else
        {
            const int size = ArraySize(m_editFields);
            ArrayResize(m_editFields, size + 1);
            m_editFields[size].name = shortName;
            m_editFields[size].lastValidText = formatted;
            m_editFields[size].currentValue = normalized;
            m_editFields[size].minValue = minValue;
            m_editFields[size].maxValue = maxValue;
            m_editFields[size].digits = digits;
            m_editFields[size].isNumeric = true;
            m_editFields[size].hasBounds = true;
            m_editFields[size].editCallback = NULL;
        }

        SetConfigValue(shortName, normalized);
        SetConfigString(shortName, formatted);
        return true;
    }

    virtual bool RegisterEditCallback(const string fieldName, DashboardEditCallback callback)
    {
        const int idx = FindEditField(fieldName);
        if(idx >= 0)
        {
            m_editFields[idx].editCallback = callback;
            return true;
        }
        return false;
    }

    virtual bool ValidateInput(const string name, const string inputText)
    {
        const int idx = FindEditField(name);
        if(idx >= 0 && !m_editFields[idx].isNumeric)
            return (StringLen(inputText) > 0);

        string sanitized = inputText;
        StringTrimLeft(sanitized);
        StringTrimRight(sanitized);
        StringReplace(sanitized, ",", ".");

        double val = 0.0;
        if(!IsValidNumericString(sanitized, val))
            return false;

        if(idx >= 0)
        {
            if(m_editFields[idx].hasBounds)
            {
                if(val < (m_editFields[idx].minValue - 1e-7) || val > (m_editFields[idx].maxValue + 1e-7))
                    return false;
            }
            else if(val < 0.0)
            {
                return false;
            }
        }
        else if(val < 0.0)
        {
            return false;
        }

        return true;
    }

    virtual double GetEditValue(const string name) const
    {
        const int idx = FindEditField(name);
        if(idx >= 0)
            return m_editFields[idx].currentValue;
        return 0.0;
    }

    virtual string GetEditText(const string name) const
    {
        const int idx = FindEditField(name);
        if(idx >= 0)
            return m_editFields[idx].lastValidText;
        return "";
    }

    virtual bool SetEditValue(const string name, const double value, const int digits = -1)
    {
        const int idx = FindEditField(name);
        if(idx < 0)
            return false;

        const int precision = (digits >= 0) ? digits : m_editFields[idx].digits;
        const double normalized = NormalizeDouble(value, precision);
        const string formatted = DoubleToString(normalized, precision);
        m_editFields[idx].lastValidText = formatted;
        m_editFields[idx].currentValue = normalized;

        const string shortName = StripPrefix(name);
        SetText(shortName, formatted);
        SetConfigValue(shortName, normalized);
        SetConfigString(shortName, formatted);
        return true;
    }

    virtual bool SetEditText(const string name, const string text)
    {
        const int idx = FindEditField(name);
        const string shortName = StripPrefix(name);
        if(idx >= 0)
        {
            m_editFields[idx].lastValidText = text;
            double numVal = 0.0;
            if(IsValidNumericString(text, numVal))
            {
                const int precision = (m_editFields[idx].digits >= 0) ? m_editFields[idx].digits : 2;
                numVal = NormalizeDouble(numVal, precision);
                m_editFields[idx].currentValue = numVal;
                SetConfigValue(shortName, numVal);
            }
            SetConfigString(shortName, text);
        }
        return SetText(shortName, text);
    }

    virtual double GetConfigValue(const string name, const double defaultValue = 0.0) const
    {
        const int idx = FindConfig(name);
        if(idx >= 0)
            return m_configs[idx].doubleVal;
        return defaultValue;
    }

    virtual string GetConfigString(const string name, const string defaultValue = "") const
    {
        const int idx = FindConfig(name);
        if(idx >= 0)
            return m_configs[idx].stringVal;
        return defaultValue;
    }

    virtual bool SetConfigValue(const string name, const double value)
    {
        const string shortName = StripPrefix(name);
        const int idx = FindConfig(shortName);
        if(idx >= 0)
        {
            m_configs[idx].doubleVal = value;
            m_configs[idx].stringVal = DoubleToString(value, 4);
            return true;
        }

        const int size = ArraySize(m_configs);
        ArrayResize(m_configs, size + 1);
        m_configs[size].key = shortName;
        m_configs[size].doubleVal = value;
        m_configs[size].stringVal = DoubleToString(value, 4);
        return true;
    }

    virtual bool SetConfigString(const string name, const string value)
    {
        const string shortName = StripPrefix(name);
        const int idx = FindConfig(shortName);
        if(idx >= 0)
        {
            m_configs[idx].stringVal = value;
            m_configs[idx].doubleVal = StringToDouble(value);
            return true;
        }

        const int size = ArraySize(m_configs);
        ArrayResize(m_configs, size + 1);
        m_configs[size].key = shortName;
        m_configs[size].stringVal = value;
        m_configs[size].doubleVal = StringToDouble(value);
        return true;
    }

    virtual void OnEvent(const int id, const long &lparam, const double &dparam, const string &sparam)
    {
        if(id == CHARTEVENT_CHART_CHANGE)
        {
            Scale();
            return;
        }

        string matchedPrefix = "";
        if(StringLen(m_prefix) > 0 && StringFind(sparam, m_prefix) == 0)
            matchedPrefix = m_prefix;
        else if(StringLen(m_basePrefix) > 0 && StringFind(sparam, m_basePrefix) == 0)
            matchedPrefix = m_basePrefix;
        else
            return;

        const int prefixLen = StringLen(matchedPrefix);
        const string elementName = StringSubstr(sparam, prefixLen);
        if(StringLen(elementName) == 0)
            return;

        if(id == CHARTEVENT_OBJECT_CLICK)
        {
            if(!IsDashboardButton(elementName))
                return;

            ResetButton(elementName);
            DispatchButtonClick(elementName);
            ResetButton(elementName);
        }
        else if(id == CHARTEVENT_OBJECT_ENDEDIT)
        {
            if(FindEditField(elementName) < 0)
                return;

            HandleEditCommit(elementName, sparam);
        }
    }

    virtual void OnEvent(const int id, const string sparam)
    {
        long lp = 0;
        double dp = 0.0;
        string sp = sparam;
        OnEvent(id, lp, dp, sp);
    }

    virtual void Redraw(void)
    {
        ChartRedraw(m_chartId);
    }
};
