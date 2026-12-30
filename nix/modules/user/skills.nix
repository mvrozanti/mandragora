{ lib, pkgs, ... }:

let
  crossAgentSkills = [
    {
      n = "handoff";
      s = ../../../agent-skills/handoff;
    }
    {
      n = "pickup";
      s = ../../../agent-skills/pickup;
    }
    {
      n = "gpu-lock";
      s = ../../../agent-skills/gpu-lock;
    }
    {
      n = "hotkeys";
      s = ../../../agent-skills/hotkeys;
    }
    {
      n = "clarify";
      s = ../../../agent-skills/clarify;
    }
    {
      n = "elicit-ui";
      s = ../../../agent-skills/elicit-ui;
    }
    {
      n = "elicit";
      s = ../../../agent-skills/elicit;
    }
    {
      n = "disk-keeper";
      s = ../../../agent-skills/disk-keeper;
    }
    {
      n = "approach-review";
      s = ../../../agent-skills/approach-review;
    }
    {
      n = "chat";
      s = ../../../agent-skills/chat;
    }
    {
      n = "hallucinate";
      s = ../../../agent-skills/hallucinate;
    }
    {
      n = "devil";
      s = ../../../agent-skills/devil;
    }
    {
      n = "sanity";
      s = ../../../agent-skills/sanity;
    }
    {
      n = "beware";
      s = ../../../agent-skills/beware;
    }
    {
      n = "vaccinate";
      s = ../../../agent-skills/vaccinate;
    }
  ];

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
    prefix: skills:
    lib.listToAttrs (
      map (e: {
        name = "${prefix}/${e.n}";
        value = {
          source = e.s;
        };
      }) skills
    );
in
{
  home.file =
    mkEntries ".claude/skills" crossAgentSkills // mkEntries ".gemini/skills" crossAgentSkills;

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
