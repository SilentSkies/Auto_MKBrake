import logging

# Tests trigger errors on purpose. Don't print them.
_log = logging.getLogger("auto_mkbrake")
_log.addHandler(logging.NullHandler())
_log.propagate = False
