"""Put a ribbon icon on the grey road square of the Crossings icons.
python3 restyle.py SRC_DIR OUT_DIR ribbon.json"""
import sys, json, os
import numpy as np
from PIL import Image
from scipy import ndimage as nd
ROAD = np.array([107, 112, 117], float)
WHITE_BG = 225
SKIP_TABS = {'Crossings', 'Staging'}           # drawn in this style already
SKIP = {'MSSWEPT.png'}
# a white page or table drawn on the icon: only the outside turns to road
PANEL = {'KEYBUILD.png', 'MSSCHEDULE.png', 'MSQUANTITIES.png', 'MSPHASETABLE.png', 'MSCABLESCHEDULE.png', 'MSLOOPTABLE.png',
         'MSINTERGREENTABLE.png', 'MSUPDATETABLE.png', 'MSSTANDARDS.png', 'OPN.png', 'MSTITLEBLOCK.png'}
# line drawings: every dark line turns white, as on the Lining tab
LINES = {'MNORTH.png', 'MSCALE.png', 'MRST.png', 'MROTBLK.png'}
LINE_TABS = {'Lining', 'Snaps'}
# outline drawings: every enclosed white area is road too
FILL_TABS = {'Ducts', 'Loops'}

def load(path):
    im = Image.open(path).convert('RGBA').resize((48, 48), Image.LANCZOS)
    bg = Image.new('RGBA', im.size, (255, 255, 255, 255)); bg.alpha_composite(im)
    return np.asarray(bg.convert('RGB'), float)

def outside(mn):
    lab, _ = nd.label(mn >= WHITE_BG)
    edge = set(np.unique(np.r_[lab[0], lab[-1], lab[:, 0], lab[:, -1]])) - {0}
    return np.isin(lab, list(edge)), lab

def render(a, bgm, tab):
    mn = a.min(axis=2)
    near = nd.binary_dilation(bgm, iterations=2) & ~bgm
    alpha = (255 - mn) / 255.0
    ink = np.clip((a - 255 * (1 - alpha[..., None])) / np.maximum(alpha[..., None], 1e-3), 0, 255)
    al = np.where(bgm, 0.0, np.where(near, alpha, 1.0))
    col = np.where(near[..., None], ink, a).copy()
    sat = col.max(axis=2) - col.min(axis=2); lum = col.mean(axis=2)
    grey = (sat < 45) & (al > 0.05) & (lum < 200)
    dark = grey & (lum < 90)
    interior = ~nd.binary_dilation(bgm | near, iterations=3)
    towhite = np.zeros_like(dark)
    lab, n = nd.label(grey)                   # dark and mid grey together: one drawn shape
    for i in range(1, n + 1):
        m = lab == i
        if not (m & ~interior).any():
            continue                           # ink inside a panel: sign text, left as it is
        d = m & dark
        solid = nd.binary_opening(d, structure=np.ones((5, 5))).any() if d.any() else False
        if tab == 'PANEL':
            continue
        if d.sum() >= 0.5 * m.sum() and (tab == 'Lining' or not solid):
            towhite |= m                       # line work and markings: white
        elif not d.any() or d.sum() < 0.5 * m.sum():
            mm = m & ~dark                     # a mid grey shape (a pole): lighter, evenly
            shift = max(0.0, 185 - col[mm].mean(axis=1).mean()) if mm.any() else 0
            col[mm] = np.clip(col[mm] + shift, 0, 235)
    col[towhite] = 255.0
    res = ROAD * (1 - al[..., None]) + col * al[..., None]
    return res, towhite

def convert(path, tab, fill=False):
    a = load(path)
    bgm, lab = outside(a.min(axis=2))
    res, towhite = render(a, bgm, tab)
    # white closed in only by lines that turned white (the hole of a letter,
    # the inside of an outlined box) is road too
    holes, nh = nd.label((a.min(axis=2) >= WHITE_BG) & ~bgm)
    grow = bgm.copy()
    if fill:
        grow |= holes > 0; nh = 0
    for i in range(1, nh + 1):
        h = holes == i
        rim = nd.binary_dilation(h, iterations=3) & ~h
        rim_ink = rim & (a.min(axis=2) < WHITE_BG)
        if rim_ink.sum() and (towhite[rim_ink].mean() > 0.6 or
                              (nd.binary_dilation(towhite, iterations=2)[rim_ink]).mean() > 0.85):
            grow |= h
    if (grow != bgm).any():
        res, _ = render(a, grow, tab)
    tile = np.full_like(res, 255.0); tile[1:47, 1:47] = res[1:47, 1:47]
    return Image.fromarray(tile.round().astype(np.uint8), 'RGB')

if __name__ == '__main__':
    src, out, rj = sys.argv[1:4]
    d = json.load(open(rj)); seen = {}
    for t in d:
        for r in t['rows']:
            for b in r:
                if 'icon' in b: seen.setdefault(b['icon'], t['name'])
    seen.setdefault('MROTBLK.png', 'General')
    os.makedirs(out, exist_ok=True); n = 0
    for icon, tab in seen.items():
        if tab in SKIP_TABS or icon in SKIP: continue
        mode = 'PANEL' if icon in PANEL else 'Lining' if icon in LINES or tab in LINE_TABS else tab
        convert(os.path.join(src, icon), mode, tab in FILL_TABS).save(os.path.join(out, icon)); n += 1
    print('converted', n, 'of', len(seen))
