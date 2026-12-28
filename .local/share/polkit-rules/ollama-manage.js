polkit.addRule(function(action, subject) {
    if (action.id == "org.freedesktop.systemd1.manage-units" &&
        subject.user == "m" &&
        subject.local &&
        subject.active) {
        var unit = action.lookup("unit");
        if (unit == "ollama.service" || unit.indexOf("ollama-pull-") == 0) {
            return polkit.Result.YES;
        }
    }
});
