package com.taskapp.servlet;

import com.taskapp.dao.UserDAO;
import com.taskapp.model.User;
import com.taskapp.util.PageUtil;

import jakarta.servlet.ServletException;
import jakarta.servlet.annotation.WebServlet;
import jakarta.servlet.http.*;
import java.io.IOException;
import java.io.PrintWriter;

@WebServlet("/LoginServlet")
public class LoginServlet extends HttpServlet {

    protected void doPost(HttpServletRequest req, HttpServletResponse resp)
            throws ServletException, IOException {

        String email = req.getParameter("email");
        String password = req.getParameter("password");

        User user = new UserDAO().login(email, password);

        if (user != null) {
            HttpSession session = req.getSession();
            session.setAttribute("userId", user.getId());
            session.setAttribute("name", user.getName());
            PageUtil.setFlash(session, "Logged in successfully. Welcome back!");
            PageUtil.logActivity(session, "Logged in");
            resp.sendRedirect("dashboard.html");
        } else {
            renderMessage(resp, "Login Failed", "Invalid email or password. Please try again.", "login.html", "Try Again");
        }
    }

    private void renderMessage(HttpServletResponse resp, String title, String message, String backHref, String backLabel)
            throws IOException {
        resp.setContentType("text/html");
        PrintWriter out = resp.getWriter();

        out.println("<!DOCTYPE html><html lang='en'><head><meta charset='UTF-8'>");
        out.println("<meta name='viewport' content='width=device-width, initial-scale=1.0'>");
        out.println("<title>" + title + " | Procrastinot</title>");
        out.println("<link rel='stylesheet' href='CSS/style.css'></head>");
        out.println("<body class='auth-page'>");

        out.println("<nav class='navbar'><a href='index.html' class='logo'><div class='logo-icon'>P</div><span>Procrastinot</span></a></nav>");

        out.println("<main class='auth-container'>");
        out.println("<div class='dashboard-card' style='max-width:440px;width:100%;padding:40px;text-align:center;'>");
        out.println("<div class='form-icon' style='margin:0 auto 20px;'>\u26A0\uFE0F</div>");
        out.println("<h1 style='font-size:24px;margin-bottom:12px;color:#29233d;'>" + title + "</h1>");
        out.println("<p style='color:#777181;font-size:13px;line-height:1.7;margin-bottom:26px;'>" + message + "</p>");
        out.println("<a href='" + backHref + "' class='auth-submit' style='display:inline-block;text-decoration:none;'>" + backLabel + "</a>");
        out.println("</div></main>");

        out.println("<footer class='auth-footer'><span>&copy; 2026 Procrastinot</span><span>Plan less. Procrastinate less. Progress more.</span></footer>");
        out.println("</body></html>");
    }
}
