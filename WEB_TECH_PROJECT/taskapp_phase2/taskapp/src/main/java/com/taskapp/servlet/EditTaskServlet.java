package com.taskapp.servlet;

import com.taskapp.dao.TaskDAO;
import com.taskapp.model.Task;
import com.taskapp.util.PageUtil;

import jakarta.servlet.ServletException;
import jakarta.servlet.annotation.WebServlet;
import jakarta.servlet.http.*;
import java.io.IOException;
import java.io.PrintWriter;
import java.sql.Date;

@WebServlet("/EditTaskServlet")
public class EditTaskServlet extends HttpServlet {

    // GET: load the task and show a pre-filled form
    protected void doGet(HttpServletRequest req, HttpServletResponse resp)
            throws ServletException, IOException {

        HttpSession session = req.getSession(false);
        if (session == null || session.getAttribute("userId") == null) {
            resp.sendRedirect("login.html");
            return;
        }
        int userId = (int) session.getAttribute("userId");

        Task t = null;
        try {
            t = new TaskDAO().getTaskById(Integer.parseInt(req.getParameter("id")), userId);
        } catch (NumberFormatException e) {
            // missing or invalid id -> handled below
        }
        if (t == null) {
            PageUtil.setFlashError(session, "That task could not be found.");
            resp.sendRedirect("task-list.html");
            return;
        }

        resp.setContentType("text/html");
        PrintWriter out = resp.getWriter();

        out.println(PageUtil.pageStart("Edit Task", "tasks", session));
        out.println(PageUtil.flashBanner(session));

        out.println("<section class='task-page-heading'><div>");
        out.println("<div class='page-label'>\u2726 TASK MANAGEMENT</div><h2>Edit Task</h2>");
        out.println("<p>Update the details below and save your changes.</p></div>");
        out.println("<a href='task-list.html' class='view-tasks-btn'>View My Tasks \u2192</a></section>");

        out.println("<section class='add-task-card'>");
        out.println("<div class='add-task-card-header'><div class='form-icon'>\u270E</div>");
        out.println("<div><h2>Task Details</h2><p>Editing \u201C" + PageUtil.escape(t.getTitle()) + "\u201D</p></div></div>");

        out.println("<form method='post' action='EditTaskServlet'>");
        out.println("<input type='hidden' name='id' value='" + t.getId() + "'>");

        out.println("<div class='task-form-group'><label>Task Title</label>");
        out.println("<input type='text' name='title' value='" + PageUtil.escape(t.getTitle()) + "'></div>");

        out.println("<div class='task-form-group'><label>Subject</label>");
        out.println("<input type='text' name='subject' value='" + PageUtil.escape(t.getSubject()) + "'></div>");

        out.println("<div class='task-form-row'>");
        out.println("<div class='task-form-group'><label>Priority</label><select name='priority'>");
        for (String p : new String[]{"Low", "Medium", "High"}) {
            out.println("<option value='" + p + "' " + (p.equals(t.getPriority()) ? "selected" : "") + ">" + p + "</option>");
        }
        out.println("</select></div>");

        out.println("<div class='task-form-group'><label>Deadline</label>");
        out.println("<input type='date' name='deadline' value='" + (t.getDeadline() != null ? t.getDeadline() : "") + "'></div>");
        out.println("</div>");

        out.println("<div class='task-form-group'><label>Status</label><select name='status'>");
        for (String s : new String[]{"Pending", "Completed"}) {
            out.println("<option value='" + s + "' " + (s.equals(t.getStatus()) ? "selected" : "") + ">" + s + "</option>");
        }
        out.println("</select></div>");

        out.println("<div class='form-actions'>");
        out.println("<a href='task-list.html' class='cancel-task-btn'>Cancel</a>");
        out.println("<button type='submit' class='save-task-btn'>Update Task <span>\u2192</span></button>");
        out.println("</div></form></section>");

        out.println(PageUtil.pageEnd());
    }

    // POST: save the changes
    protected void doPost(HttpServletRequest req, HttpServletResponse resp)
            throws ServletException, IOException {

        HttpSession session = req.getSession(false);
        if (session == null || session.getAttribute("userId") == null) {
            resp.sendRedirect("login.html");
            return;
        }
        int userId = (int) session.getAttribute("userId");

        int taskId;
        try {
            taskId = Integer.parseInt(req.getParameter("id"));
        } catch (NumberFormatException e) {
            PageUtil.setFlashError(session, "That task could not be found.");
            resp.sendRedirect("task-list.html");
            return;
        }

        String title = PageUtil.nz(req.getParameter("title")).trim();
        if (title.isEmpty()) {
            PageUtil.setFlashError(session, "The task title cannot be empty.");
            resp.sendRedirect("EditTaskServlet?id=" + taskId);
            return;
        }

        Task t = new Task();
        t.setId(taskId);
        t.setUserId(userId);
        t.setTitle(title);
        t.setSubject(PageUtil.nz(req.getParameter("subject")).trim());
        t.setPriority(req.getParameter("priority"));
        t.setStatus(req.getParameter("status"));
        String deadlineStr = PageUtil.nz(req.getParameter("deadline")).trim();
        try {
            if (!deadlineStr.isEmpty()) t.setDeadline(Date.valueOf(deadlineStr));
        } catch (IllegalArgumentException e) {
            PageUtil.setFlashError(session, "That deadline is not a valid date.");
            resp.sendRedirect("EditTaskServlet?id=" + taskId);
            return;
        }

        if (new TaskDAO().updateTask(t)) {
            PageUtil.setFlash(session, "Task \"" + title + "\" updated.");
            String what = "Completed".equalsIgnoreCase(t.getStatus()) ? "Completed" : "Edited";
            PageUtil.logActivity(session, what + " task \"" + title + "\"");
        } else {
            PageUtil.setFlashError(session, "Could not update the task. Please try again.");
        }
        resp.sendRedirect("task-list.html");
    }
}
