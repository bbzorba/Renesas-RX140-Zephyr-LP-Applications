#!/usr/bin/env python3
"""Export breadboard/schematic/PCB previews with the installed Fritzing 0.9.3b (batch
'-svg' mode) and rasterise them with headless Edge (Windows tools via WSL interop).
Adapted from the nRF54L15 shield project's render_previews.py.
"""
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BASE = 'FPB_RX140_study_room_shield'
FZZ = os.path.join(ROOT, BASE + '.fzz')
OUT = os.path.join(ROOT, 'images')
FRITZING_DIR = '/mnt/d/Softwares/fritzing.0.9.3b.64.pc'
EDGE = '/mnt/c/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'
TMP_WIN = r'C:\Users\Xigmatek\AppData\Local\Temp\fz_fpb_shield'
TMP = '/mnt/c/Users/Xigmatek/AppData/Local/Temp/fz_fpb_shield'
WIDTH = {'breadboard': 1800, 'schematic': 1600, 'pcb': 1600}   # px; height follows the SVG aspect ratio
BG = {'breadboard': '#fff', 'schematic': '#fff', 'pcb': '#fff'}


def main():
    shutil.rmtree(TMP, ignore_errors=True)
    os.makedirs(TMP)
    os.makedirs(OUT, exist_ok=True)
    shutil.copy(FZZ, TMP)
    subprocess.run(['./Fritzing.exe', '-svg', TMP_WIN], cwd=FRITZING_DIR, timeout=300,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for v, wpx in WIDTH.items():
        svg = '%s_%s.svg' % (BASE, v)
        if not os.path.exists(os.path.join(TMP, svg)):
            print('Fritzing did not export', svg)
            return 1
        head = open(os.path.join(TMP, svg), encoding='utf-8', errors='replace').read(2000)
        w_in = float(re.search(r"width='([\d.]+)in'", head).group(1))
        h_in = float(re.search(r"height='([\d.]+)in'", head).group(1))
        size = '%d,%d' % (wpx, int(wpx * h_in / w_in) + 2)
        html = os.path.join(TMP, 'view_%s.html' % v)
        with open(html, 'w') as f:
            f.write('<html><body style="margin:0;background:%s"><img src="%s" style="width:100%%"></body></html>'
                    % (BG[v], svg))
        subprocess.run([EDGE, '--headless=new', '--disable-gpu', '--hide-scrollbars', '--window-size=' + size,
                        '--screenshot=%s\\%s.png' % (TMP_WIN, v),
                        'file:///' + TMP_WIN.replace('\\', '/') + '/view_%s.html' % v],
                       timeout=120, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        shutil.copy(os.path.join(TMP, '%s.png' % v), os.path.join(OUT, '%s_%s.png' % (BASE, v)))
        shutil.copy(os.path.join(TMP, svg), os.path.join(OUT, svg))
    shutil.rmtree(TMP, ignore_errors=True)
    print('previews in', OUT)
    return 0


if __name__ == '__main__':
    sys.exit(main())
