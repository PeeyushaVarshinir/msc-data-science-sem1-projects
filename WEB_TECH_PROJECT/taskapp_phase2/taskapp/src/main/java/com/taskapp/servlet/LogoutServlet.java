package com.taskapp.servlet;

import jakarta.servlet.ServletException;
import jakarta.servlet.annotation.WebServlet;
import jakarta.servlet.http.*;
import java.io.IOException;

@WebServlet("/LogoutServlet")
public class LogoutServlet extends HttpServlet {

    protected void doGet(HttpServletRequest req, HttpServletResponse resp)
            throws ServletException, IOException {

        HttpSession session = req.getSession(false);
        if (session != null) {
            session.invalidate();
        }
        // Auto-logout after inactivity goes to the login page; a normal logout goes home
        if ("timeout".equals(req.getParameter("reason"))) {
            resp.sendRedirect("login.html");
        } else {
            resp.sendRedirect("index.html");
        }
    }
}