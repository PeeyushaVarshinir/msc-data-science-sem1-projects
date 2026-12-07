package com.taskapp.util;

import com.taskapp.dao.TaskDAO;
import com.taskapp.model.Task;

import jakarta.servlet.http.HttpSession;
import java.sql.Date;
import java.time.LocalDate;
import java.time.LocalTime;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/**
 * Phase 3 helper: session-based state (flash messages + recent activity),
 * data formatting, and the shared page shell (header + sidebar + footer)
 * so every servlet-rendered page looks the same and is edited in ONE place.
 */
public class PageUtil {

    private static final DateTimeFormatter DATE_FMT = DateTimeFormatter.ofPattern("dd MMM yyyy", Locale.ENGLISH);
    private static final DateTimeFormatter TIME_FMT = DateTimeFormatter.ofPattern("hh:mm a", Locale.ENGLISH);
    private static final int MAX_ACTIVITY = 5;

    // ------------------------------------------------------------------
    // 1) FLASH MESSAGES - stored in the session, shown ONCE, then removed
    // ------------------------------------------------------------------

    public static void setFlash(HttpSession session, String message) {
        session.setAttribute("flash", message);
        session.setAttribute("flashType", "success");
    }

    public static void setFlashError(HttpSession session, String message) {
        session.setAttribute("flash", message);
        session.setAttribute("flashType", "error");
    }

    /** Returns the banner HTML (or "" if none) and removes the message from the session. */
    public static String flashBanner(HttpSession session) {
        String msg = (String) session.getAttribute("flash");
        if (msg == null) return "";
        String type = (String) session.getAttribute("flashType");
        session.removeAttribute("flash");
        session.removeAttribute("flashType");

        boolean error = "error".equals(type);
        String bg = error ? "#ffeded" : "#e9f8ef";
        String fg = error ? "#c04848" : "#2f7d52";
        String border = error ? "#f3c9c9" : "#bde4cb";
        String icon = error ? "\u26A0\uFE0F " : "\u2713 ";

        return "<div style='margin-bottom:18px;padding:12px 16px;border-radius:10px;background:" + bg
                + ";color:" + fg + ";border:1px solid " + border + ";font-size:13px;font-weight:600;'>"
                + icon + escape(msg) + "</div>";
    }

    // ------------------------------------------------------------------
    // 2) RECENT ACTIVITY - an in-memory list kept inside the session
    // ------------------------------------------------------------------

    @SuppressWarnings("unchecked")
    public static void logActivity(HttpSession session, String text) {
        List<String> list = (List<String>) session.getAttribute("activity");
        if (list == null) list = new ArrayList<>();
        list.add(0, LocalTime.now().format(TIME_FMT) + " \u00B7 " + text);
        while (list.size() > MAX_ACTIVITY) list.remove(list.size() - 1);
        session.setAttribute("activity", list);
    }

    @SuppressWarnings("unchecked")
    public static List<String> getActivity(HttpSession session) {
        List<String> list = (List<String>) session.getAttribute("activity");
        return list == null ? new ArrayList<>() : list;
    }

    // ------------------------------------------------------------------
    // 3) FORMATTING HELPERS
    // ------------------------------------------------------------------

    public static String formatDate(Date d) {
        return d == null ? "\u2014" : d.toLocalDate().format(DATE_FMT);
    }

    public static boolean isOverdue(Task t) {
        return t.getDeadline() != null
                && !"Completed".equalsIgnoreCase(t.getStatus())
                && t.getDeadline().toLocalDate().isBefore(LocalDate.now());
    }

    /** null-safe string */
    public static String nz(String s) {
        return s == null ? "" : s;
    }

    public static String escape(String s) {
        return s == null ? "" : s.replace("&", "&amp;").replace("<", "&lt;")
                .replace(">", "&gt;").replace("'", "&#39;");
    }

    public static String initials(String name) {
        if (name == null || name.trim().isEmpty()) return "?";
        String[] parts = name.trim().split("\\s+");
        String result = parts[0].substring(0, 1).toUpperCase();
        if (parts.length > 1) result += parts[1].substring(0, 1).toUpperCase();
        return result;
    }

    // ------------------------------------------------------------------
    // 4) SHARED PAGE SHELL (header with bell + profile menu, sidebar, footer)
    //    active = "dashboard" | "tasks" | "insights" | "add" | anything else
    // ------------------------------------------------------------------

