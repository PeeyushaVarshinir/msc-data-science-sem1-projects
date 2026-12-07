package com.taskapp.model;

import java.sql.Date;

public class Task {
    private int id;
    private int userId;
    private String title;
    private String subject;
    private String priority;
    private Date deadline;
    private String status;

    public Task() {}

    public Task(int id, int userId, String title, String subject, String priority, Date deadline, String status) {
        this.id = id;
        this.userId = userId;
        this.title = title;
        this.subject = subject;
        this.priority = priority;
        this.deadline = deadline;
        this.status = status;
    }

    public int getId() { return id; }
    public void setId(int id) { this.id = id; }

    public int getUserId() { return userId; }
    public void setUserId(int userId) { this.userId = userId; }

    public String getTitle() { return title; }
    public void setTitle(String title) { this.title = title; }

    public String getSubject() { return subject; }
    public void setSubject(String subject) { this.subject = subject; }

    public String getPriority() { return priority; }
    public void setPriority(String priority) { this.priority = priority; }

    public Date getDeadline() { return deadline; }
    public void setDeadline(Date deadline) { this.deadline = deadline; }

    public String getStatus() { return status; }
    public void setStatus(String status) { this.status = status; }
}
