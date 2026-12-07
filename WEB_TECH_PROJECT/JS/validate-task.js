function validateTask() {
    let isValid = true;

    const title = document.getElementById("title").value.trim();
    const subject = document.getElementById("subject").value.trim();
    const priority = document.getElementById("priority").value;
    const deadline = document.getElementById("deadline").value;

    document.getElementById("titleError").textContent = "";
    document.getElementById("subjectError").textContent = "";
    document.getElementById("priorityError").textContent = "";
    document.getElementById("deadlineError").textContent = "";

    if (title === "") {
        document.getElementById("titleError").textContent = "Task title is required.";
        isValid = false;
    }

    if (subject === "") {
        document.getElementById("subjectError").textContent = "Subject is required.";
        isValid = false;
    }

    if (priority === "") {
        document.getElementById("priorityError").textContent = "Please select a priority.";
        isValid = false;
    }

    if (deadline === "") {
        document.getElementById("deadlineError").textContent = "Deadline is required.";
        isValid = false;
    }

    // Phase 2: if everything checks out client-side, let the form actually
    // submit to AddTaskServlet (POST) instead of alert() + manual redirect.

    return isValid;
}
