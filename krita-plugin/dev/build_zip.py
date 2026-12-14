"""Build dist/shapes_study.zip for Krita's "Import Python Plugin from File...".

    python dev/build_zip.py
"""
import os
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PACKAGE = 'shapes_study'
SKIP_DIRS = {'__pycache__'}


def main():
    dist = os.path.join(ROOT, 'dist')
    os.makedirs(dist, exist_ok=True)
    target = os.path.join(dist, f'{PACKAGE}.zip')
    with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as zf:
        zf.write(os.path.join(ROOT, f'{PACKAGE}.desktop'), f'{PACKAGE}.desktop')
        for folder, dirs, files in os.walk(os.path.join(ROOT, PACKAGE)):
            dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
            # Krita's importer finds the plugin through the folder's own entry ("shapes_study/"),
            # so every folder must be in the archive, not only the files.
            zf.write(folder, os.path.relpath(folder, ROOT).replace(os.sep, '/') + '/')
            for name in sorted(files):
                if name.endswith('.pyc'):
                    continue
                path = os.path.join(folder, name)
                zf.write(path, os.path.relpath(path, ROOT).replace(os.sep, '/'))
    with zipfile.ZipFile(target) as zf:
        names = zf.namelist()
        for info in zf.infolist():
            print(f'{info.file_size:>9,}  {info.filename}')
    # Same rule as Krita's plugin_importer.get_source_module().
    if f'{PACKAGE}/' not in names or f'{PACKAGE}/__init__.py' not in names:
        raise SystemExit('The zip would not be recognized by Krita: missing package folder entry.')
    print(f'{os.path.getsize(target):,} bytes -> {target}')
    no_derivatives = [name for name in names if name.endswith('.obj') and _no_derivatives(zf_path=target, name=name)]
    if no_derivatives:
        print('\nWARNING: this zip contains models under a NoDerivatives license (CC BY-ND), simplified for the '
              'plugin:\n  ' + '\n  '.join(no_derivatives) + '\nUse it yourself, but do not publish it until the '
              'authors allow it.')


def _no_derivatives(zf_path, name):
    with zipfile.ZipFile(zf_path) as zf:
        head = zf.read(name)[:2000].decode('utf-8', 'replace')
    return any(line.startswith('#') and 'License:' in line and '-ND' in line.upper() for line in head.splitlines())


if __name__ == '__main__':
    main()
