package com.taskapp.servlet;

import com.taskapp.dao.TaskDAO;
import com.taskapp.model.Task;
import com.taskapp.util.InsightsData;
import com.taskapp.util.PageUtil;

import jakarta.servlet.ServletException;
import jakarta.servlet.annotation.WebServlet;
import jakarta.servlet.http.*;
import java.io.IOException;
import java.io.PrintWriter;
import java.time.LocalDate;
import java.util.List;

/**
 * Phase 4: aggregated results (totals, percentages, averages, grouping).
 * Input (tasks added earlier) -> process (InsightsData) -> display (HTML) -> download (ReportServlet).
 */
@WebServlet("/insights.html")
public class InsightsServlet extends HttpServlet {

    // PRINT / SAVE AS PDF styling. Works the same in light AND dark mode: every piece of text is forced dark,
    // every background light, so the PDF is always readable on white paper. (!important beats the dark-mode rules.)
    private static final String PRINT_CSS =
        "<style>"
      + ".print-only{display:none}"
      + "@media print{"
      + "*{-webkit-print-color-adjust:exact;print-color-adjust:exact}"
      + ".dashboard-header,.dashboard-sidebar,.dashboard-footer,.report-actions,.no-print{display:none!important}"
      + ".print-only{display:block!important;margin-bottom:14px;font-size:13px}"
      // all text dark
      + "body,body *{color:#1b1830!important}"
      // secondary text slightly softer, still clearly readable
      + ".card-heading p,.card-header p,.task-page-heading p,.stat-card span{color:#4d4a5c!important}"
      // keep the coloured accents, in darker shades that print well
      + ".page-label{color:#5b3fc4!important}"
      + ".stat-icon.purple{color:#5b3fc4!important}.stat-icon.orange{color:#a8650d!important}"
      + ".stat-icon.green{color:#2f7d52!important}.stat-icon.red{color:#c04848!important}"
      // all backgrounds light
      + "html,body,.pro-dashboard,.pro-dashboard.dark-mode,.dashboard-main{background:#fff!important}"
      + ".dashboard-main{margin-left:0!important;padding:0!important;max-width:none!important}"
      + ".dashboard-card,.stat-card,.pro-dashboard.dark-mode .dashboard-card,.pro-dashboard.dark-mode .stat-card"
      + "{background:#fff!important;border:1px solid #cfcad9!important;box-shadow:none!important;break-inside:avoid}"
      + ".card-heading,.card-header{border-color:#e3dfeb!important}"
      + ".task-list-card table{min-width:0!important}"
      + ".task-list-card table thead{background:#efecf6!important}"
      + ".task-list-card table th,.task-list-card table td{border-color:#e3dfeb!important}"
      // four summary cards per row so the report is shorter
      + ".stats-grid{grid-template-columns:repeat(4,1fr)!important;gap:10px!important}"
      + ".pro-dashboard .stat-card{min-height:0!important;padding:12px!important}"
      + "}"
      + "</style>";

