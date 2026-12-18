"""Print where a GeoTIFF really has data, to compare with what ArcGIS shows.

    python scripts/check_geotiff.py "C:\\Users\\hp\\Downloads\\T2M_ANN_IDW_EPSG4326 (2).tif"
"""
import sys

import numpy as np
import rasterio

path = sys.argv[1]
with rasterio.open(path) as src:
    arr = src.read(1, masked=True)
    b = src.bounds
    print("size (cols x rows):", src.width, "x", src.height)
    print("bounds W,S,E,N:", round(b.left, 4), round(b.bottom, 4), round(b.right, 4), round(b.top, 4))
    print("pixel size x,y:", src.res)
    print("CRS:", src.crs)
    print()
    for name, lon, lat in [("Cairo", 31.24, 30.04), ("Suez", 32.55, 29.97), ("Sharm El-Sheikh", 34.33, 27.91),
                           ("Aswan", 32.90, 24.09), ("Siwa", 25.52, 29.20), ("Halayeb", 36.65, 22.22)]:
        try:
            r, c = src.index(lon, lat)
            v = arr[r, c]
            print(f"{name:16s} lon {lon:6.2f} lat {lat:5.2f} -> value:", "NoData" if v is np.ma.masked else round(float(v), 2))
        except Exception:
            print(f"{name:16s} outside the raster")
    print()
    for lat in (31.0, 29.5, 27.5, 24.0):
        r, _ = src.index(25.0, lat)
        valid = ~np.ma.getmaskarray(arr[r])
        xs = b.left + (np.arange(src.width) + 0.5) * src.res[0]
        segs, start = [], None
        for i, ok in enumerate(valid):
            if ok and start is None:
                start = i
            if (not ok or i == len(valid) - 1) and start is not None:
                end = i if ok else i - 1
                segs.append((round(xs[start], 2), round(xs[end], 2)))
                start = None
        print(f"lat {lat}: land (lon ranges with data) = {segs}")
