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

public:
    CChartDashboard(void) : m_chartId(0), m_subwindow(0), m_prefix("MqlDash_"), m_dpiScale(1.0) {}
    virtual ~CChartDashboard(void) {}

    virtual bool     Init(const long chartId = 0, const int subwindow = 0, const string prefix = "MqlDash_")
    {
        m_chartId = chartId;
        m_subwindow = subwindow;
        m_prefix = prefix;
        return true;
    }
    virtual void     Deinit(void) {}

    virtual void     OnEvent(const int id, const long &lparam, const double &dparam, const string &sparam) {}
    virtual void     Scale(void) {}
    virtual void     Redraw(void) {}
};
