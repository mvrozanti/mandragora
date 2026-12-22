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
      n = "nrp";
      s = ../../../agent-skills/nrp;
    }
    {
      n = "nb-vault-sync";
      s = ../../../agent-skills/nb-vault-sync;
    }
    {
      n = "confused";
      s = ../../../agent-skills/confused;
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
      n = "minify";
      s = ../../../agent-skills/minify;
    }
    {
      n = "convince";
      s = ../../../agent-skills/convince;
    }
    {
      n = "hunt";
      s = ../../../agent-skills/hunt;
    }
    {
      n = "sanity";
      s = ../../../agent-skills/sanity;
    }
  ];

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
    (pkgs.writeShellScriptBin "hallucinate-db" ''
      exec ${pkgs.python3}/bin/python3 ${../../../agent-skills/hallucinate/bin/hallucinate-db} "$@"
    '')
  ];
}
