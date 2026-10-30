#property strict

//+------------------------------------------------------------------+
//| Module: CChartDashboard.mqh                                      |
//| Purpose: High-DPI Responsive Native MQL4 Chart Dashboard         |
//+------------------------------------------------------------------+

class CChartDashboard
{
protected:
    long     m_chartId;
    int      m_subwindow;
    string   m_prefix;
    double   m_dpiScale;

    int      m_x;
    int      m_y;
    int      m_width;
    int      m_height;

    color    m_bgColor;
    color    m_borderColor;
    color    m_textColor;
    string   m_font;
    int      m_fontSize;

    string MakeName(const string suffix) const
    {
        return (m_prefix + suffix);
    }

public:
    CChartDashboard(void)
        : m_chartId(0),
          m_subwindow(0),
          m_prefix("MqlDash_"),
          m_dpiScale(1.0),
          m_x(10),
          m_y(20),
          m_width(240),
          m_height(180),
          m_bgColor(C'24,28,36'),
          m_borderColor(clrDodgerBlue),
          m_textColor(clrWhite),
          m_font("Segoe UI"),
          m_fontSize(9)
    {
        Scale();
    }

    virtual ~CChartDashboard(void)
    {
        Deinit();
    }

    virtual bool Init(const long chartId = 0, const int subwindow = 0, const string prefix = "MqlDash_")
    {
        m_chartId = chartId;
        m_subwindow = subwindow;
        m_prefix = (StringLen(prefix) > 0) ? prefix : "MqlDash_";
        Scale();
        return true;
    }

    virtual void Deinit(void)
    {
        if(StringLen(m_prefix) == 0)
            return;

        ObjectsDeleteAll(m_chartId, m_prefix);
        ChartRedraw(m_chartId);
        if(m_chartId != 0)
        {
            ObjectsDeleteAll(0, m_prefix);
            ChartRedraw(0);
        }
    }

    virtual int Scale(const int baseValue) const
    {
        if(baseValue == 0)
            return 0;

        const long dpi = TerminalInfoInteger(TERMINAL_SCREEN_DPI);
        const double effectiveDpi = (dpi <= 0) ? 96.0 : (double)dpi;
        int scaled = (int)MathRound((baseValue * effectiveDpi) / 96.0);
        if(baseValue > 0 && scaled < 1)
            scaled = 1;
        else if(baseValue < 0 && scaled > -1)
            scaled = -1;
        return scaled;
    }

    virtual void Scale(void)
    {
        const long dpi = TerminalInfoInteger(TERMINAL_SCREEN_DPI);
        m_dpiScale = (dpi <= 0) ? 1.0 : ((double)dpi / 96.0);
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

        ObjectSetInteger(m_chartId, objName, OBJPROP_CORNER, CORNER_LEFT_UPPER);
        ObjectSetInteger(m_chartId, objName, OBJPROP_XDISTANCE, Scale(x));
        ObjectSetInteger(m_chartId, objName, OBJPROP_YDISTANCE, Scale(y));
        ObjectSetInteger(m_chartId, objName, OBJPROP_XSIZE, Scale(w));
        ObjectSetInteger(m_chartId, objName, OBJPROP_YSIZE, Scale(h));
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

        ObjectSetInteger(m_chartId, objName, OBJPROP_CORNER, CORNER_LEFT_UPPER);
        ObjectSetInteger(m_chartId, objName, OBJPROP_XDISTANCE, Scale(x));
        ObjectSetInteger(m_chartId, objName, OBJPROP_YDISTANCE, Scale(y));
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

        ObjectSetInteger(m_chartId, objName, OBJPROP_CORNER, CORNER_LEFT_UPPER);
        ObjectSetInteger(m_chartId, objName, OBJPROP_XDISTANCE, Scale(x));
        ObjectSetInteger(m_chartId, objName, OBJPROP_YDISTANCE, Scale(y));
        ObjectSetInteger(m_chartId, objName, OBJPROP_XSIZE, Scale(w));
        ObjectSetInteger(m_chartId, objName, OBJPROP_YSIZE, Scale(h));
        ObjectSetString(m_chartId, objName, OBJPROP_TEXT, text);
        ObjectSetInteger(m_chartId, objName, OBJPROP_BGCOLOR, bgColor);
        ObjectSetInteger(m_chartId, objName, OBJPROP_COLOR, textColor);
        ObjectSetString(m_chartId, objName, OBJPROP_FONT, font);
        ObjectSetInteger(m_chartId, objName, OBJPROP_FONTSIZE, Scale(effectiveFontSize));
        ObjectSetInteger(m_chartId, objName, OBJPROP_SELECTABLE, false);
        ObjectSetInteger(m_chartId, objName, OBJPROP_SELECTED, false);
        ObjectSetInteger(m_chartId, objName, OBJPROP_HIDDEN, true);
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

        ObjectSetInteger(m_chartId, objName, OBJPROP_CORNER, CORNER_LEFT_UPPER);
        ObjectSetInteger(m_chartId, objName, OBJPROP_XDISTANCE, Scale(x));
        ObjectSetInteger(m_chartId, objName, OBJPROP_YDISTANCE, Scale(y));
        ObjectSetInteger(m_chartId, objName, OBJPROP_XSIZE, Scale(w));
        ObjectSetInteger(m_chartId, objName, OBJPROP_YSIZE, Scale(h));
        ObjectSetString(m_chartId, objName, OBJPROP_TEXT, text);
        ObjectSetInteger(m_chartId, objName, OBJPROP_BGCOLOR, bgColor);
        ObjectSetInteger(m_chartId, objName, OBJPROP_COLOR, textColor);
        ObjectSetString(m_chartId, objName, OBJPROP_FONT, font);
        ObjectSetInteger(m_chartId, objName, OBJPROP_FONTSIZE, Scale(effectiveFontSize));
        ObjectSetInteger(m_chartId, objName, OBJPROP_READONLY, readOnly);
        ObjectSetInteger(m_chartId, objName, OBJPROP_SELECTABLE, false);
        ObjectSetInteger(m_chartId, objName, OBJPROP_SELECTED, false);
        ObjectSetInteger(m_chartId, objName, OBJPROP_HIDDEN, true);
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

    virtual bool ResetButton(const string name)
    {
        const string objName = MakeName(name);
        if(!ObjectSetInteger(m_chartId, objName, OBJPROP_STATE, false))
            return false;
        Redraw();
        return true;
    }

    virtual void OnEvent(const int id, const long &lparam, const double &dparam, const string &sparam) {}

    virtual void Redraw(void)
    {
        ChartRedraw(m_chartId);
    }
};
