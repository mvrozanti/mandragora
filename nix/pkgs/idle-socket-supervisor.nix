{ pkgs }:

let
  bin = pkgs.writers.writePython3Bin "idle-socket-supervisor" {
    libraries = [ ];
    doCheck = false;
  } (builtins.readFile ../../.local/bin/idle-socket-supervisor.py);

  tests =
    pkgs.runCommand "idle-socket-supervisor-tests"
      {
        nativeBuildInputs = [ pkgs.python3 ];
      }
      "python3 ${../snippets/test_idle_socket_supervisor.py} supervisor ${bin}/bin/idle-socket-supervisor && touch $out";
in
pkgs.symlinkJoin {
  name = "idle-socket-supervisor";
  paths = [ bin ];
  postBuild = "test -e ${tests}";
  passthru = { inherit tests; };
}
