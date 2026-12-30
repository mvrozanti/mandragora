# Who goes first when memory runs out, for the kernel and for memory-guard. Every OOMScoreAdjust in this repo is one of
# these (audit check 28).
{
  never = -1000;
  desktop = -900;
  watcher = -500;
  # What the user manager already gives every service it runs.
  ordinary = 200;
  beforeOrdinary = 300;
  # From here on memory-guard may stop the unit itself, newest first. `cage` puts its jobs here.
  expendable = 500;
  first = 1000;
}
