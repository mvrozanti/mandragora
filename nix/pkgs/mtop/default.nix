{
  writers,
  runCommand,
  symlinkJoin,
  python3,
}:

let
  bin = writers.writePython3Bin "mtop" {
    flakeIgnore = [
      "E501"
      "W503"
    ];
  } (builtins.readFile ./mtop.py);

  tests = runCommand "mtop-tests" {
    src = ./.;
    nativeBuildInputs = [ python3 ];
  } "python3 $src/test_mtop.py && touch $out";
in
symlinkJoin {
  name = "mtop";
  paths = [ bin ];
  postBuild = "test -e ${tests}";
  passthru = {
    inherit tests;
    unwrapped = bin;
  };
}
