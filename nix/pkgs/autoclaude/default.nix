{
  lib,
  buildGoModule,
  fetchFromGitHub,
}:
buildGoModule {
  pname = "autoclaude";
  version = "unstable-2026-06-07";

  src = fetchFromGitHub {
    owner = "mvrozanti";
    repo = "autoclaude";
    rev = "d0c2fddc1f7cfce4c91ddf0d27096f9d400efa34";
    hash = "sha256-LtcT406G12jaE970eLx6BuOBMYeoiE660H2TMcm5ROY=";
  };

  vendorHash = "sha256-bq27PpkygOvE0HQpqWCbDRcNgYRP8pV+Q3RSNovCN58=";

  meta = {
    description = "Headless watcher (or TUI) that monitors tmux panes for Claude Code rate-limit pickers, selects 'Stop and wait', and sends 'continue' when the limit resets";
    homepage = "https://github.com/mvrozanti/autoclaude";
    license = lib.licenses.mit;
    mainProgram = "autoclaude";
    platforms = lib.platforms.unix;
  };
}
