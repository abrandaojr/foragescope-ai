"""Matplotlib setup for Science-ready figures with clean metadata.

Standard: shared/publication_figures_and_human_text_standard.md

    import sys; sys.path.insert(0, 'vendor/shared/tools')
    from science_figures import use_science_style, figure, panel_label, save
    use_science_style()
    fig, axes = figure('2col', height_cm=6, ncols=2)
    ...
    panel_label(axes[0], 'A'); panel_label(axes[1], 'B')
    save(fig, 'outputs/figure2')          # writes only figure2.png (3840 × 2160 pixels, 600 dpi)

Raster maps keep the MapBiomas palette rule; use OKABE_ITO for categories.
"""
from pathlib import Path
import matplotlib
import matplotlib.pyplot as plt
from matplotlib import font_manager

import json

# Values come from the identity token brick (shared/lego_architecture.md, section 7).
_FIG = json.loads((Path(__file__).resolve().parents[1] / 'visual_identity/identity_tokens.json').read_text())['figure']
CM = 1 / 2.54
WIDTHS_CM = _FIG['widths_cm']
# Colorblind-safe categorical palette (Okabe and Ito, 2008).
OKABE_ITO = _FIG['categorical']
INK, GRID, MUTED = _FIG['ink'], _FIG['grid'], _FIG['muted']

for _f in Path(_FIG['font_dir']).expanduser().glob('Arial*.TTF'):
    font_manager.fontManager.addfont(str(_f))


def use_science_style(font_pt=7):
    """Arial 7 pt, 0.5 pt lines, open axes, embedded TrueType fonts."""
    plt.rcParams.update({
        'font.family': 'Arial', 'font.size': font_pt, 'axes.labelsize': font_pt,
        'axes.titlesize': font_pt, 'xtick.labelsize': font_pt - 0.5, 'ytick.labelsize': font_pt - 0.5,
        'legend.fontsize': font_pt - 0.5, 'legend.frameon': False,
        'axes.linewidth': 0.5, 'xtick.major.width': 0.5, 'ytick.major.width': 0.5,
        'xtick.major.size': 2.5, 'ytick.major.size': 2.5, 'lines.linewidth': 1.0,
        'axes.spines.top': False, 'axes.spines.right': False,
        'axes.edgecolor': INK, 'axes.labelcolor': INK, 'text.color': INK,
        'xtick.color': INK, 'ytick.color': INK, 'axes.prop_cycle': matplotlib.cycler(color=OKABE_ITO[1:]),
        'axes.unicode_minus': True, 'pdf.fonttype': 42, 'ps.fonttype': 42, 'svg.fonttype': 'none',
        'savefig.dpi': 600, 'savefig.bbox': 'tight', 'savefig.pad_inches': 0.02, 'figure.dpi': 150})


def figure(width='2col', height_cm=6.0, **subplot_kw):
    """Figure at final print size. width: '1col', '2col', '3col' or a value in cm."""
    w = WIDTHS_CM.get(width, width)
    return plt.subplots(figsize=(w * CM, height_cm * CM), layout='constrained', **subplot_kw)


def panel_label(ax, letter, x=-0.12, y=1.04, size=9):
    ax.text(x, y, letter, transform=ax.transAxes, fontsize=size, fontweight='bold', ha='left', va='bottom')


def save(fig, stem, formats=('png',), *, png_size=(3840, 2160), png_dpi=600):
    """Save a 3840 × 2160 pixel PNG at 600 dpi by default.

    Other formats, dimensions or dpi require an explicit request.

    Exports contain no generator metadata. Existing files are not removed.
    """
    stem = Path(stem)
    stem.parent.mkdir(parents=True, exist_ok=True)
    meta = {'pdf': {'Creator': None, 'Producer': None, 'Author': 'Amintas Brandao Jr'},
            'png': {'Software': None}, 'svg': {'Creator': None}, 'tif': None, 'tiff': None}
    for fmt in formats:
        kw = {'metadata': meta[fmt]} if meta.get(fmt) else {}
        if fmt == 'png':
            # Render at the requested canvas size; never stretch a raster or crop it.
            original_size = fig.get_size_inches().copy()
            fig.set_size_inches(png_size[0] / png_dpi, png_size[1] / png_dpi)
            try:
                with matplotlib.rc_context({'savefig.bbox': None}):
                    fig.savefig(stem.with_suffix('.png'), facecolor='white',
                                dpi=png_dpi, bbox_inches=None, **kw)
            finally:
                fig.set_size_inches(original_size)
        else:
            fig.savefig(stem.with_suffix('.' + fmt), facecolor='white', **kw)
    plt.close(fig)
