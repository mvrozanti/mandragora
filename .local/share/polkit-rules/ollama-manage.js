polkit.addRule(function(action, subject) {
    // Exact names only. systemd asks about the name of a transient unit too, so
    // a prefix would let any program of m's run a unit of its own as root.
    var units = @OLLAMA_UNITS@;
    var verbs = ["start", "stop", "restart"];
    if (action.id == "org.freedesktop.systemd1.manage-units" &&
        subject.user == "m" &&
        subject.local &&
        subject.active &&
        units.indexOf(action.lookup("unit")) != -1 &&
        verbs.indexOf(action.lookup("verb")) != -1) {
        return polkit.Result.YES;
    }
});
