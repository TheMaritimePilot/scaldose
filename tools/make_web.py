#!/usr/bin/env python3
"""Builds public/index.html from the Claude artifact's index.html by adding the web shim.
Usage: python3 tools/make_web.py path/to/artifact/index.html"""
import sys, pathlib
root = pathlib.Path(__file__).resolve().parent.parent
src = pathlib.Path(sys.argv[1]).read_text(encoding='utf-8')
shim = (root / 'tools' / 'web-shim.js').read_text(encoding='utf-8')
tag = '<script>\n' + shim + '\n</script>\n'
icons = ('<link rel="icon" href="favicon.svg" type="image/svg+xml">\n<link rel="icon" href="favicon-32.png" sizes="32x32" type="image/png">\n'
         '<link rel="apple-touch-icon" href="apple-touch-icon.png">\n<meta name="theme-color" content="#16405c">\n')
t = src.index('</title>') + len('</title>\n')
src = src[:t] + icons + src[t:]
i = src.index('<script')  # before the page's first script, so window.claude exists when it runs
out = src[:i] + tag + src[i:]
(root / 'public' / 'index.html').write_text(out, encoding='utf-8')
print('public/index.html written', len(out), 'bytes')
