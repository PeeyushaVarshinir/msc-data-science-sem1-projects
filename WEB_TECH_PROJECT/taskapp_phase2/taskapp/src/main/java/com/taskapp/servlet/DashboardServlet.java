package com.taskapp.servlet;

import com.taskapp.dao.TaskDAO;
import com.taskapp.model.Task;
import com.taskapp.util.PageUtil;

import jakarta.servlet.ServletException;
import jakarta.servlet.annotation.WebServlet;
import jakarta.servlet.http.*;
import java.io.IOException;
import java.io.PrintWriter;
import java.time.LocalDate;
import java.time.format.TextStyle;
import java.util.List;
import java.util.Locale;
import java.util.stream.Collectors;

@WebServlet("/dashboard.html")
public class DashboardServlet extends HttpServlet {

    protected void doGet(HttpServletRequest req, HttpServletResponse resp)
            throws ServletException, IOException {

        HttpSession session = req.getSession(false);
        if (session == null || session.getAttribute("userId") == null) {
            resp.sendRedirect("login.html");
            return;
        }
        int userId = (int) session.getAttribute("userId");
        String name = (String) session.getAttribute("name");

        TaskDAO dao = new TaskDAO();
        int[] stats = dao.getStats(userId); // total, pending, completed, highPriority
        List<Task> allTasks = dao.getTasksForUser(userId); // already ordered by deadline ASC

        List<Task> todaysTasks = allTasks.stream()
                .filter(t -> !"Completed".equalsIgnoreCase(t.getStatus()))
                .limit(3)
                .collect(Collectors.toList());

        List<Task> upcoming = allTasks.stream()
                .filter(t -> t.getDeadline() != null && !"Completed".equalsIgnoreCase(t.getStatus()))
                .limit(3)
                .collect(Collectors.toList());

        resp.setContentType("text/html");
        PrintWriter out = resp.getWriter();

        out.println(PageUtil.pageStart("Dashboard", "dashboard", session));
        out.println(PageUtil.flashBanner(session));

        out.println("<section class='dashboard-welcome'><div>");
        out.println("<div class='welcome-label'>\u2726 YOUR PRODUCTIVITY SPACE</div>");
        out.println("<h1>Welcome back, " + PageUtil.escape(name) + "! \uD83D\uDC4B</h1>");
        out.println("<p>Let's make today productive. One task at a time.</p></div>");
        out.println("<a href='add-task.html' class='primary-dashboard-btn'>+ Add New Task</a>");
        out.println("</section>");

        out.println("<section class='stats-grid'>");
        out.println("<div class='stat-card'><div class='stat-icon purple'>\u2713</div><div><span>Total Tasks</span><strong>" + stats[0] + "</strong></div></div>");
        out.println("<div class='stat-card'><div class='stat-icon orange'>\u25F7</div><div><span>Pending</span><strong>" + stats[1] + "</strong></div></div>");
        out.println("<div class='stat-card'><div class='stat-icon green'>\u2713</div><div><span>Completed</span><strong>" + stats[2] + "</strong></div></div>");
        out.println("<div class='stat-card'><div class='stat-icon red'>!</div><div><span>High Priority</span><strong>" + stats[3] + "</strong></div></div>");
        out.println("</section>");

        // ---- Today's Tasks ----
        out.println("<section class='dashboard-grid'>");
        out.println("<div class='dashboard-card tasks-card'><div class='card-heading'><div><h2>Today's Tasks</h2><p>Stay on top of what matters.</p></div><a href='task-list.html'>View all \u2192</a></div>");
        out.println("<div class='task-preview'>");
        if (todaysTasks.isEmpty()) {
            out.println("<p style='padding:15px 0;color:#9a95a5;font-size:11px;'>No pending tasks &mdash; you're all caught up!</p>");
        }
        for (Task t : todaysTasks) {
            String priority = PageUtil.nz(t.getPriority());
            out.println("<div class='preview-task'>");
            out.println("<div class='task-check'>\u25CB</div>");
            out.println("<div class='task-details'><strong>" + PageUtil.escape(t.getTitle()) + "</strong><small>" + PageUtil.escape(t.getSubject()) + "</small></div>");
            out.println("<span class='task-priority " + PageUtil.escape(priority.toLowerCase()) + "'>" + PageUtil.escape(priority) + "</span>");
            out.println("</div>");
        }
        out.println("</div></div>");

        // ---- Progress ----
        int pct = stats[0] == 0 ? 0 : (int) Math.round((stats[2] * 100.0) / stats[0]);
        out.println("<div class='dashboard-card progress-card'><div class='card-heading'><div><h2>Your Progress</h2><p>Overall completion.</p></div></div>");
        out.println("<div class='progress-content'><div class='progress-circle'><div><strong>" + pct + "%</strong><span>Complete</span></div></div>");
        out.println("<div class='progress-summary'><strong>" + (pct >= 50 ? "Great progress! \uD83C\uDF89" : "Keep going!") + "</strong>");
        out.println("<p>You've completed " + stats[2] + " out of " + stats[0] + " tasks.</p></div></div></div>");
        out.println("</section>");

        // ---- Upcoming Deadlines ----
        out.println("<section class='dashboard-card deadlines-card'><div class='card-heading'><div><h2>Upcoming Deadlines</h2><p>Don't let important tasks sneak up on you.</p></div><a href='task-list.html'>View tasks \u2192</a></div>");
        out.println("<div class='deadline-list'>");
        if (upcoming.isEmpty()) {
            out.println("<p style='padding:15px 0;color:#9a95a5;font-size:11px;'>No deadlines scheduled yet.</p>");
        }
        LocalDate today = LocalDate.now();
        for (Task t : upcoming) {
            LocalDate dl = t.getDeadline().toLocalDate();
            long diff = dl.toEpochDay() - today.toEpochDay();
            String badge = diff < 0 ? "Overdue" : diff == 0 ? "Today" : diff == 1 ? "Tomorrow" : diff + " days";
            String badgeClass = (diff <= 1) ? "deadline-badge urgent" : "deadline-badge";

            out.println("<div class='deadline-item'>");
            out.println("<div class='deadline-date'><strong>" + dl.getDayOfMonth() + "</strong><span>" + dl.getMonth().getDisplayName(TextStyle.SHORT, Locale.ENGLISH).toUpperCase() + "</span></div>");
            out.println("<div class='deadline-info'><strong>" + PageUtil.escape(t.getTitle()) + "</strong><span>" + PageUtil.escape(t.getSubject()) + "</span></div>");
            out.println("<span class='" + badgeClass + "'>" + badge + "</span>");
            out.println("</div>");
        }
        out.println("</div></section>");

        // ---- Recent Activity (kept in the session, not the database) ----
        List<String> activity = PageUtil.getActivity(session);
        out.println("<section class='dashboard-card deadlines-card'><div class='card-heading'><div><h2>Recent Activity</h2><p>Your last few actions this session. Stored in the session, so it clears when you log out.</p></div></div>");
        out.println("<div class='deadline-list'>");
        if (activity.isEmpty()) {
            out.println("<p style='padding:15px 0;color:#9a95a5;font-size:11px;'>No activity yet this session.</p>");
        }
        for (String a : activity) {
            out.println("<div class='deadline-item'><div class='deadline-info'><strong>" + PageUtil.escape(a) + "</strong></div></div>");
        }
        out.println("</div></section>");

        out.println(PageUtil.pageEnd());
    }
}
