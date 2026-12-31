{
  writeShellApplication,
  runCommand,
  llvmPackages,
  libbpf,
  linuxHeaders,
  bpftools,
  coreutils,
}:

let
  program =
    runCommand "port-guard.bpf.o"
      {
        nativeBuildInputs = [ llvmPackages.clang-unwrapped ];
      }
      "clang -target bpf -mcpu=v3 -O2 -g -Wall -Werror -Wno-missing-declarations -I${libbpf}/include -I${linuxHeaders}/include -c ${./guard.bpf.c} -o $out";
in
writeShellApplication {
  name = "port-guard";
  runtimeInputs = [
    bpftools
    coreutils
  ];
  runtimeEnv.GUARD = "${program}";
  text = builtins.readFile ./port-guard.sh;
}
