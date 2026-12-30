{ lib, pkgs, ... }:

let
  skillsDir = ../../../agent-skills;
  skills = lib.attrNames (
    lib.filterAttrs (_: type: type == "directory") (builtins.readDir skillsDir)
  );

  skillsTested = pkgs.runCommandLocal "agent-skills-tested" {
    nativeBuildInputs = [ (pkgs.python3.withPackages (ps: [ ps.pyyaml ])) ];
  } "python3 ${../../snippets/test_agent_skills.py} ${skillsDir} && touch $out";

  beware = pkgs.writers.writePython3Bin "beware" {
    flakeIgnore = [
      "E501"
      "W503"
      "W504"
    ];
  } (builtins.readFile ../../../agent-skills/beware/bin/beware);

  bewareTested = pkgs.runCommandLocal "beware-tested" {
    nativeBuildInputs = [
      pkgs.python3
      pkgs.git
    ];
  } "python3 ${../../snippets/test_beware.py} ${beware}/bin/beware && ln -s ${beware} $out";

  mkEntries =
    prefix:
    lib.listToAttrs (
      map (name: {
        name = "${prefix}/${name}";
        value.source = skillsDir + "/${name}";
      }) skills
    );
in
{
  home.file = mkEntries ".claude/skills" // mkEntries ".gemini/skills";

  # Makes the test a build input of the home generation, so a skill with
  # a broken header cannot be switched to.
  home.extraBuilderCommands = "test -e ${skillsTested}";

  home.packages = [
    bewareTested
    (pkgs.writers.writePython3Bin "hallucinate-db" {
      flakeIgnore = [
        "E501" # long docstrings / explanation lines
        "E231" # compact f-strings: r.get('ts','?')
      ];
    } (builtins.readFile ../../../agent-skills/hallucinate/bin/hallucinate-db))
  ];
}
