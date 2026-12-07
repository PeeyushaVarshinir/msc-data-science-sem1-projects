package com.taskapp.servlet;

import com.taskapp.dao.TaskDAO;
import com.taskapp.model.Task;
import com.taskapp.util.PageUtil;

import jakarta.servlet.ServletException;
import jakarta.servlet.annotation.WebServlet;
import jakarta.servlet.http.*;
import java.io.IOException;

@WebServlet("/DeleteTaskServlet")
public class DeleteTaskServlet extends HttpServlet {

    protected void doGet(HttpServletRequest req, HttpServletResponse resp)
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

        TaskDAO dao = new TaskDAO();
        Task t = dao.getTaskById(taskId, userId); // fetch first so we can name it in the message
        if (t != null && dao.deleteTask(taskId, userId)) {
            PageUtil.setFlash(session, "Task \"" + t.getTitle() + "\" deleted.");
            PageUtil.logActivity(session, "Deleted task \"" + t.getTitle() + "\"");
        } else {
            PageUtil.setFlashError(session, "That task could not be deleted.");
        }
        resp.sendRedirect("task-list.html");
    }
}
