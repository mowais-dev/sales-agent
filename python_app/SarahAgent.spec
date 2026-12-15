# -*- mode: python ; coding: utf-8 -*-
import sys
import os
from PyInstaller.utils.hooks import collect_all

block_cipher = None

# Collect dynamic dependencies
ort_datas, ort_binaries, ort_hidden = collect_all('onnxruntime')
sd_datas, sd_binaries, sd_hidden = collect_all('sounddevice')
sf_datas, sf_binaries, sf_hidden = collect_all('soundfile')
tf_datas, tf_binaries, tf_hidden = collect_all('transformers')
cert_datas, cert_binaries, cert_hidden = collect_all('certifi')

base_dir = os.path.abspath(SPECPATH)

datas = [
    (os.path.join(base_dir, 'models', 'smart-turn-v3.2-cpu.onnx'), 'models'),
    (os.path.join(base_dir, 'greeting_rogers.wav'), '.'),
    (os.path.join(base_dir, 'greeting_telus.wav'), '.'),
    (os.path.join(base_dir, 'dialer_test.html'), '.'),
    (os.path.join(base_dir, 'id_ed25519'), '.'),
    (os.path.join(base_dir, 'interjections'), 'interjections'),
] + ort_datas + sd_datas + sf_datas + tf_datas + cert_datas

binaries = ort_binaries + sd_binaries + sf_binaries + cert_binaries

hiddenimports = [
    'certifi',
    'ssl',
    'sounddevice',
    'soundfile',
    'onnxruntime',
    'transformers',
    'scipy',
    'scipy.signal',
    'websockets',
    'numpy',
    'tkinter',
    'tkinter.ttk',
    'tkinter.messagebox',
    'msvcrt',
    'queue',
    'collections',
    'json',
    'urllib.request',
    'urllib.error',
    'http.server',
] + ort_hidden + sd_hidden + sf_hidden + tf_hidden

a = Analysis(
    ['local_agent.py'],
    pathex=[base_dir],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['torch', 'torchaudio', 'torchvision', 'tensorflow', 'cv2', 'matplotlib'],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='SarahAgent',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='SarahAgent',
)
