// Auto-logout after a period of inactivity.
// To test quickly, change IDLE_LIMIT_SECONDS to something small (e.g. 15).
(function () {
    var IDLE_LIMIT_SECONDS = 120;   // 2 minutes of no activity
    var timer = null;
    var expired = false;

    function expire() {
        expired = true;
        var overlay = document.createElement('div');
        overlay.style.cssText = 'position:fixed;top:0;left:0;right:0;bottom:0;z-index:9999;display:flex;'
            + 'align-items:center;justify-content:center;background:rgba(20,16,36,0.78);font-family:Inter,Arial,sans-serif;';
        overlay.innerHTML = '<div style="background:#ffffff;border-radius:16px;padding:32px 36px;max-width:380px;'
            + 'text-align:center;box-shadow:0 20px 60px rgba(0,0,0,0.3);">'
            + '<div style="font-size:32px;margin-bottom:10px;">\u23F1\uFE0F</div>'
            + '<h2 style="margin:0 0 8px;color:#29233d;font-size:20px;">Session expired</h2>'
            + '<p style="margin:0;color:#777181;font-size:13px;line-height:1.6;">'
            + 'You were inactive for a while, so you have been logged out for security. '
            + 'Redirecting to the login page...</p></div>';
        document.body.appendChild(overlay);
        setTimeout(function () { window.location.href = 'LogoutServlet?reason=timeout'; }, 2500);
    }

    function reset() {
        if (expired) return;
        clearTimeout(timer);
        timer = setTimeout(expire, IDLE_LIMIT_SECONDS * 1000);
    }

    ['mousemove', 'mousedown', 'keydown', 'scroll', 'touchstart', 'click'].forEach(function (ev) {
        document.addEventListener(ev, reset, true);
    });
    reset();
})();