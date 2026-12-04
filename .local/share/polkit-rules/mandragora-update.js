polkit.addRule(function(action, subject) {
    if (action.id == "org.freedesktop.systemd1.manage-units" &&
        subject.user == "m" &&
        subject.local &&
        subject.active &&
        action.lookup("unit") == "mandragora-update-probe.service") {
        return polkit.Result.YES;
    }
});