    private static final String HEADER_CSS =
        "<style>"
      + ".hm-wrap{position:relative;display:flex;align-items:center}"
      + ".hm-badge{position:absolute;top:-6px;right:-6px;min-width:17px;height:17px;padding:0 4px;border-radius:9px;background:#d45b5b;color:#fff;font-size:10px;font-weight:700;display:flex;align-items:center;justify-content:center;box-sizing:border-box;pointer-events:none}"
      + ".hm-dropdown{display:none;position:absolute;top:calc(100% + 12px);right:0;min-width:200px;background:#fff;border:1px solid #ece9f2;border-radius:12px;box-shadow:0 14px 40px rgba(38,29,67,.16);z-index:300;overflow:hidden;color:#29233d}"
      + ".hm-dropdown.open{display:block}"
      + ".hm-bell{width:320px}"
      + ".hm-menu-link{display:flex;align-items:center;gap:10px;padding:12px 16px;font-size:13px;font-weight:500;color:#403b4d;text-decoration:none}"
      + ".hm-menu-link:hover{background:#f5f3f8}"
      + ".hm-menu-link+.hm-menu-link{border-top:1px solid #f0edf4}"
      + ".hm-menu-link.danger:hover{background:#fff0f0;color:#c04848}"
      + ".hm-head{padding:14px 16px;font-size:13px;font-weight:700;border-bottom:1px solid #f0edf4}"
      + ".hm-item{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:12px 16px;text-decoration:none;color:inherit;border-bottom:1px solid #f0edf4}"
      + ".hm-item:hover{background:#f8f6fc}"
      + ".hm-item strong{display:block;font-size:12px;color:#29233d}"
      + ".hm-item small{font-size:10px;color:#9a95a5}"
      + ".hm-pill{padding:4px 9px;border-radius:20px;font-size:10px;font-weight:700;white-space:nowrap;background:#ffeded;color:#d45b5b}"
      + ".hm-pill.soon{background:#fff3df;color:#c58727}"
      + ".hm-empty{padding:22px 16px;text-align:center;font-size:12px;color:#9a95a5}"
      + ".hm-foot{display:block;padding:12px 16px;text-align:center;font-size:12px;font-weight:700;color:#7254d6;text-decoration:none}"
      + ".hm-chev{font-size:10px;opacity:.6;margin-left:2px}"
      + ".profile{cursor:pointer;user-select:none}"
      + ".pro-dashboard.dark-mode .hm-dropdown{background:#1b1826;border-color:#2b2639;color:#eeeaf5}"
      + ".pro-dashboard.dark-mode .hm-menu-link{color:#d6d1df}"
      + ".pro-dashboard.dark-mode .hm-menu-link:hover,.pro-dashboard.dark-mode .hm-item:hover{background:#211d2d}"
      + ".pro-dashboard.dark-mode .hm-menu-link+.hm-menu-link,.pro-dashboard.dark-mode .hm-head,.pro-dashboard.dark-mode .hm-item{border-color:#2b2639}"
      + ".pro-dashboard.dark-mode .hm-item strong{color:#eeeaf5}"
      + "</style>";

    private static final String HEADER_JS =
        "<script>(function(){"
      + "var pairs=[['bellBtn','bellMenu'],['profileBtn','profileMenu']];"
      + "function closeAll(except){pairs.forEach(function(p){var m=document.getElementById(p[1]);if(m&&m!==except)m.classList.remove('open');});}"
      + "pairs.forEach(function(p){var b=document.getElementById(p[0]),m=document.getElementById(p[1]);if(!b||!m)return;"
      + "b.addEventListener('click',function(e){e.stopPropagation();closeAll(m);m.classList.toggle('open');});"
      + "b.addEventListener('keydown',function(e){if(e.key==='Enter'||e.key===' '){e.preventDefault();b.click();}});"
      + "m.addEventListener('click',function(e){e.stopPropagation();});});"
      + "document.addEventListener('click',function(){closeAll(null);});"
      + "document.addEventListener('keydown',function(e){if(e.key==='Escape')closeAll(null);});"
      + "})();</script>";

    /** Pending tasks that are overdue, due today or due tomorrow (soonest first). */
    public static List<Task> urgentTasks(HttpSession session) {
        List<Task> urgent = new ArrayList<>();
        Object uid = session.getAttribute("userId");
        if (uid == null) return urgent;
        LocalDate today = LocalDate.now();
        for (Task t : new TaskDAO().getTasksForUser((int) uid)) {
            if (t.getDeadline() == null || "Completed".equalsIgnoreCase(t.getStatus())) continue;
            long diff = t.getDeadline().toLocalDate().toEpochDay() - today.toEpochDay();
            if (diff <= 1) urgent.add(t);
        }
        return urgent;
    }

