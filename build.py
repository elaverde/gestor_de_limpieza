"""
Script de build para Limpieza App.

Uso:
    python build.py          # construye el ejecutable
    python build.py --clean  # limpia build/ y dist/ antes
"""
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent


def clean():
    for folder in ('build', 'dist'):
        p = ROOT / folder
        if p.exists():
            shutil.rmtree(p)
            print(f'Eliminado: {p}')


def build():
    print('=== Construyendo Limpieza App ===')
    result = subprocess.run(
        [sys.executable, '-m', 'PyInstaller', '--noconfirm', 'limpieza.spec'],
        cwd=ROOT,
    )
    if result.returncode != 0:
        print('\nERROR: PyInstaller fallo.')
        sys.exit(1)

    exe = ROOT / 'dist' / 'Limpieza.exe'
    if exe.exists():
        size_mb = exe.stat().st_size / 1_048_576
        print(f'\nListo: {exe}')
        print(f'Tamano: {size_mb:.1f} MB')
        print('\nSiguiente paso: compilar installer.iss con Inno Setup.')
    else:
        print('\nWARNING: no se encontro dist/Limpieza.exe')


if __name__ == '__main__':
    if '--clean' in sys.argv:
        clean()
    build()
