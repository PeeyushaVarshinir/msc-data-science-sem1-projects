# Phase 2 – Task App (Client–Server Data Flow)

Built with plain javac (no Maven), matching a VS Code + Tomcat workflow.

## 1. Folder structure (what you have)

```
taskapp/
  schema.sql
  src/main/java/com/taskapp/
    util/DBUtil.java
    model/User.java, Task.java
    dao/UserDAO.java, TaskDAO.java
    servlet/RegisterServlet.java, LoginServlet.java, AddTaskServlet.java,
            EditTaskServlet.java, DeleteTaskServlet.java, ViewTaskServlet.java
  src/main/webapp/
    register.html, login.html, add_task.html
    WEB-INF/web.xml
    WEB-INF/lib/        <- put mysql-connector-j jar here
    WEB-INF/classes/    <- compiled .class files go here
```

## 2. One-time setup

**a) Create the database**
```
mysql -u root -p < schema.sql
```

**b) Edit DB credentials**
Open `DBUtil.java` and set your MySQL username/password (default guesses `root` / `yourpassword`).

**c) Get the MySQL JDBC driver**
Download `mysql-connector-j-<version>.jar` from https://dev.mysql.com/downloads/connector/j/
Put it in `src/main/webapp/WEB-INF/lib/`.

## 3. IMPORTANT: check your Tomcat version first

I wrote the servlets using `jakarta.servlet.*` imports, which is correct for **Tomcat 8.5 / 9** (the common versions in college labs).

If you're on **Tomcat 10 or 11**, the servlet API package was renamed to `jakarta.servlet.*`. Run this to switch:
```bash
cd src/main/java
find . -name "*.java" -exec sed -i 's/javax\.servlet/jakarta.servlet/g' {} +
```
Check your Tomcat's `lib/` folder — if you see `servlet-api.jar` it's javax (Tomcat ≤9); if you see `jakarta.servlet-api-*.jar` it's Tomcat 10+.

## 4. Compile (from the `taskapp` folder)

Replace `TOMCAT_HOME` with your actual Tomcat install path.

```bash
mkdir -p src/main/webapp/WEB-INF/classes

javac -cp "TOMCAT_HOME/lib/servlet-api.jar:src/main/webapp/WEB-INF/lib/*" \
  -d src/main/webapp/WEB-INF/classes \
  $(find src/main/java -name "*.java")
```

On Windows (cmd), use `;` instead of `:` in the classpath, and use PowerShell/WSL for the `find` command, or just list the files individually.

## 5. Deploy to Tomcat

Copy the whole `webapp` folder into Tomcat as your app:

```bash
cp -r src/main/webapp TOMCAT_HOME/webapps/taskapp
```

Start Tomcat, then visit:
```
http://localhost:8080/taskapp/login.html
```

## 6. Flow to test

1. `register.html` → POST to `RegisterServlet` → creates a user row
2. `login.html` → POST to `LoginServlet` → creates a session, redirects (GET) to `ViewTaskServlet`
3. `ViewTaskServlet` (GET) → dynamically generates the dashboard table from the DB
4. `add_task.html` → POST to `AddTaskServlet` → inserts a task, redirects back to dashboard
5. "Edit" link → `EditTaskServlet` (GET) → dynamically pre-fills a form from the DB → submitting it POSTs to `EditTaskServlet` again → updates
6. "Delete" link → `DeleteTaskServlet` (GET) → deletes, redirects back to dashboard

This maps directly onto your CLO2 syllabus points: GET/POST forms, Servlet processing, dynamic response generation, JDBC + MySQL, deployed on Tomcat.

## Known simplifications (mention these if your evaluator asks, or harden them if you have time)
- Passwords are stored in plain text — fine for a college assignment, but you could mention `MessageDigest`/BCrypt hashing as a future improvement.
- No CSRF protection / input sanitization beyond basic null checks.
- `ViewTaskServlet` builds HTML with string concatenation for simplicity — a JSP would be the "proper" MVC way if your course expects that later.
