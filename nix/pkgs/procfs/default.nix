{ python3, runCommand }:

python3.pkgs.toPythonModule (
  runCommand "procfs" { } "install -Dm444 ${./procfs.py} $out/${python3.sitePackages}/procfs.py"
)
