package com.taskapp.dao;

import com.taskapp.model.Task;
import com.taskapp.util.DBUtil;

import java.sql.*;
import java.util.ArrayList;
import java.util.List;

public class TaskDAO {

    public boolean addTask(Task t) {
        String sql = "INSERT INTO tasks (user_id, title, subject, priority, deadline, status) VALUES (?, ?, ?, ?, ?, 'Pending')";
        try (Connection con = DBUtil.getConnection();
             PreparedStatement ps = con.prepareStatement(sql)) {
            ps.setInt(1, t.getUserId());
            ps.setString(2, t.getTitle());
            ps.setString(3, t.getSubject());
            ps.setString(4, t.getPriority());
            ps.setDate(5, t.getDeadline());
            return ps.executeUpdate() == 1;
        } catch (SQLException e) {
            e.printStackTrace();
            return false;
        }
    }

    public boolean updateTask(Task t) {
        String sql = "UPDATE tasks SET title=?, subject=?, priority=?, deadline=?, status=? WHERE id=? AND user_id=?";
        try (Connection con = DBUtil.getConnection();
             PreparedStatement ps = con.prepareStatement(sql)) {
            ps.setString(1, t.getTitle());
            ps.setString(2, t.getSubject());
            ps.setString(3, t.getPriority());
            ps.setDate(4, t.getDeadline());
            ps.setString(5, t.getStatus());
            ps.setInt(6, t.getId());
            ps.setInt(7, t.getUserId());
            return ps.executeUpdate() == 1;
        } catch (SQLException e) {
            e.printStackTrace();
            return false;
        }
    }

    public boolean deleteTask(int taskId, int userId) {
        String sql = "DELETE FROM tasks WHERE id=? AND user_id=?";
        try (Connection con = DBUtil.getConnection();
             PreparedStatement ps = con.prepareStatement(sql)) {
            ps.setInt(1, taskId);
            ps.setInt(2, userId);
            return ps.executeUpdate() == 1;
        } catch (SQLException e) {
            e.printStackTrace();
            return false;
        }
    }

    public Task getTaskById(int taskId, int userId) {
        String sql = "SELECT * FROM tasks WHERE id=? AND user_id=?";
        try (Connection con = DBUtil.getConnection();
             PreparedStatement ps = con.prepareStatement(sql)) {
            ps.setInt(1, taskId);
            ps.setInt(2, userId);
            try (ResultSet rs = ps.executeQuery()) {
                if (rs.next()) return mapRow(rs);
            }
        } catch (SQLException e) {
            e.printStackTrace();
        }
        return null;
    }

    public List<Task> getTasksForUser(int userId) {
        List<Task> list = new ArrayList<>();
        String sql = "SELECT * FROM tasks WHERE user_id=? ORDER BY deadline ASC";
        try (Connection con = DBUtil.getConnection();
             PreparedStatement ps = con.prepareStatement(sql)) {
            ps.setInt(1, userId);
            try (ResultSet rs = ps.executeQuery()) {
                while (rs.next()) list.add(mapRow(rs));
            }
        } catch (SQLException e) {
            e.printStackTrace();
        }
        return list;
    }

    // Returns [total, pending, completed, highPriority] for the dashboard stat cards
    public int[] getStats(int userId) {
        int total = 0, pending = 0, completed = 0, highPriority = 0;
        String sql = "SELECT status, priority FROM tasks WHERE user_id=?";
        try (Connection con = DBUtil.getConnection();
             PreparedStatement ps = con.prepareStatement(sql)) {
            ps.setInt(1, userId);
            try (ResultSet rs = ps.executeQuery()) {
                while (rs.next()) {
                    total++;
                    String status = rs.getString("status");
                    String priority = rs.getString("priority");
                    if ("Completed".equalsIgnoreCase(status)) completed++;
                    else pending++;
                    if ("High".equalsIgnoreCase(priority)) highPriority++;
                }
            }
        } catch (SQLException e) {
            e.printStackTrace();
        }
        return new int[]{total, pending, completed, highPriority};
    }

    private Task mapRow(ResultSet rs) throws SQLException {
        return new Task(
                rs.getInt("id"),
                rs.getInt("user_id"),
                rs.getString("title"),
                rs.getString("subject"),
                rs.getString("priority"),
                rs.getDate("deadline"),
                rs.getString("status")
        );
    }
}
