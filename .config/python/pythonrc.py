import atexit
import os
import readline
import rlcompleter

readline.parse_and_bind("tab: complete")
readline.set_completer(rlcompleter.Completer().complete)
history = os.path.join(os.environ["HOME"], ".python_history")
try:
    readline.read_history_file(history)
except OSError:
    pass
atexit.register(readline.write_history_file, history)
