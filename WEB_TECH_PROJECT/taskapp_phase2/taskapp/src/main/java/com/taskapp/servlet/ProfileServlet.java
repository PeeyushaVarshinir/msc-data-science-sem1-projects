package com.taskapp.servlet;

import com.taskapp.dao.UserDAO;
import com.taskapp.util.PageUtil;

import jakarta.servlet.ServletException;
import jakarta.servlet.annotation.WebServlet;
import jakarta.servlet.http.*;
import java.io.IOException;
import java.io.PrintWriter;

// Edit Profile (display name only). GET shows the form, POST saves it.
@WebServlet({"/ProfileServlet", "/profile.html"})
public class ProfileServlet extends HttpServlet {

    private static final int MAX_NAME_LENGTH = 50;

    protected void doGet(HttpServletRequest req, HttpServletResponse resp)
            throws ServletException, IOException {

        HttpSession session = req.getSession(false);
        if (session == null || session.getAttribute("userId") == null) {
            resp.sendRedirect("login.html");
            return;
        }
        String name = (String) session.getAttribute("name");

        resp.setContentType("text/html");
        PrintWriter out = resp.getWriter();

        out.println(PageUtil.pageStart("Edit Profile", "profile", session));
        out.println(PageUtil.flashBanner(session));

        out.println("<section class='task-page-heading'><div>");
        out.println("<div class='page-label'>\u2726 YOUR ACCOUNT</div><h2>Edit Profile</h2>");
        out.println("<p>Change the name shown across the app.</p></div></section>");

        out.println("<section class='add-task-card'>");
        out.println("<div class='add-task-card-header'><div class='form-icon'>\u270E</div>");
        out.println("<div><h2>Profile Details</h2><p>Your display name appears in the top bar and on the dashboard.</p></div></div>");
        out.println("<form method='post' action='ProfileServlet'>");
        out.println("<div class='task-form-group'><label for='name'>Display Name</label>");
        out.println("<input type='text' id='name' name='name' maxlength='" + MAX_NAME_LENGTH + "' value='" + PageUtil.escape(name) + "'></div>");
        out.println("<div class='form-actions'>");
        out.println("<a href='dashboard.html' class='cancel-task-btn'>Cancel</a>");
        out.println("<button type='submit' class='save-task-btn'>Save Changes <span>\u2192</span></button>");
        out.println("</div></form></section>");

        out.println(PageUtil.pageEnd());
    }

    protected void doPost(HttpServletRequest req, HttpServletResponse resp)
            throws ServletException, IOException {

        HttpSession session = req.getSession(false);
        if (session == null || session.getAttribute("userId") == null) {
            resp.sendRedirect("login.html");
            return;
        }
        int userId = (int) session.getAttribute("userId");
        String current = (String) session.getAttribute("name");
        String newName = PageUtil.nz(req.getParameter("name")).trim();

        if (newName.isEmpty()) {
            PageUtil.setFlashError(session, "Your name cannot be empty.");
            resp.sendRedirect("profile.html");
            return;
        }
        if (newName.length() > MAX_NAME_LENGTH) {
            PageUtil.setFlashError(session, "Your name can be at most " + MAX_NAME_LENGTH + " characters.");
            resp.sendRedirect("profile.html");
            return;
        }
        if (newName.equals(current)) {
            PageUtil.setFlash(session, "No changes to save.");
            resp.sendRedirect("dashboard.html");
            return;
        }

        if (new UserDAO().updateName(userId, newName)) {
            session.setAttribute("name", newName); // the new name shows on every page straight away
            PageUtil.setFlash(session, "Profile updated.");
            PageUtil.logActivity(session, "Changed display name to \"" + newName + "\"");
        } else {
            PageUtil.setFlashError(session, "Could not update your profile. Please try again.");
            resp.sendRedirect("profile.html");
            return;
        }
        resp.sendRedirect("dashboard.html");
    }
}
