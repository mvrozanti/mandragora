_:

{
  i18n.inputMethod = {
    enable = true;
    type = "fcitx5";
    fcitx5 = {
      waylandFrontend = true;
      addons = [ ];
      settings = {
        globalOptions = {
          Hotkey = {
            TriggerKeys = "";
            EnumerateForwardKeys = "";
            EnumerateBackwardKeys = "";
          };
          Behavior = {
            ShareInputState = "All";
            ShowInputMethodInformation = "False";
            PreloadInputMethod = "True";
          };
        };
        inputMethod = {
          # Completion toggle key fix
          GroupOrder."0" = "Default";
          "Groups/0" = {
            Name = "Default";
            "Default Layout" = "us-intl";
            DefaultIM = "keyboard-us-intl";
          };
          "Groups/0/Items/0" = {
            Name = "keyboard-us-intl";
            Layout = "";
          };
        };
        # The Keyboard engine's word-completion hotkeys (Ctrl+Alt+H and Ctrl+Alt+J)
        # hijack those chords globally, which clashes with vicinae navigation and
        # with kitty's own ctrl+alt+j/k. The old `spell` "Completion Toggle Key"
        # entry was inert — the real keys live in the Keyboard addon.
        addons.keyboard = {
          globalSection = {
            "Hint Trigger" = "";
            "One Time Hint Trigger" = "";
          };
        };
      };
    };
  };
}
