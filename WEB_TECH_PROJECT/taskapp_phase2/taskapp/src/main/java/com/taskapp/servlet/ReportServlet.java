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
import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.util.List;

/**
 * Downloadable report (CSV, opens in Excel). Uses the same InsightsData as the Insights page.
 * "Content-Disposition: attachment" tells the browser to download the response as a file.
 */
@WebServlet("/insights-report.csv")
public class ReportServlet extends HttpServlet {

    private static final String NL = "\r\n";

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
        LocalDate today = LocalDate.now();
        InsightsData d = InsightsData.from(all, today);

        resp.setContentType("text/csv");
        resp.setCharacterEncoding("UTF-8");
        resp.setHeader("Content-Disposition", "attachment; filename=\"procrastinot-report-" + today + ".csv\"");
        resp.setHeader("Cache-Control", "no-store");

        StringBuilder sb = new StringBuilder();
        sb.append('\uFEFF'); // byte-order mark so Excel reads the file as UTF-8

        sb.append(text("Procrastinot Report")).append(NL);
        sb.append(text("Prepared for")).append(',').append(text(name)).append(NL);
        sb.append(text("Generated on")).append(',')
          .append(text(LocalDateTime.now().format(DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm")))).append(NL).append(NL);

        sb.append(text("SUMMARY")).append(NL);
        sb.append(text("Metric")).append(',').append(text("Value")).append(NL);
        row(sb, "Total tasks", String.valueOf(d.total));
        row(sb, "Pending", String.valueOf(d.pending));
        row(sb, "Completed", String.valueOf(d.completed));
        row(sb, "Overdue", String.valueOf(d.overdue));
        row(sb, "Completion rate (%)", String.valueOf(d.completionRate));
        row(sb, "Average days left (pending tasks with a deadline)", d.hasAvgDays() ? d.avgDaysText() : "n/a");
        row(sb, "Due in the next 7 days", String.valueOf(d.dueSoon));
        row(sb, "Number of subjects", String.valueOf(d.subjectCount));
        row(sb, "Average tasks per subject", d.avgPerSubjectText());
        sb.append(NL);

        sb.append(text("TASKS BY PRIORITY")).append(NL);
        sb.append(text("Priority")).append(',').append(text("Tasks")).append(',').append(text("Share (%)")).append(NL);
        priority(sb, "High", d.high, d);
        priority(sb, "Medium", d.medium, d);
        priority(sb, "Low", d.low, d);
        sb.append(NL);

        sb.append(text("TASKS BY SUBJECT")).append(NL);
        sb.append(text("Subject")).append(',').append(text("Tasks")).append(',').append(text("Completed"))
          .append(',').append(text("Pending")).append(',').append(text("Share (%)")).append(NL);
        for (InsightsData.SubjectRow r : d.subjects) {
            sb.append(text(r.name)).append(',').append(r.tasks).append(',').append(r.completed).append(',')
              .append(r.pending()).append(',').append(r.share).append(NL);
        }
        sb.append(NL);

        sb.append(text("ALL TASKS")).append(NL);
        sb.append(text("Title")).append(',').append(text("Subject")).append(',').append(text("Priority")).append(',')
          .append(text("Deadline")).append(',').append(text("Status")).append(',').append(text("Overdue")).append(NL);
        for (Task t : all) {
            sb.append(text(t.getTitle())).append(',').append(text(t.getSubject())).append(',')
              .append(text(t.getPriority())).append(',')
              .append(t.getDeadline() == null ? "" : t.getDeadline().toString()).append(',')
              .append(text(t.getStatus())).append(',').append(PageUtil.isOverdue(t) ? "Yes" : "No").append(NL);
        }

        PrintWriter out = resp.getWriter();
        out.print(sb);
        out.flush();
    }

    private void row(StringBuilder sb, String metric, String value) {
        sb.append(text(metric)).append(',').append(text(value)).append(NL);
    }

    private void priority(StringBuilder sb, String label, long count, InsightsData d) {
        sb.append(text(label)).append(',').append(count).append(',').append(d.pct(count)).append(NL);
    }

    /** Text cell: always quoted, inner quotes doubled; a leading = + - @ is neutralised so Excel never runs it as a formula. */
    static String text(String s) {
        if (s == null) return "\"\"";
        String v = s;
        if (!v.isEmpty()) {
            char c = v.charAt(0);
            if (c == '=' || c == '+' || c == '-' || c == '@' || c == '\t' || c == '\r') v = "'" + v;
        }
        return "\"" + v.replace("\"", "\"\"") + "\"";
    }
}