    private static String bellMenu(List<Task> urgent) {
        LocalDate today = LocalDate.now();
        StringBuilder sb = new StringBuilder();
        sb.append("<div class='hm-dropdown hm-bell' id='bellMenu'>");
        sb.append("<div class='hm-head'>Notifications</div>");
        if (urgent.isEmpty()) {
            sb.append("<div class='hm-empty'>You're all caught up. No urgent deadlines.</div>");
        } else {
            int shown = 0;
            for (Task t : urgent) {
                if (shown++ == 5) break;
                long diff = t.getDeadline().toLocalDate().toEpochDay() - today.toEpochDay();
                String label = diff < 0 ? "Overdue" : diff == 0 ? "Due today" : "Due tomorrow";
                sb.append("<a class='hm-item' href='task-list.html'><div><strong>").append(escape(t.getTitle()))
                  .append("</strong><small>").append(escape(t.getSubject())).append("</small></div>")
                  .append("<span class='hm-pill").append(diff == 1 ? " soon" : "").append("'>").append(label).append("</span></a>");
            }
            if (urgent.size() > 5) {
                sb.append("<div class='hm-empty' style='padding:10px 16px;'>+ ").append(urgent.size() - 5).append(" more</div>");
            }
            sb.append("<a class='hm-foot' href='task-list.html'>View all tasks</a>");
        }
        sb.append("</div>");
        return sb.toString();
    }

    public static String pageStart(String title, String active, HttpSession session) {
        String name = (String) session.getAttribute("name");
        List<Task> urgent = urgentTasks(session);
        String badge = urgent.isEmpty() ? "" : "<span class='hm-badge'>" + (urgent.size() > 9 ? "9+" : String.valueOf(urgent.size())) + "</span>";

        String bodyClass = "tasks".equals(active) ? "pro-dashboard task-list-page" : "pro-dashboard";
        StringBuilder sb = new StringBuilder();
        sb.append("<!DOCTYPE html><html lang='en'><head><meta charset='UTF-8'>");
        sb.append("<meta name='viewport' content='width=device-width, initial-scale=1.0'>");
        sb.append("<title>Procrastinot - ").append(escape(title)).append("</title>");
        sb.append("<link rel='stylesheet' href='CSS/style.css'>").append(HEADER_CSS).append("</head>");
        sb.append("<body class='").append(bodyClass).append("'>");

        sb.append("<header class='dashboard-header'>");
        sb.append("<a href='dashboard.html' class='dashboard-logo'><div class='dashboard-logo-icon'>P</div><span>Procrastinot</span></a>");
        sb.append("<div class='header-actions'>");

        // notification bell
        sb.append("<div class='hm-wrap'>");
        sb.append("<button class='icon-button' type='button' id='bellBtn' title='Notifications' aria-label='Notifications'>\uD83D\uDD14</button>");
        sb.append(badge).append(bellMenu(urgent)).append("</div>");

        sb.append("<button id='themeToggle' class='theme-toggle' type='button' title='Toggle theme'>\uD83C\uDF19</button>");

        // profile menu
        sb.append("<div class='hm-wrap'>");
        sb.append("<div class='profile' id='profileBtn' role='button' tabindex='0' aria-label='Account menu'>");
        sb.append("<div class='profile-avatar'>").append(escape(initials(name))).append("</div>");
        sb.append("<div class='profile-info'><strong>").append(escape(name)).append("</strong></div>");
        sb.append("<span class='hm-chev'>\u25BE</span></div>");
        sb.append("<div class='hm-dropdown' id='profileMenu'>");
        sb.append("<a class='hm-menu-link' href='profile.html'><span>\u270E</span>Edit Profile</a>");
        sb.append("<a class='hm-menu-link danger' href='LogoutServlet'><span>\u21AA</span>Logout</a>");
        sb.append("</div></div>");

        sb.append("</div></header>");

        sb.append("<aside class='dashboard-sidebar'><div class='sidebar-label'>MENU</div><nav>");
        sb.append(navLink("dashboard.html", "\u25A3", "Dashboard", "dashboard".equals(active)));
        sb.append(navLink("task-list.html", "\u2713", "My Tasks", "tasks".equals(active)));
        sb.append(navLink("insights.html", "\u2197", "Insights", "insights".equals(active)));
        sb.append(navLink("add-task.html", "\uFF0B", "Add Task", "add".equals(active)));
        sb.append("</nav><div class='sidebar-bottom'>");
        sb.append("<a href='LogoutServlet' class='sidebar-link logout-link'><span>\u21AA</span>Logout</a>");
        sb.append("</div></aside>");

        sb.append("<main class='dashboard-main'>");
        return sb.toString();
    }

    private static String navLink(String href, String icon, String label, boolean active) {
        return "<a href='" + href + "' class='sidebar-link" + (active ? " active" : "") + "'><span>"
                + icon + "</span>" + label + "</a>";
    }

    /** Closes the page. Extra scripts load first, then the shared scripts. */
    public static String pageEnd(String... extraScripts) {
        StringBuilder sb = new StringBuilder();
        sb.append("</main>");
        sb.append("<footer class='dashboard-footer'>&copy; 2026 Procrastinot <span>\u2022</span> Plan less. Procrastinate less. Progress more.</footer>");
        for (String s : extraScripts) sb.append("<script src='").append(s).append("'></script>");
        sb.append("<script src='JS/idle-timeout.js'></script>");
        sb.append("<script src='script.js'></script>");
        sb.append(HEADER_JS);
        sb.append("</body></html>");
        return sb.toString();
    }
}
