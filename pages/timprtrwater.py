import numpy as np
import folium
from folium.raster_layers import ImageOverlay
from matplotlib import cm
from streamlit_folium import st_folium

def make_thermal_overlay(grid_2d, bounds, colormap_name="RdYlBu_r", opacity=0.65):
    # تطبيع القيم بين 0 و 1
    vmin, vmax = np.nanmin(grid_2d), np.nanmax(grid_2d)
    norm = np.clip((grid_2d - vmin) / (vmax - vmin + 1e-9), 0, 1)
    rgba = cm.get_cmap(colormap_name)(norm)
    rgba[..., 3] = np.where(np.isnan(grid_2d), 0, opacity)
    return (rgba * 255).astype(np.uint8)

# مثال ببيانات تجريبية حول إحداثيات
lat, lon = 15.1738, 44.0873
delta = 0.015
y, x = np.mgrid[-1:1:100j, -1:1:100j]
sample_lst = 34.0 - 6.0 * np.exp(-((x + 0.3)**2 + (y - 0.2)**2) / 0.12)

bounds = [[lat - delta, lon - delta], [lat + delta, lon + delta]]
overlay_img = make_thermal_overlay(sample_lst, bounds)

m = folium.Map(location=[lat, lon], zoom_start=13, tiles="Esri.WorldImagery")
ImageOverlay(image=overlay_img, bounds=bounds, interactive=True).add_to(m)
folium.Marker([lat, lon], popup=f"{lat:.4f}, {lon:.4f}").add_to(m)

st_folium(m, width=750, height=480)
