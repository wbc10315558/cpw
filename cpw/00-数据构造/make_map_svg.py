# -*- coding: utf-8 -*-
"""临时: 生成网格/桩分布 SVG (评审展示用)"""
import pandas as pd

g = pd.read_csv('../01-数据/dim/sh_grid_500m.csv', dtype={'grid_id': str})
prof = pd.read_csv('../01-数据/dim/grid_pile_profile.csv', dtype={'grid_id': str})
pile_cnt = prof.groupby('grid_id').pile_cnt.sum().to_dict()
tot = len(g)
DS, cell = 6, 10
W, H = 214 // DS, 264 // DS
cnt_map = {f'{int(r.x_row)}_{int(r.y_row)}': pile_cnt.get(f'{int(r.x_row)}_{int(r.y_row)}', 0)
           for r in g.itertuples()}
parts, run = [], None
for r in range(H):
    for c in range(W):
        sub = [cnt_map.get(f'{x}_{y}', 0)
               for x in range(c * DS, (c + 1) * DS) for y in range(r * DS, (r + 1) * DS)
               if f'{x}_{y}' in cnt_map]
        if not sub:
            color = None
        else:
            p = sum(sub)
            color = '#993C1D' if p >= 80 else '#D85A30' if p >= 20 else '#F0997B' if p > 0 else '#B5D4F4'
        if color:
            if run and run[1] == color and run[3] == c - 1:
                run[3] = c
            else:
                if run:
                    parts.append(tuple(run))
                run = [r, color, c, c]
        elif run:
            parts.append(tuple(run))
            run = None
    if run:
        parts.append(tuple(run))
        run = None
withpile = sum(1 for v in cnt_map.values() if v > 0)
svg = [f'<svg viewBox="0 0 {W*cell+170} {H*cell+24}" xmlns="http://www.w3.org/2000/svg" role="img">',
       '<title>上海500m网格与充电桩分布</title>',
       f'<text x="8" y="15" font-size="13" fill="#2C2C2A" font-weight="500">上海 28110 个 500m 网格 · '
       f'{withpile} 个有桩 ({withpile/tot:.1%}) · 充电桩 {sum(cnt_map.values()):,} 根</text>']
legend = [('#B5D4F4', '无桩陆域网格'), ('#F0997B', '桩 1~19 根'), ('#D85A30', '桩 20~79 根'), ('#993C1D', '桩 ≥80 根')]
for i, (color, label) in enumerate(legend):
    yy = 26 + i * 22
    svg.append(f'<rect x="{W*cell+16}" y="{yy}" width="12" height="12" fill="{color}" rx="2"/>'
               f'<text x="{W*cell+34}" y="{yy+11}" font-size="12" fill="#2C2C2A">{label}</text>')
for r, color, c0, c1 in parts:
    svg.append(f'<rect x="{c0*cell}" y="{r*cell+8}" width="{(c1-c0+1)*cell-1}" height="{cell-1}" fill="{color}" rx="1.5"/>')
svg.append('</svg>')
open('grid_map.svg', 'w', encoding='utf-8').write('\n'.join(svg))
print('bytes', sum(len(s) for s in svg), 'blocks', len(parts))
