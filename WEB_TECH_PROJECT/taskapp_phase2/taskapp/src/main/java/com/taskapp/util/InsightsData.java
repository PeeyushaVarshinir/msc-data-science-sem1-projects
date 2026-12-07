package com.taskapp.util;

import com.taskapp.model.Task;

import java.time.LocalDate;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * Phase 4: all the aggregation (counts, percentages, averages, grouping) in ONE place.
 * The Insights page and the downloadable report both use this class, so their numbers always match.
 */
public class InsightsData {

    public static class SubjectRow {
        public final String name;
        public final int tasks;
        public final long completed;
        public final int share; // percentage of all tasks

        SubjectRow(String name, int tasks, long completed, int share) {
            this.name = name;
            this.tasks = tasks;
            this.completed = completed;
            this.share = share;
        }

        public long pending() { return tasks - completed; }
    }

    public final int total, pending, completed, completionRate, subjectCount;
    public final long overdue, dueSoon, high, medium, low;
    public final double avgDays;        // NaN when no pending task has a deadline
    public final double avgPerSubject;
    public final List<SubjectRow> subjects;

    private InsightsData(int total, int pending, int completed, int completionRate, long overdue, long dueSoon,
                         double avgDays, long high, long medium, long low, List<SubjectRow> subjects) {
        this.total = total;
        this.pending = pending;
        this.completed = completed;
        this.completionRate = completionRate;
        this.overdue = overdue;
        this.dueSoon = dueSoon;
        this.avgDays = avgDays;
        this.high = high;
        this.medium = medium;
        this.low = low;
        this.subjects = subjects;
        this.subjectCount = subjects.size();
        this.avgPerSubject = subjects.isEmpty() ? 0.0 : total / (double) subjects.size();
    }

    public static InsightsData from(List<Task> all, LocalDate today) {
        int total = all.size();

        // ---- counting ----
        List<Task> pendingTasks = new ArrayList<>();
        long high = 0, medium = 0, low = 0;
        for (Task t : all) {
            if (!"Completed".equalsIgnoreCase(t.getStatus())) pendingTasks.add(t);
            String p = PageUtil.nz(t.getPriority());
            if ("High".equalsIgnoreCase(p)) high++;
            else if ("Medium".equalsIgnoreCase(p)) medium++;
            else if ("Low".equalsIgnoreCase(p)) low++;
        }
        int pending = pendingTasks.size();
        int completed = total - pending;
        int rate = total == 0 ? 0 : (int) Math.round(completed * 100.0 / total);

        // ---- days left: only pending tasks that have a deadline ----
        long overdue = 0, dueSoon = 0, sum = 0, counted = 0;
        for (Task t : pendingTasks) {
            if (t.getDeadline() == null) continue;
            long days = t.getDeadline().toLocalDate().toEpochDay() - today.toEpochDay();
            sum += days;
            counted++;
            if (days < 0) overdue++;
            if (days >= 0 && days <= 7) dueSoon++;
        }
        double avgDays = counted == 0 ? Double.NaN : sum / (double) counted;

        // ---- grouping by subject (not case-sensitive) ----
        Map<String, List<Task>> bySubject = new LinkedHashMap<>();
        for (Task t : all) {
            String s = PageUtil.nz(t.getSubject()).trim();
            if (s.isEmpty()) s = "(none)";
            bySubject.computeIfAbsent(s.toLowerCase(Locale.ENGLISH), k -> new ArrayList<>()).add(t);
        }
        List<SubjectRow> rows = new ArrayList<>();
        for (List<Task> g : bySubject.values()) {
            String shown = PageUtil.nz(g.get(0).getSubject()).trim();
            if (shown.isEmpty()) shown = "(none)";
            long done = g.stream().filter(t -> "Completed".equalsIgnoreCase(t.getStatus())).count();
            rows.add(new SubjectRow(shown, g.size(), done, (int) Math.round(g.size() * 100.0 / total)));
        }
        // most tasks first, then alphabetical
        rows.sort((a, b) -> a.tasks != b.tasks ? Integer.compare(b.tasks, a.tasks) : a.name.compareToIgnoreCase(b.name));

        return new InsightsData(total, pending, completed, rate, overdue, dueSoon, avgDays, high, medium, low, rows);
    }

    public boolean hasAvgDays() { return !Double.isNaN(avgDays); }

    public String avgDaysText() {
        return hasAvgDays() ? String.format(Locale.ENGLISH, "%.1f", avgDays) : "\u2014";
    }

    public String avgPerSubjectText() {
        return String.format(Locale.ENGLISH, "%.1f", avgPerSubject);
    }

    public int pct(long count) {
        return total == 0 ? 0 : (int) Math.round(count * 100.0 / total);
    }
}
