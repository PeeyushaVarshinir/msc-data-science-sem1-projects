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

// Mapped to BOTH the form's POST target and the page URL "add-task.html".
// An exact servlet mapping beats a static file of the same name, so the old
// static add-task.html is simply replaced by this servlet-rendered version
// (which now shows the logged-in user and requires a session).
@WebServlet({"/AddTaskServlet", "/add-task.html"})
public class AddTaskServlet extends HttpServlet {

    // GET: show the Add Task form
    protected void doGet(HttpServletRequest req, HttpServletResponse resp)
            throws ServletException, IOException {

        HttpSession session = req.getSession(false);
        if (session == null || session.getAttribute("userId") == null) {
            resp.sendRedirect("login.html");
            return;
        }

        resp.setContentType("text/html");
        PrintWriter out = resp.getWriter();

        out.println(PageUtil.pageStart("Add Task", "add", session));
        out.println(PageUtil.flashBanner(session));

        out.println("""
            <section class='task-page-heading'>
              <div>
                <div class='welcome-label'>\u2726 TASK MANAGEMENT</div>
                <h1>Create a new task \u2728</h1>
                <p>Add your task details and stay one step ahead of your deadlines.</p>
              </div>
              <a href='task-list.html' class='view-tasks-btn'>View My Tasks \u2192</a>
            </section>

            <section class='add-task-card'>
              <div class='add-task-card-header'>
                <div class='form-icon'>\uFF0B</div>
                <div><h2>Task Details</h2><p>Fill in the information below to create a new task.</p></div>
              </div>

              <form id='taskForm' action='AddTaskServlet' method='post' onsubmit='return validateTask()'>
                <div class='task-form-group'>
                  <label for='title'>Task Title</label>
                  <input type='text' id='title' name='title' placeholder='e.g. Complete DSA Assignment'>
                  <span class='error' id='titleError'></span>
                </div>

                <div class='task-form-group'>
                  <label for='subject'>Subject</label>
                  <input type='text' id='subject' name='subject' placeholder='e.g. Data Structures'>
                  <span class='error' id='subjectError'></span>
                </div>

                <div class='task-form-row'>
                  <div class='task-form-group'>
                    <label for='priority'>Priority</label>
                    <select id='priority' name='priority'>
                      <option value=''>Select priority</option>
                      <option value='Low'>Low</option>
                      <option value='Medium'>Medium</option>
                      <option value='High'>High</option>
                    </select>
                    <span class='error' id='priorityError'></span>
                  </div>
                  <div class='task-form-group'>
                    <label for='deadline'>Deadline</label>
                    <input type='date' id='deadline' name='deadline'>
                    <span class='error' id='deadlineError'></span>
                  </div>
                </div>

                <div class='form-actions'>
                  <a href='dashboard.html' class='cancel-task-btn'>Cancel</a>
                  <button type='submit' class='save-task-btn'>Save Task <span>\u2192</span></button>
                </div>
              </form>
            </section>

            <div class='task-tip'>
              <div class='task-tip-icon'>\u2726</div>
              <div>
                <strong>Stay organized</strong>
                <p>Breaking your work into smaller tasks can make large assignments feel more manageable.</p>
              </div>
            </div>
            """);

        out.println(PageUtil.pageEnd("JS/validate-task.js"));
    }

    // POST: save the new task
    protected void doPost(HttpServletRequest req, HttpServletResponse resp)
            throws ServletException, IOException {

        HttpSession session = req.getSession(false);
        if (session == null || session.getAttribute("userId") == null) {
            resp.sendRedirect("login.html");
            return;
        }
        int userId = (int) session.getAttribute("userId");

        String title = PageUtil.nz(req.getParameter("title")).trim();
        String subject = PageUtil.nz(req.getParameter("subject")).trim();
        String priority = PageUtil.nz(req.getParameter("priority")).trim();
        String deadlineStr = PageUtil.nz(req.getParameter("deadline")).trim();

        // Server-side check (the JavaScript check can be bypassed)
        if (title.isEmpty() || subject.isEmpty() || priority.isEmpty() || deadlineStr.isEmpty()) {
            PageUtil.setFlashError(session, "Please fill in all the fields.");
            resp.sendRedirect("add-task.html");
            return;
        }

        Task t = new Task();
        t.setUserId(userId);
        t.setTitle(title);
        t.setSubject(subject);
        t.setPriority(priority);
        try {
            t.setDeadline(Date.valueOf(deadlineStr)); // expects yyyy-MM-dd from <input type=date>
        } catch (IllegalArgumentException e) {
            PageUtil.setFlashError(session, "That deadline is not a valid date.");
            resp.sendRedirect("add-task.html");
            return;
        }

        if (new TaskDAO().addTask(t)) {
            PageUtil.setFlash(session, "Task \"" + title + "\" added.");
            PageUtil.logActivity(session, "Added task \"" + title + "\"");
        } else {
            PageUtil.setFlashError(session, "Could not save the task. Please try again.");
        }
        resp.sendRedirect("task-list.html"); // handled dynamically by ViewTaskServlet
    }
}
