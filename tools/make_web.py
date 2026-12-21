#!/usr/bin/env python3
"""Builds public/index.html from the Claude artifact's index.html by adding the web shim.
Usage: python3 tools/make_web.py path/to/artifact/index.html"""
import sys, pathlib
root = pathlib.Path(__file__).resolve().parent.parent
src = pathlib.Path(sys.argv[1]).read_text(encoding='utf-8')
shim = (root / 'tools' / 'web-shim.js').read_text(encoding='utf-8')
tag = '<script>\n' + shim + '\n</script>\n'
i = src.index('<script')  # before the page's first script, so window.claude exists when it runs
out = src[:i] + tag + src[i:]
(root / 'public' / 'index.html').write_text(out, encoding='utf-8')
print('public/index.html written', len(out), 'bytes')
