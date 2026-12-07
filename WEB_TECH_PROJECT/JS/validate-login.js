function validateLogin() {

    let isValid = true;

    const email = document.getElementById("email").value.trim();
    const password = document.getElementById("password").value.trim();


    // Clear previous errors

    document.getElementById("emailError").textContent = "";
    document.getElementById("passwordError").textContent = "";


    // Email validation

    const emailPattern = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

    if (email === "") {

        document.getElementById("emailError").textContent =
            "Email is required.";

        isValid = false;

    } else if (!emailPattern.test(email)) {

        document.getElementById("emailError").textContent =
            "Enter a valid email address.";

        isValid = false;
    }


    // Password validation

    if (password === "") {

        document.getElementById("passwordError").textContent =
            "Password is required.";

        isValid = false;
    }


    // Phase 2: if everything checks out client-side, let the form actually
    // submit to LoginServlet (POST) instead of faking a redirect here.
    // Returning true allows the real form submission to go through.

    return isValid;
}
