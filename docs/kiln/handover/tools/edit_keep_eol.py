"""Exact-text replacement that keeps a file's line endings. Usage: edit.py FILE  (reads pairs from a Python file given as argv[2])"""
import sys, runpy
path, spec = sys.argv[1], sys.argv[2]
pairs = runpy.run_path(spec)["PAIRS"]
s = open(path, newline="", encoding="utf-8").read()
crlf = "\r\n" in s
if crlf:
    s = s.replace("\r\n", "\n")
for i, (old, new) in enumerate(pairs):
    c = s.count(old)
    if c != 1:
        print("PAIR %d: expected 1 match, found %d: %r" % (i, c, old[:90])); sys.exit(1)
    s = s.replace(old, new)
if crlf:
    s = s.replace("\n", "\r\n")
open(path, "w", newline="", encoding="utf-8").write(s)
print("ok", len(pairs), "edits ->", path)