    protected void doGet(HttpServletRequest req, HttpServletResponse resp)
            throws ServletException, IOException {

        HttpSession session = req.getSession(false);
        if (session == null || session.getAttribute("userId") == null) {
            resp.sendRedirect("login.html");
            return;
        }
        int userId = (int) session.getAttribute("userId");
        String name = (String) session.getAttribute("name");

        List<Task> all = new TaskDAO().getTasksForUser(userId);

        resp.setContentType("text/html");
        PrintWriter out = resp.getWriter();

        out.println(PageUtil.pageStart("Insights", "insights", session));
        out.println(PRINT_CSS);
        out.println(PageUtil.flashBanner(session));

        out.println("<div class='print-only'><strong>Procrastinot Report</strong> &middot; " + PageUtil.escape(name)
                + " &middot; " + LocalDate.now() + "</div>");

        out.println("<section class='task-page-heading'><div>");
        out.println("<div class='page-label'>\u2726 DATA INSIGHTS</div><h2>Insights</h2>");
        out.println("<p>Totals, averages and summaries calculated from your tasks.</p></div>");
        if (all.isEmpty()) {
            out.println("<a href='add-task.html' class='primary-dashboard-btn'>+ Add New Task</a></section>");
            out.println("<section class='dashboard-card'><div style='padding:40px;text-align:center;opacity:0.8;font-size:13px;'>"
                    + "No data yet. <a href='add-task.html'>Add a few tasks</a> and your insights will appear here.</div></section>");
            out.println(PageUtil.pageEnd());
            return;
        }
        // Report buttons: CSV download (opens in Excel) and print / save as PDF
        out.println("<div class='report-actions' style='display:flex;gap:10px;flex-wrap:wrap;'>");
        out.println("<a href='insights-report.csv' class='primary-dashboard-btn'>\u2B07 Download Report (CSV)</a>");
        out.println("<button type='button' class='cancel-task-btn' style='cursor:pointer;' onclick='window.print()'>Print / Save as PDF</button>");
        out.println("</div></section>");

        InsightsData d = InsightsData.from(all, LocalDate.now());

        // ---------- stat cards ----------
        out.println("<section class='stats-grid'>");
        out.println(card("purple", "\u2713", "Total Tasks", String.valueOf(d.total)));
        out.println(card("orange", "\u25F7", "Pending", String.valueOf(d.pending)));
        out.println(card("green", "\u2713", "Completed", String.valueOf(d.completed)));
        out.println(card("red", "!", "Overdue", String.valueOf(d.overdue)));
        out.println(card("purple", "%", "Completion Rate", d.completionRate + "%"));
        out.println(card("orange", "~", "Avg Days Left", d.avgDaysText()));
        out.println(card("red", "7", "Due in 7 Days", String.valueOf(d.dueSoon)));
        out.println(card("green", "#", "Subjects", String.valueOf(d.subjectCount)));
        out.println("</section>");
        out.println("<p style='margin:0 0 18px;font-size:11px;opacity:0.7;'>Average days left is calculated over pending tasks that have a deadline. A negative value means those tasks are running behind.</p>");

        // ---------- tasks by priority (bars) ----------
        out.println("<section class='dashboard-card' style='margin-bottom:18px;'>");
        out.println("<div class='card-heading'><div><h2>Tasks by Priority</h2><p>How your workload is spread.</p></div></div>");
        out.println("<div style='padding:20px 23px;'>");
        out.println(bar("High", d.high, d.pct(d.high), "#d45b5b"));
        out.println(bar("Medium", d.medium, d.pct(d.medium), "#d38b28"));
        out.println(bar("Low", d.low, d.pct(d.low), "#459768"));
        out.println("</div></section>");

        // ---------- tasks by subject (table) ----------
        out.println("<section class='dashboard-card task-list-card'>");
        out.println("<div class='card-header'><div><h3>Tasks by Subject</h3><p>Grouped and sorted by number of tasks.</p></div></div>");
        out.println("<div class='table-wrapper'><table><thead><tr>");
        out.println("<th>Subject</th><th>Tasks</th><th>Completed</th><th>Pending</th><th>Share</th>");
        out.println("</tr></thead><tbody>");
        for (InsightsData.SubjectRow r : d.subjects) {
            out.println("<tr><td><strong>" + PageUtil.escape(r.name) + "</strong></td>"
                    + "<td>" + r.tasks + "</td><td>" + r.completed + "</td><td>" + r.pending() + "</td>"
                    + "<td>" + r.share + "%</td></tr>");
        }
        out.println("</tbody></table></div>");
        out.println("<div style='padding:14px 23px;font-size:12px;opacity:0.7;border-top:1px solid rgba(127,127,127,0.2);'>"
                + d.subjectCount + " subjects \u00B7 average " + d.avgPerSubjectText() + " tasks per subject</div>");
        out.println("</section>");

        out.println(PageUtil.pageEnd());
    }

    private String card(String colour, String icon, String label, String value) {
        return "<div class='stat-card'><div class='stat-icon " + colour + "'>" + icon + "</div>"
                + "<div><span>" + label + "</span><strong>" + value + "</strong></div></div>";
    }

    private String bar(String label, long count, int pct, String colour) {
        return "<div style='display:flex;align-items:center;gap:12px;margin-bottom:14px;'>"
                + "<span style='width:70px;font-size:12px;font-weight:700;'>" + label + "</span>"
                + "<div style='flex:1;background:rgba(127,127,127,0.18);border-radius:20px;height:10px;overflow:hidden;'>"
                + "<div style='width:" + pct + "%;height:100%;background:" + colour + ";border-radius:20px;'></div></div>"
                + "<span style='width:80px;text-align:right;font-size:12px;opacity:0.75;'>" + count + " (" + pct + "%)</span></div>";
    }
}
