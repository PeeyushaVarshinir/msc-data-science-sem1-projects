package com.taskapp.servlet;

import com.taskapp.dao.TaskDAO;
import com.taskapp.model.Task;
import com.taskapp.util.PageUtil;

import jakarta.servlet.ServletException;
import jakarta.servlet.annotation.WebServlet;
import jakarta.servlet.http.*;
import java.io.IOException;
import java.io.PrintWriter;
import java.util.List;
import java.util.stream.Collectors;

// Mapped to the SAME url as the old static task-list.html (exact mapping wins).
@WebServlet("/task-list.html")
public class ViewTaskServlet extends HttpServlet {

    protected void doGet(HttpServletRequest req, HttpServletResponse resp)
            throws ServletException, IOException {

        HttpSession session = req.getSession(false);
        if (session == null || session.getAttribute("userId") == null) {
            resp.sendRedirect("login.html");
            return;
        }
        int userId = (int) session.getAttribute("userId");

        // Filters arrive as GET parameters: task-list.html?status=Pending&priority=High
        String statusFilter = clean(req.getParameter("status"));
        String priorityFilter = clean(req.getParameter("priority"));

        List<Task> all = new TaskDAO().getTasksForUser(userId);

        // Filtering happens on the in-memory list
        List<Task> shown = all.stream()
                .filter(t -> statusFilter.isEmpty() || statusFilter.equalsIgnoreCase(PageUtil.nz(t.getStatus())))
                .filter(t -> priorityFilter.isEmpty() || priorityFilter.equalsIgnoreCase(PageUtil.nz(t.getPriority())))
                .collect(Collectors.toList());

        long pending = all.stream().filter(t -> !"Completed".equalsIgnoreCase(t.getStatus())).count();
        long completed = all.size() - pending;
        long overdue = all.stream().filter(PageUtil::isOverdue).count();

        resp.setContentType("text/html");
        PrintWriter out = resp.getWriter();

        out.println(PageUtil.pageStart("My Tasks", "tasks", session));
        out.println(PageUtil.flashBanner(session));

        out.println("<section class='task-page-heading'><div>");
        out.println("<div class='page-label'>\u2726 TASK MANAGEMENT</div><h2>My Tasks</h2>");
        out.println("<p>Keep track of your pending and completed tasks.</p></div>");
        out.println("<a href='add-task.html' class='primary-dashboard-btn'>+ Add New Task</a></section>");

        // ---- Filter bar (a GET form) ----
        out.println("<form method='get' action='task-list.html' style='display:flex;gap:12px;align-items:flex-end;flex-wrap:wrap;margin-bottom:18px;'>");
        out.println("<div class='task-form-group' style='margin-bottom:0;min-width:170px;'><label>Status</label><select name='status'>");
        out.println(option("", "All statuses", statusFilter));
        out.println(option("Pending", "Pending", statusFilter));
        out.println(option("Completed", "Completed", statusFilter));
        out.println("</select></div>");
        out.println("<div class='task-form-group' style='margin-bottom:0;min-width:170px;'><label>Priority</label><select name='priority'>");
        out.println(option("", "All priorities", priorityFilter));
        out.println(option("High", "High", priorityFilter));
        out.println(option("Medium", "Medium", priorityFilter));
        out.println(option("Low", "Low", priorityFilter));
        out.println("</select></div>");
        out.println("<button type='submit' class='save-task-btn'>Apply</button>");
        out.println("<a href='task-list.html' class='cancel-task-btn'>Reset</a>");
        out.println("</form>");

        // ---- Table ----
        out.println("<section class='dashboard-card task-list-card'>");
        out.println("<div class='card-header'><div><h3>All Tasks</h3><p>Your current tasks and their status.</p></div></div>");
        out.println("<div class='table-wrapper'><table><thead><tr>");
        out.println("<th>Task</th><th>Subject</th><th>Priority</th><th>Deadline</th><th>Status</th><th>Actions</th>");
        out.println("</tr></thead><tbody>");

        if (all.isEmpty()) {
            out.println("<tr><td colspan='6'>No tasks yet &mdash; <a href='add-task.html'>add your first one!</a></td></tr>");
        } else if (shown.isEmpty()) {
            out.println("<tr><td colspan='6'>No tasks match these filters. <a href='task-list.html'>Clear filters</a></td></tr>");
        }

        for (Task t : shown) {
            String priority = PageUtil.nz(t.getPriority());
            String status = PageUtil.nz(t.getStatus()).isEmpty() ? "Pending" : t.getStatus();
            out.println("<tr>");
            out.println("<td><strong>" + PageUtil.escape(t.getTitle()) + "</strong></td>");
            out.println("<td>" + PageUtil.escape(t.getSubject()) + "</td>");
            out.println("<td><span class='priority " + PageUtil.escape(priority.toLowerCase()) + "'>" + PageUtil.escape(priority) + "</span></td>");
            out.println("<td>" + PageUtil.formatDate(t.getDeadline())
                    + (PageUtil.isOverdue(t) ? " <span class='priority high' style='margin-left:8px;'>Overdue</span>" : "") + "</td>");
            out.println("<td><span class='status " + PageUtil.escape(status.toLowerCase()) + "'>" + PageUtil.escape(status) + "</span></td>");
            out.println("<td>"
                    + "<a href='EditTaskServlet?id=" + t.getId() + "'>Edit</a> | "
                    + "<a href='DeleteTaskServlet?id=" + t.getId() + "' onclick=\"return confirm('Delete this task?')\">Delete</a>"
                    + "</td>");
            out.println("</tr>");
        }
        out.println("</tbody></table></div>");

        // ---- Summary line ----
        out.println("<div style='padding:14px 23px;font-size:12px;color:#8b8699;border-top:1px solid #f0edf4;'>"
                + "Showing " + shown.size() + " of " + all.size() + " tasks \u00B7 "
                + pending + " pending \u00B7 " + completed + " completed \u00B7 " + overdue + " overdue</div>");
        out.println("</section>");

        out.println(PageUtil.pageEnd());
    }

    private String clean(String s) {
        if (s == null) return "";
        s = s.trim();
        return "All".equalsIgnoreCase(s) ? "" : s;
    }

    private String option(String value, String label, String current) {
        return "<option value='" + value + "'" + (value.equalsIgnoreCase(current) ? " selected" : "") + ">" + label + "</option>";
    }
}
