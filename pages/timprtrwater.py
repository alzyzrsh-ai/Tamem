import matplotlib as mpl
import numpy as np

def make_thermal_overlay(grid_2d, bounds, colormap_name="RdYlBu_r", opacity=0.65):
    vmin, vmax = np.nanmin(grid_2d), np.nanmax(grid_2d)
    norm = np.clip((grid_2d - vmin) / (vmax - vmin + 1e-9), 0, 1)
    cmap = mpl.colormaps[colormap_name]
    rgba = cmap(norm)
    rgba[..., 3] = np.where(np.isnan(grid_2d), 0, opacity)
    return (rgba * 255).astype(np.uint8)
