"""Build a local signed Mac app. No network or project-data embedding."""
import os
from pathlib import Path
import plistlib
import re
import shutil
import subprocess
import sys

DEFAULT_CERT_NAME = 'Glossator Local Dev'


def _signing_identity():
    explicit = os.environ.get('GLOSSATOR_CODESIGN_IDENTITY', '').strip()
    if explicit:
        return explicit
    try:
        proc = subprocess.run(
            ['security', 'find-identity', '-v', '-p', 'codesigning'],
            capture_output=True, text=True, check=False,
        )
    except OSError:
        return '-'
    names = re.findall(r'"([^"]+)"', proc.stdout or '')
    if DEFAULT_CERT_NAME in names:
        return DEFAULT_CERT_NAME
    for name in names:
        if name.startswith('Apple Development:'):
            return name
    return '-'


root = Path(__file__).resolve().parents[1]
if sys.platform != 'darwin':
    raise SystemExit('The native app build requires macOS and Xcode command-line tools.')
app = root / 'dist/Glossator.app'
contents = app / 'Contents'
resources = contents / 'Resources'
(contents / 'MacOS').mkdir(parents=True, exist_ok=True)
resources.mkdir(parents=True, exist_ok=True)
for relative in ['app/backend', 'app/ui']:
    destination = resources / relative
    if destination.exists():
        shutil.rmtree(destination)
    shutil.copytree(root / relative, destination, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
if (resources / 'pilot').exists():
    shutil.rmtree(resources / 'pilot')  # Bundled by builds before the pilot was removed (2026-11-30).
shutil.copy2(root / 'app/macos/AppIcon.icns', resources / 'AppIcon.icns')
with (contents / 'Info.plist').open('wb') as f:
    plistlib.dump({'CFBundleExecutable':'Glossator','CFBundleIdentifier':'local.glossator.desktop',
                  'CFBundleName':'Glossator','CFBundleDisplayName':'Glossator','CFBundleIconFile':'AppIcon','CFBundlePackageType':'APPL',
                  'CFBundleShortVersionString':'0.1.0','CFBundleVersion':'1','LSMinimumSystemVersion':'13.0',
                  'NSHighResolutionCapable':True,'NSHumanReadableCopyright':'Glossator local development build'},f)
cache = root / 'workspace-data/swift-module-cache'
cache.mkdir(parents=True, exist_ok=True)
subprocess.run(['swiftc','-swift-version','5','-target','arm64-apple-macos13.0','-O','-module-cache-path',str(cache),
                '-framework','AppKit','-framework','WebKit',str(root/'app/macos/main.swift'),
                '-o',str(contents/'MacOS/Glossator')],check=True)
identity = _signing_identity()
subprocess.run(['codesign','--force','--sign',identity,str(app)],check=True)
# Replacing resources in place leaves the outer bundle's timestamp unchanged.
# Mark the finished app as updated so Finder can refresh its icon.
os.utime(app, None)
print('%s (signed with: %s)' % (app, identity))
if identity == '-':
    print('Tip: Create a self-signed Code Signing certificate named "%s" in Keychain Access '
          'so macOS keeps Keychain "Always Allow" permissions across rebuilds.' % DEFAULT_CERT_NAME)
