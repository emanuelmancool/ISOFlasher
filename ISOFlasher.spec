# ISOFlasher.spec
# PyInstaller spec file — run with: pyinstaller ISOFlasher.spec

block_cipher = None

a = Analysis(
    ['main.py'],
    pathex=['.'],
    binaries=[],
    datas=[],
    hiddenimports=[
        'tkinter',
        'tkinter.ttk',
        'tkinter.filedialog',
        'tkinter.messagebox',
        'thefuzz',
        'thefuzz.fuzz',
        'thefuzz.process',
        'Levenshtein',
        'requests',
        'bs4',
        'bs4.builder._lxml',
        'bs4.builder._html5lib',
        'bs4.builder._htmlparser',
        'urllib3',
        'charset_normalizer',
        'certifi',
        'idna',
        'webbrowser',
        'hashlib',
        'threading',
        'json',
        'os',
        're',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'matplotlib',
        'numpy',
        'pandas',
        'scipy',
        'PIL',
        'cv2',
        'torch',
        'tensorflow',
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='ISOFlasher',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,        # No black terminal window popping up
    disable_windowed_traceback=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    # icon='icon.ico',   # Uncomment and add icon.ico if you want a custom icon
)
